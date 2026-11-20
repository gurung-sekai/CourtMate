
"""Manages CourtMate's conversation flow and session state."""

from dataclasses import dataclass
import re

from engine.identity import extract_name
from engine.intent_matcher import IntentMatcher
from engine.interpretation import Interpretation
from engine.nlg import respond
from engine.qa_retriever import QARetriever
from engine.session import SessionState


# A reference such as "the first one" needs a preceding question.
# Until pending-question tracking exists, do not send it to general QA.
CONTEXT_REFERENCE = re.compile(
    r"(?:the\\s+)?(?:first|second|third|last)(?:\\s+(?:one|option))?",
    re.IGNORECASE,
)


EXIT_PHRASES = {
    "quit", "exit", "goodbye", "bye",
    "see you later", "talk to you later", "i'm done for now",
    "see yah"
}


@dataclass(frozen=True)
class DialogueTurn:
    """Store the result of processing one user message."""

    response: str
    interpretation: Interpretation
    action: str
    should_exit: bool = False


class DialogueManager:
    """Interpret messages and manage the conversation."""

    def __init__(
        self,
        matcher: IntentMatcher,
        qa_retriever: QARetriever
    ) -> None:
        """Set up the NLP components and a fresh session."""

        self.matcher = matcher
        self.qa_retriever = qa_retriever
        self.session = SessionState()

    def process(self, message: str) -> DialogueTurn:
        """Process one message and return the chatbot's response."""

        if not isinstance(message, str):
            raise TypeError("The message must be a string.")

        message = message.strip()

        if not message:
            return DialogueTurn(
                response="Please enter a message.",
                interpretation=Interpretation(
                    text=message,
                    kind="unknown"
                ),
                action="empty_input"
            )

        # Universal commands take priority over intent matching.
        if message.casefold().strip(" .!?") in EXIT_PHRASES:
            return DialogueTurn(
                response=f"Goodbye, {self.session.name or 'friend'}!",
                interpretation=Interpretation(
                    text=message,
                    kind="exit"
                ),
                action="exit",
                should_exit=True
            )

        # Recognise explicit name statements.
        provided_name = extract_name(message)

        if provided_name:
            self.session.name = provided_name

            return DialogueTurn(
                response=f"Nice to meet you, {provided_name}!",
                interpretation=Interpretation(
                    text=message,
                    kind="name",
                    name=provided_name
                ),
                action="set_name"
            )

        # Context-dependent references cannot be answered without dialogue state.
        # The pending-question resolver will replace this guard in Phase 4.2.
        if CONTEXT_REFERENCE.fullmatch(message.strip(" .!?")):
            return DialogueTurn(
                response="Which option are you referring to? Please tell me what you'd like to do.",
                interpretation=Interpretation(text=message, kind="unknown"),
                action="fallback",
            )

        # Future: handle an active booking frame before intent matching.
        result = self.matcher.predict(message)

        interpretation = Interpretation.from_intent_result(
            message,
            result
        )

        # Search the QA dataset if the intent is unknown.
        if result.status == "unknown":
            qa_result = self.qa_retriever.search(message)

            if qa_result is not None:
                return DialogueTurn(
                    response=qa_result.answer,
                    interpretation=Interpretation(
                        text=message,
                        kind="qa",
                        score=qa_result.score,
                        answer=qa_result.answer
                    ),
                    action="qa_answer"
                )

            return DialogueTurn(
                response=(
                    "Sorry, I couldn't find an answer. "
                    "Try asking for help."
                ),
                interpretation=interpretation,
                action="fallback"
            )

        # Ask for clarification when intent matching is ambiguous.
        if result.status == "ambiguous":
            options = " or ".join(
                intent.replace("_", " ").lower()
                for intent in result.alternatives
            )

            return DialogueTurn(
                response=f"Did you mean {options}?",
                interpretation=interpretation,
                action="clarify"
            )

        # Fuzzy GOODBYE matches must never terminate the session.
        if result.intent == "GOODBYE":
            return DialogueTurn(
                response=(
                    "If you'd like to leave, say 'goodbye' or 'exit'."
                ),
                interpretation=interpretation,
                action="safe_exit_hint"
            )

        # Generate a response for a recognised intent.
        response = respond(
            result.intent,
            message,
            self.session.name,
            response_key=result.response_key
        )

        return DialogueTurn(
            response=response,
            interpretation=interpretation,
            action="intent_response"
        )
