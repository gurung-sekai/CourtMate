"""Manage CourtMate's conversational routing and pending questions."""

import re
from dataclasses import dataclass

from engine.identity import extract_name
from engine.intent_matcher import IntentMatcher
from engine.interpretation import Interpretation
from engine.nlg import respond
from engine.qa_retriever import QARetriever
from engine.session import DialoguePhase, PendingQuestion, SessionState


EXIT_PHRASES = {
    "quit", "exit", "goodbye", "bye",
    "see you later", "talk to you later", "i'm done for now", "see yah",
}

RESET_PHRASES = {"start over", "restart", "never mind"}

# An ordinal without an active question must never be answered by general QA.
CONTEXT_REFERENCE = re.compile(
    r"(?:the\s+)?(?:first|second|third|last)(?:\s+(?:one|option))?",
    re.IGNORECASE,
)

CHOICE_LABELS = {
    "BOOK": "make a new booking",
    "MODIFY_BOOKING": "change an existing booking",
    "CANCEL_BOOKING": "cancel an existing booking",
    "VIEW_BOOKINGS": "view existing bookings",
    "AVAILABILITY": "check court availability",
    "GOODBYE": "end the conversation",
    "SMALL_TALK": "have a casual chat",
    "GREETING": "say hello",
    "HELP": "see available commands",
    "GET_NAME": "check the name I remember",
}

CHOICE_ALIASES = {
    "BOOK": {"book", "book a court", "make a new booking"},
    "MODIFY_BOOKING": {"modify", "change", "change booking", "change an existing booking"},
    "CANCEL_BOOKING": {"cancel booking", "cancel an existing booking"},
}

ORDINALS = {"first": 0, "second": 1, "third": 2}


@dataclass(frozen=True)
class DialogueTurn:
    """The response, interpreted meaning and action from one turn."""

    response: str
    interpretation: Interpretation
    action: str
    should_exit: bool = False


class DialogueManager:
    """Manage a session while routing messages to NLP components."""

    def __init__(self, matcher: IntentMatcher, qa_retriever: QARetriever) -> None:
        self.matcher = matcher
        self.qa_retriever = qa_retriever
        self.session = SessionState()

    def _choice_prompt(self, question: PendingQuestion) -> str:
        """Describe the available choices in user-friendly language."""
        assert isinstance(question.expected, tuple)
        options = [
            CHOICE_LABELS.get(option, option.replace("_", " ").lower())
            for option in question.expected
        ]
        return (
            f"Did you mean {' or '.join(options)}? "
            "Reply 'first' or 'second', or name your choice."
        )

    def _chosen_intent(self, message: str, question: PendingQuestion) -> str | None:
        """Resolve an explicit ordinal or option name, without guessing."""
        assert isinstance(question.expected, tuple)
        text = message.casefold().strip(" .!?")
        index: int | None = None

        number = re.fullmatch(r"(?:option\s+)?([1-9])", text)
        ordinal = CONTEXT_REFERENCE.fullmatch(text)
        if number:
            index = int(number.group(1)) - 1
        elif ordinal:
            match = re.search(r"first|second|third|last", text)
            if match:
                index = (
                    len(question.expected) - 1
                    if match.group() == "last"
                    else ORDINALS[match.group()]
                )

        if index is not None:
            return question.expected[index] if index < len(question.expected) else None

        for option in question.expected:
            labels = {
                option.replace("_", " ").casefold(),
                CHOICE_LABELS.get(option, "").casefold(),
                *CHOICE_ALIASES.get(option, set()),
            }
            if text in labels:
                return option

        return None

    def _reprompt(self, text: str, question: PendingQuestion) -> DialogueTurn:
        """Keep the question active when a reply cannot be understood."""
        question.attempts += 1
        hint = (
            " You can type 'start over' to clear this question."
            if question.attempts >= 3 else ""
        )
        return DialogueTurn(
            response=f"I couldn't tell which option you meant. {self._choice_prompt(question)}{hint}",
            interpretation=Interpretation(text=text, kind="unknown"),
            action="reprompt",
        )

    def _handle_pending(self, message: str) -> DialogueTurn:
        """Interpret the answer to the active question before ordinary NLP."""
        question = self.session.pending_question
        assert question is not None

        # Choice resolution is the only active question type in Phase 4.2.
        if question.kind != "choice":
            return DialogueTurn(
                response="I still need an answer to the current question.",
                interpretation=Interpretation(text=message, kind="unknown"),
                action="reprompt",
            )

        selected = self._chosen_intent(message, question)
        if selected is not None:
            self.session.pending_question = None
            return DialogueTurn(
                response=respond(selected, message, self.session.name),
                interpretation=Interpretation(
                    text=message,
                    kind="intent",
                    intent=selected,
                    alternatives=question.expected
                    if isinstance(question.expected, tuple) else (),
                ),
                action="resolve_choice",
            )

        # An ordinal that was not offered is not a general QA question.
        if CONTEXT_REFERENCE.fullmatch(message.casefold().strip(" .!?")):
            return self._reprompt(message, question)

        provided_name = extract_name(message)
        if provided_name:
            self.session.name = provided_name
            return DialogueTurn(
                response=f"Nice to meet you, {provided_name}! {self._choice_prompt(question)}",
                interpretation=Interpretation(text=message, kind="name", name=provided_name),
                action="set_name",
            )

        result = self.matcher.predict(message)
        if result.status == "unknown":
            qa_result = self.qa_retriever.search(message)
            if qa_result is not None:
                return DialogueTurn(
                    response=f"{qa_result.answer}\n{self._choice_prompt(question)}",
                    interpretation=Interpretation(
                        text=message, kind="qa", score=qa_result.score,
                        answer=qa_result.answer,
                    ),
                    action="qa_answer",
                )

        if result.status == "matched" and result.intent not in question.expected:
            return DialogueTurn(
                response=(
                    f"{respond(result.intent, message, self.session.name, response_key=result.response_key)}\n"
                    f"{self._choice_prompt(question)}"
                ),
                interpretation=Interpretation.from_intent_result(message, result),
                action="intent_response",
            )

        return self._reprompt(message, question)

    def process(self, message: str) -> DialogueTurn:
        """Interpret one message and update conversation context safely."""
        if not isinstance(message, str):
            raise TypeError("The message must be a string.")

        message = message.strip()
        if not message:
            return DialogueTurn(
                response="Please enter a message.",
                interpretation=Interpretation(text=message, kind="unknown"),
                action="empty_input",
            )

        command = message.casefold().strip(" .!?")

        # Universal commands always outrank pending-question answers.
        if command in EXIT_PHRASES:
            name = self.session.name
            self.session.pending_question = None
            self.session.frame = None
            self.session.phase = DialoguePhase.IDLE
            return DialogueTurn(
                response=f"Goodbye, {name or 'friend'}!",
                interpretation=Interpretation(text=message, kind="exit"),
                action="exit",
                should_exit=True,
            )

        if command in RESET_PHRASES:
            self.session.pending_question = None
            self.session.frame = None
            self.session.phase = DialoguePhase.IDLE
            return DialogueTurn(
                response="Okay, I've cleared the current task. How can I help?",
                interpretation=Interpretation(text=message, kind="intent"),
                action="reset_context",
            )

        if command == "help":
            answer = respond("HELP", message, self.session.name)
            if self.session.pending_question is not None:
                answer += "\n" + self._choice_prompt(self.session.pending_question)
            return DialogueTurn(
                response=answer,
                interpretation=Interpretation(text=message, kind="intent", intent="HELP"),
                action="intent_response",
            )

        if self.session.pending_question is not None:
            return self._handle_pending(message)

        provided_name = extract_name(message)
        if provided_name:
            self.session.name = provided_name
            return DialogueTurn(
                response=f"Nice to meet you, {provided_name}!",
                interpretation=Interpretation(text=message, kind="name", name=provided_name),
                action="set_name",
            )

        if CONTEXT_REFERENCE.fullmatch(command):
            return DialogueTurn(
                response="Which option are you referring to? Please tell me what you'd like to do.",
                interpretation=Interpretation(text=message, kind="unknown"),
                action="fallback",
            )

        result = self.matcher.predict(message)
        interpretation = Interpretation.from_intent_result(message, result)

        if result.status == "unknown":
            qa_result = self.qa_retriever.search(message)
            if qa_result is not None:
                return DialogueTurn(
                    response=qa_result.answer,
                    interpretation=Interpretation(
                        text=message, kind="qa",
                        score=qa_result.score, answer=qa_result.answer,
                    ),
                    action="qa_answer",
                )
            return DialogueTurn(
                response="Sorry, I couldn't find an answer. Try asking for help.",
                interpretation=interpretation,
                action="fallback",
            )

        if result.status == "ambiguous":
            self.session.pending_question = PendingQuestion(
                kind="choice",
                expected=result.alternatives,
                on_resolve="route_intent",
            )
            return DialogueTurn(
                response=self._choice_prompt(self.session.pending_question),
                interpretation=interpretation,
                action="clarify",
            )

        # A fuzzy goodbye must not accidentally end the session.
        if result.intent == "GOODBYE":
            return DialogueTurn(
                response="If you'd like to leave, say 'goodbye' or 'exit'.",
                interpretation=interpretation,
                action="safe_exit_hint",
            )

        return DialogueTurn(
            response=respond(
                result.intent, message, self.session.name,
                response_key=result.response_key,
            ),
            interpretation=interpretation,
            action="intent_response",
        )
