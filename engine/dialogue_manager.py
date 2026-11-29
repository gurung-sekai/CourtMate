"""Manage CourtMate's conversational routing and pending questions."""

import re

from engine.booking_requests import (
    BOOKING_CONNECTORS, BOOKING_REQUEST_PATTERN, IMPLICIT_BOOKING_PATTERN,
)
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from datetime import timezone
from engine.uk_clock import to_uk_time

from engine.booking_dialogue import BookingUpdate, collect_details, pending_prompt
from engine.booking_nlg import SPORT_PROMPT, readable_time, readable_duration
from engine.read_only_bookings import availability_update, view_bookings, is_availability_request, select_time_option
from engine.booking_service import BookingService
from engine.cancellation import cancellation_kind
from engine.entity_extractor import extract_entities
from engine.identity import extract_name, bare_name
from engine.intent_matcher import IntentMatcher
from engine.interpretation import Interpretation
from engine.nlg import respond
from engine.qa_retriever import QARetriever
from engine.session import BookingFrame, DialoguePhase, PendingQuestion, SessionState


EXIT_PHRASES = {
    "quit", "exit", "goodbye", "bye",
    "see you later", "talk to you later", "i'm done for now", "see yah",
}

RESET_PHRASES = {"start over", "restart", "never mind"}
HELP_PHRASES = {"help", "what can i say", "what can i do", "what can i do next", "what can you do"}
AFFIRMATIONS = {"yes", "yes please", "yeah", "yep", "confirm", "go ahead", "book it"}
DISCARD_PHRASES = {"discard", "discard draft", "discard booking", "abandon draft"}
REPEAT_PHRASES = {"book another one", "another court", "same again", "book another court"}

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
    "ABANDON_DRAFT": "abandon the current draft",
}

CHOICE_ALIASES = {
    "BOOK": {"book", "book a court", "make a new booking"},
    "MODIFY_BOOKING": {"modify", "change", "change booking", "change an existing booking"},
    "CANCEL_BOOKING": {"cancel booking", "cancel an existing booking"},
    "ABANDON_DRAFT": {
        "abandon my draft",
        "abandon draft",
        "discard my draft",
        "discard draft",
    },
}

ORDINALS = {"first": 0, "second": 1, "third": 2}

CANCELLATION_UNAVAILABLE = "Cancelling an existing booking is not available yet. "
NO_RESERVATION_CHANGED = "No reservation has been changed."



@dataclass(frozen=True)
class DialogueTurn:
    """The response, interpreted meaning and action from one turn."""

    response: str
    interpretation: Interpretation
    action: str
    should_exit: bool = False


# COMP3074 Lab 2: state-based dialogue management; see also Lecture 16.
class DialogueManager:
    """Manage a session while routing messages to NLP components."""

    def __init__(
        self,
        matcher: IntentMatcher,
        qa_retriever: QARetriever,
        *,
        clock: Callable[[], datetime] | None = None,
        booking_service: BookingService | None = None,
    ) -> None:
        self.matcher = matcher
        self.qa_retriever = qa_retriever
        self.clock = clock or (lambda: to_uk_time(datetime.now(timezone.utc)))
        # One service is shared across this conversation's booking turns.
        # Tests can provide a shared service to simulate an occupied court.
        self.booking_service = (
            booking_service if booking_service is not None
            else BookingService(clock=self.clock)
        )
        self.session = SessionState()

    def _clear_task(self) -> None:
        """Clear the active task without losing identity or confirmed bookings."""
        self.session.pending_question = None
        self.session.suspended_question = None
        self.session.frame = None
        self.session.required_repair = None
        self.session.phase = DialoguePhase.IDLE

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


    def _question_prompt(self, question: PendingQuestion) -> str:
        """Repeat the question that is currently waiting for an answer."""
        if question.kind == "choice":
            return self._choice_prompt(question)
        frame = self.session.frame
        return pending_prompt(question, frame.time_period if frame else None)

    def _name_turn(
        self, message: str, question: PendingQuestion | None = None,
        *, confirming: bool = False,
    ) -> DialogueTurn | None:
        """Remember a name without losing an unfinished conversation."""
        name = extract_name(message, awaiting_name=self.session.awaiting_name,
                            known_name=self.session.name)
        if not name and self.session.awaiting_name and self.session.name is None:
            # A short reply is identity only in this context and only when the
            # ordinary matcher does not recognise a command or social intent.
            candidate = bare_name(message)
            if (candidate and message.casefold().strip(" .!?") not in AFFIRMATIONS | {"no"}
                    and self.matcher.predict(message).status == "unknown"
                    and not extract_entities(message, now=self.clock()).entities):
                name = candidate
        self.session.awaiting_name = False
        if not name:
            return None
        self.session.name = name

        if question is None:
            response = f"Nice to meet you, {name}!"
        elif confirming:
            response = (
                f"Thanks, {name}. Your draft is unchanged. "
                + pending_prompt(question)
            )
        else:
            response = f"Nice to meet you, {name}! {self._question_prompt(question)}"

        return DialogueTurn(
            response=response,
            interpretation=Interpretation(text=message, kind="name", name=name),
            action="set_name",
        )

    def _qa_turn(
        self, message: str, question: PendingQuestion | None = None,
    ) -> DialogueTurn | None:
        """Answer a dataset question and preserve any active question."""
        answer = self.qa_retriever.search(message)
        if answer is None:
            return None
        reminder = (
            "\n" + self._question_prompt(question)
            if question is not None else ""
        )
        return DialogueTurn(
            response=answer.answer + reminder,
            interpretation=Interpretation(
                text=message, kind="qa", score=answer.score, answer=answer.answer,
            ),
            action="qa_answer",
        )

    def _detour_turn(
        self, message: str, question: PendingQuestion,
        *, excluded_intents: tuple[str, ...] | set[str],
    ) -> DialogueTurn | None:
        """Respond to a separate request, then return to the active question."""
        result = self.matcher.predict(message)
        if result.status == "unknown":
            return self._qa_turn(message, question)
        if result.status == "matched" and result.intent not in excluded_intents:
            if result.intent == "VIEW_BOOKINGS":
                return self._view_bookings(message, question)
            if result.intent == "AVAILABILITY" and self.session.frame is not None:
                return DialogueTurn(
                    response=(
                        "I can check another slot after you finish or discard this draft. "
                        + self._question_prompt(question)
                    ),
                    interpretation=Interpretation.from_intent_result(message, result),
                    action="intent_response",
                )
            reply = respond(
                result.intent, message, self.session.name,
                response_key=result.response_key,
                hour=self.clock().hour if result.intent == "GREETING" else None,
            )
            # A confident new intent escapes an ambiguous top-level choice.
            # During a booking, a digression still preserves the draft.
            if question.kind == "choice" and self.session.frame is None:
                self.session.pending_question = None
                reminder = ""
            else:
                reminder = "\n" + self._question_prompt(question)
            return DialogueTurn(
                response=reply + reminder,
                interpretation=Interpretation.from_intent_result(message, result),
                action="intent_response",
            )
        return None

    def _view_bookings(self, message: str, question: PendingQuestion | None = None) -> DialogueTurn:
        answer = view_bookings(self.session, self.booking_service)
        if question is not None:
            answer += "\n" + self._question_prompt(question)
        return DialogueTurn(
            answer,
            Interpretation(text=message, kind="intent", intent="VIEW_BOOKINGS"),
            "intent_response",
        )

    def _availability_update(self, update: BookingUpdate) -> BookingUpdate:
        return availability_update(self.session, self.booking_service, update)

    def _explicit_booking_request(self, message: str) -> bool:
        """Recognise an affirmative court request independently of the matcher."""
        if not BOOKING_REQUEST_PATTERN.match(message):
            return False
        entities = extract_entities(message, now=self.clock())
        return (any(e.slot == "sport" for e in entities.entities)
                or re.search(r"\bcourt\b", message, re.IGNORECASE) is not None)

    def _implicit_booking_request(self, message: str) -> bool:
        """Recognise booking-shaped sport-first or desire statements safely."""
        opener = IMPLICIT_BOOKING_PATTERN.match(message)
        if opener is None:
            return False
        entities = extract_entities(message, now=self.clock()).entities
        if not any(
            entity.slot == "sport" and entity.status == "resolved"
            for entity in entities
        ):
            return False
        if not any(entity.slot in {"date", "start_time"} for entity in entities):
            return False

        # Remove recognised slots and the opener. Only booking connectors may
        # remain, preventing unrelated sports questions from starting a draft.
        remaining = list(message[opener.end():])
        for entity in entities:
            start = max(entity.span[0] - opener.end(), 0)
            end = max(entity.span[1] - opener.end(), 0)
            remaining[start:end] = " " * (end - start)
        words = re.findall(r"\w+", "".join(remaining).casefold())
        return all(word in BOOKING_CONNECTORS for word in words)

    def _start_booking(self, message: str, *, resolved_choice: bool = False,
                       task: str = "BOOK") -> DialogueTurn:
        """Open a draft and begin collecting missing booking details."""
        repeat = (
            message.casefold().strip(" .!?") in REPEAT_PHRASES
            and self.session.last_confirmed_sport is not None
            and self.session.last_confirmed_duration is not None
        )
        self.session.frame = BookingFrame(task=task)
        self.session.required_repair = None
        if repeat:
            self.session.frame.slots["sport"] = self.session.last_confirmed_sport
            self.session.frame.slots["duration"] = self.session.last_confirmed_duration
        self.session.pending_question = None
        self.session.suspended_question = None
        update = collect_details(self.session, message, now=self.clock(), initial=True)
        update = self._availability_update(update)
        # AI-assisted audit fix: recognise an introduction before a booking request.
        # Only the leading clause is checked using the existing name rules.
        greeting = ""
        if self.session.name is None:
            lead = re.split(r"\s+and\s+", message, maxsplit=1, flags=re.I)[0]
            name = extract_name(lead, awaiting_name=self.session.awaiting_name)
            if name and lead.strip() != message.strip():
                self.session.name = name
                greeting = f"Nice to meet you, {name}! "
        self.session.awaiting_name = False
        update = type(update)(response=greeting + update.response, action=update.action)
        if repeat:
            person = f", {self.session.name}" if self.session.name else ""
            update = type(update)(
                response=(
                    f"Another {self.session.last_confirmed_sport} court for "
                    f"{readable_duration(self.session.last_confirmed_duration)}{person}? "
                    + update.response
                ),
                action=update.action,
            )
        return DialogueTurn(
            response=update.response,
            interpretation=Interpretation(text=message, kind="intent", intent=task),
            action="resolve_choice" if resolved_choice else update.action,
        )

    def _handle_booking_slot(self, message: str, question: PendingQuestion) -> DialogueTurn:
        """Use extraction first, then allow existing question detours."""
        name_turn = self._name_turn(message, question)
        if name_turn is not None:
            return name_turn

        frame = self.session.frame
        command = message.casefold().strip(" .!?")
        if question.on_resolve in {"confirm_badminton", "confirm_tennis"}:
            if command in AFFIRMATIONS and not message.endswith("?"):
                message_for_slots = question.on_resolve.removeprefix("confirm_")
                update = self._availability_update(collect_details(self.session, message_for_slots, now=self.clock()))
                return DialogueTurn(
                    update.response,
                    Interpretation(text=message, kind="intent", intent=frame.task),
                    update.action,
                )
            if command == "no":
                self.session.pending_question = PendingQuestion("slot", "sport", "fill_slot")
                return DialogueTurn(
                    SPORT_PROMPT,
                    Interpretation(text=message, kind="intent", intent=frame.task),
                    "reprompt",
                )
        if frame and frame.task == "AVAILABILITY" and question.expected == "start_time" and frame.offered_alternatives:
            index = select_time_option(command, len(frame.offered_alternatives))
            if index is not None:
                if index >= len(frame.offered_alternatives):
                    return DialogueTurn(
                        f"Choose an option from 1 to {len(frame.offered_alternatives)}, "
                        "or give another time.",
                        Interpretation(text=message, kind="unknown"),
                        "reprompt",
                    )
                selected_time = frame.offered_alternatives[index]
                update = self._availability_update(collect_details(
                    self.session, f"change to {selected_time}", now=self.clock(),
                ))
                return DialogueTurn(
                    f"Option {index + 1} is {readable_time(selected_time)}. "
                    + update.response,
                    Interpretation(text=message, kind="intent", intent="AVAILABILITY"),
                    "select_alternative",
                )
        if frame and frame.task == "AVAILABILITY" and question.expected == "duration":
            if question.on_resolve in {"accept_duration_60", "accept_duration_120"}:
                if command in AFFIRMATIONS and not message.endswith("?"):
                    length = int(question.on_resolve.rsplit("_", 1)[-1])
                    update = self._availability_update(collect_details(
                        self.session, f"{length} minutes", now=self.clock(),
                    ))
                    # Duration acceptance prepares a draft, not a reservation.
                    return DialogueTurn(
                        update.response,
                        Interpretation(text=message, kind="intent", intent="AVAILABILITY"),
                        update.action,
                    )
                if command in {"no", "nope"}:
                    frame.slots["start_time"] = None
                    frame.offered_alternatives = ()
                    self.session.pending_question = PendingQuestion("slot", "start_time", "fill_slot")
                    return DialogueTurn(
                        "No booking has been made. Which other time would you like to check?",
                        Interpretation(text=message, kind="intent", intent="AVAILABILITY"),
                        "reprompt",
                    )
        if frame and frame.task == "AVAILABILITY" and question.expected == "duration" and command in AFFIRMATIONS:
            return DialogueTurn(
                "Please choose a duration first; yes alone does not specify one. "
                + self._availability_update(BookingUpdate("", "reprompt")).response,
                Interpretation(text=message, kind="intent", intent="AVAILABILITY"),
                "reprompt",
            )

        extraction = extract_entities(message, now=self.clock())
        # A question or an instruction-like digression can be answered without
        # changing the booking. Do not reinterpret short slot answers as detours.
        if not extraction.entities and len(message.split()) >= 3 and (
            message.endswith("?")
            or message.casefold().startswith(("what ", "what's ", "whats ", "how ", "who ", "who's ", "can ", "could "))
        ):
            detour = self._detour_turn(
                message, question, excluded_intents={"BOOK", "GOODBYE"},
            )
            if detour is not None:
                return detour
            return DialogueTurn(
                response=(
                    "I couldn't find a reliable answer to that question. "
                    "Your booking details are unchanged. "
                    + self._question_prompt(question)
                ),
                interpretation=Interpretation(text=message, kind="unknown"),
                action="reprompt",
            )
        task = self.session.frame.task if self.session.frame else "BOOK"
        update = collect_details(self.session, message, now=self.clock())
        update = self._availability_update(update)
        return DialogueTurn(
            response=update.response,
            interpretation=Interpretation(text=message, kind="intent", intent=task),
            action=update.action,
        )

    def _handle_booking_draft(self, message: str, question: PendingQuestion) -> DialogueTurn:
        """Confirm a validated draft only on an unambiguous user 'yes'."""
        command = message.casefold().strip(" .!?")

        if command == "no":
            return DialogueTurn(
                response=(
                    "Nothing has been booked. Would you like to change the "
                    "sport, date, time or duration, or 'discard draft'?"
                ),
                interpretation=Interpretation(text=message, kind="intent", intent="BOOK"),
                action="reprompt",
            )

        # COMP3074 Conversational Design Lab, Section 2.1: explicit confirmation.
        # Only whole-message approval can create a reservation.
        # A question such as 'yes?' never counts as confirmation.
        if command in AFFIRMATIONS and not message.endswith("?"):
            frame = self.session.frame
            assert frame is not None

            # This prototype has no login; a session name is the minimum
            # identity required for owner conflict checks. Never infer it.
            if not self.session.name:
                self.session.awaiting_name = True
                return DialogueTurn(
                    response=(
                        "Before I can book a court, please tell me your name, "
                        "for example 'my name is Alex'. "
                        "Then reply 'yes' again to confirm your draft."
                    ),
                    interpretation=Interpretation(text=message, kind="intent", intent="BOOK"),
                    action="name_required",
                )

            # All constraints and availability are rechecked at the moment
            # of confirmation. This is the ONLY dialogue path that creates a booking.
            result = self.booking_service.create_booking(self.session.name, frame)
            if result.success:
                self.session.confirmed_booking_ids.append(result.booking.booking_id)
                self.session.last_confirmed_sport = result.booking.sport
                self.session.last_confirmed_duration = result.booking.duration
                self._clear_task()
                return DialogueTurn(
                    response=(
                        f"{self.session.name}, {result.message} "
                        "To book another court, say 'book a court'."
                    ),
                    interpretation=Interpretation(text=message, kind="intent", intent="BOOK"),
                    action="confirm_booking",
                )

            if result.status == "invalid":
                # A draft can expire between collection and confirmation.
                # Clear the invalid value and ask for a replacement.
                bad_field = result.issues[0].field
                if bad_field in frame.slots:
                    frame.slots[bad_field] = None
                update = collect_details(self.session, "", now=self.clock())
                return DialogueTurn(
                    response=result.message + " " + update.response,
                    interpretation=Interpretation(text=message, kind="intent", intent="BOOK"),
                    action="booking_invalid",
                )

            # A conflict must not change or save the draft automatically.
            # Offer up to three free times that the user can choose from.
            slots = frame.slots
            alternatives = self.booking_service.suggest_alternative_times(
                slots["sport"], slots["date"], slots["start_time"],
                slots["duration"], owner=self.session.name,
            )
            frame.offered_alternatives = alternatives
            if alternatives:
                choices = ", ".join(
                    f"{index}. {readable_time(time)}"
                    for index, time in enumerate(alternatives, start=1)
                )
                guidance = (
                    f" Available times on the same date are {choices}. "
                    "Reply 'first', 'second', or 'third' to change the draft. "
                    "You will still need to confirm with 'yes'."
                )
            else:
                guidance = (
                    " No other times are available on that date. "
                    "Please choose a different date or time."
                )
            return DialogueTurn(
                response=(
                    result.message + guidance
                    + " No booking has been made. "
                    "Type 'start over' to discard this draft."
                ),
                interpretation=Interpretation(text=message, kind="intent", intent="BOOK"),
                action="booking_unavailable",
            )

        # Numbered choices refer only to times we offered for this draft.
        frame = self.session.frame
        if frame is not None and frame.offered_alternatives:
            selection = select_time_option(command, len(frame.offered_alternatives))

            if selection is not None:
                if selection >= len(frame.offered_alternatives):
                    return DialogueTurn(
                        response=(
                            f"Please choose a number from 1 to "
                            f"{len(frame.offered_alternatives)}, "
                            "or give another booking time. No booking was made."
                        ),
                        interpretation=Interpretation(text=message, kind="unknown"),
                        action="reprompt",
                    )
                chosen_time = frame.offered_alternatives[selection]
                # This updates the draft, but does not reserve a court.
                update = collect_details(
                    self.session, f"change to {chosen_time}", now=self.clock()
                )
                return DialogueTurn(
                    response=f"Option {selection + 1} is {readable_time(chosen_time)}. {update.response}",
                    interpretation=Interpretation(text=message, kind="intent", intent="BOOK"),
                    action="select_alternative",
                )

        # Saying a name cannot confirm a booking.
        name_turn = self._name_turn(message, question, confirming=True)
        if name_turn is not None:
            return name_turn

        # Questions are detours, not consent. Preserve the draft and resume
        # confirmation after answering a knowledge question.
        # AI-assisted audit fix: question-shaped requests can correct a draft.
        # Anchor correction cues to avoid treating ordinary knowledge questions
        # containing a time as requests to change a reservation.
        extraction = extract_entities(message, now=self.clock())
        is_correction = bool(
            re.match(
                r"^(?:how about|what about|(?:can|could|would|will)\s+(?:i|we|you)\s+"
                r"(?:please\s+)?(?:make|change|move|switch)\b"
                r"|(?:can|could|would|will)\s+(?:i|we|you)\s+"
                r"(?:please\s+)?(?:start|do)\b.*\binstead\b"
                r"|(?:can|could|would)\s+it\s+be\s+(?:at\s+|on\s+|for\s+)?"
                r"(?:\d|an?\s+hour\b|one\s+hour\b|two\s+hours\b)"
                r"|would\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)\s+work\s*[?.!]?\s*$"
                r"|do\b.*\binstead\b)",
                message, re.I,
            )
            and extraction.entities
        )
        if not is_correction and re.match(
            r"^(?:what|who|where|when|why|how|can|could|is|are|do|does|would|will)\b",
            message, re.I,
        ):
            detour = self._detour_turn(message, question, excluded_intents={"BOOK", "GOODBYE"})
            # A modal question with booking details may be an unclear correction.
            # Preserve real QA answers; do not let fuzzy social/history matches
            # silently dismiss a possible change to the current draft.
            modal_with_details = bool(
                extraction.entities
                and re.match(r"^(?:can|could|would|will|is|are)\b", message, re.I)
            )
            if modal_with_details and (
                detour is None or detour.interpretation.kind != "qa"
            ):
                answer = self._qa_turn(message, question)
                if answer is not None:
                    return answer
                return DialogueTurn(
                    response=(
                        "Did you want to change your booking? "
                        "Tell me the new date, start time or duration, "
                        "for example 'change to 7pm'. "
                        "Your current draft is unchanged. No booking has been made."
                    ),
                    interpretation=Interpretation(text=message, kind="unknown"),
                    action="reprompt",
                )
            if detour is not None:
                return detour
            return DialogueTurn(
                response="I couldn't find a reliable answer. Your draft is unchanged. " + pending_prompt(question),
                interpretation=Interpretation(text=message, kind="unknown"),
                action="reprompt",
            )

        # Any message with booking details (including "yes but 8pm") is a
        # correction, not consent. Slot collection validates it again.
        if extraction.entities:
            before = dict(self.session.frame.slots) if self.session.frame else {}
            update = collect_details(
                self.session, message, now=self.clock(),
                force_correction=is_correction,
            )
            needs_clarification = self.session.phase == DialoguePhase.COLLECTING
            unchanged = self.session.frame is not None and self.session.frame.slots == before
            prefix = (
                "I need to clarify that change. "
                if needs_clarification
                else "Those details match the current draft. " if unchanged
                else "I've updated the draft. "
            )
            return DialogueTurn(
                response=(prefix + update.response + (
                "" if "No reservation has been made" in update.response
                else " No booking has been made."
            )),
                interpretation=Interpretation(text=message, kind="intent", intent="BOOK"),
                action="reprompt" if needs_clarification else "fill_slot",
            )

        question.attempts += 1
        return DialogueTurn(
            response=(
                "I haven't booked anything because I need a clear confirmation. "
                + pending_prompt(question)
            ),
            interpretation=Interpretation(text=message, kind="unknown"),
            action="reprompt",
        )

    def _handle_pending(self, message: str) -> DialogueTurn:
        """Interpret the answer to the active question before ordinary NLP."""
        question = self.session.pending_question
        assert question is not None

        # 1. Resolve an outstanding decision about abandoning or switching tasks.
        if question.on_resolve == "resolve_task_switch":
            selected = self._chosen_intent(message, question)

            if selected == "ABANDON_DRAFT":
                self._clear_task()

                return DialogueTurn(
                    response="Draft discarded. No court was booked.",
                    interpretation=Interpretation(
                        text=message,
                        kind="intent",
                        intent="BOOK",
                    ),
                    action="abandon_booking",
                )

            if selected == "CANCEL_BOOKING":
                previous = self.session.suspended_question
                self.session.pending_question = previous
                self.session.suspended_question = None

                response = (
                    CANCELLATION_UNAVAILABLE + "Your current draft is unchanged."
                )

                if previous is not None:
                    response += "\n" + self._question_prompt(previous)

                return DialogueTurn(
                    response=response,
                    interpretation=Interpretation(
                        text=message,
                        kind="intent",
                        intent="CANCEL_BOOKING",
                    ),
                    action="existing_cancellation_unavailable",
                )

            return self._reprompt(message, question)

        # 2. Handle cancellation and availability requests without losing the draft.
        # Only direct cancellation requests may interrupt the active draft.
        cancellation = (
            cancellation_kind(message)
            if self.session.frame is not None else None
        )
        if cancellation == "negated":
            return DialogueTurn(
                response="Okay, I won't cancel anything. " + self._question_prompt(question),
                interpretation=Interpretation(text=message, kind="intent"),
                action="intent_response",
            )
        if cancellation == "question":
            answer = (
                CANCELLATION_UNAVAILABLE + NO_RESERVATION_CHANGED
            )
            return DialogueTurn(
                response=answer + "\n" + self._question_prompt(question),
                interpretation=Interpretation(text=message, kind="qa", answer=answer),
                action="qa_answer",
            )
        if cancellation == "request":
            self.session.suspended_question = question
            self.session.pending_question = PendingQuestion(
                kind="choice",
                expected=("ABANDON_DRAFT", "CANCEL_BOOKING"),
                on_resolve="resolve_task_switch",
            )
            return DialogueTurn(
                response=(
                    "Do you want to abandon your current draft, "
                    "or cancel an existing booking? " + NO_RESERVATION_CHANGED
                ),
                interpretation=Interpretation(
                    text=message, kind="intent", intent="CANCEL_BOOKING",
                ),
                action="clarify_task_switch",
            )

        if is_availability_request(message) and self.session.frame is not None:
            return DialogueTurn(
                response=(
                    "Finish or discard this draft before checking another slot. "
                    + self._question_prompt(question)
                ),
                interpretation=Interpretation(text=message, kind="intent", intent="AVAILABILITY"),
                action="intent_response",
            )

        # 3. Route replies to the active slot or confirmation handler.
        if question.kind == "slot":
            return self._handle_booking_slot(message, question)
        if question.kind == "confirm":
            return self._handle_booking_draft(message, question)

        # 4. Resolve top-level intent choices only when no draft is bypassed.
        # A fresh explicit booking request resolves a top-level intent choice.
        # Pass the original message to collection, preserving every supplied slot.
        # Never bypass an active draft, cancellation choice or confirmation.
        if (question.kind == "choice" and question.on_resolve == "route_intent"
                and self.session.frame is None and self._explicit_booking_request(message)):
            self.session.awaiting_name = False
            return self._start_booking(message, resolved_choice=True)

        selected = self._chosen_intent(message, question)
        if selected is not None:
            self.session.pending_question = None
            if selected in {"BOOK", "AVAILABILITY"}:
                return self._start_booking(message, resolved_choice=True, task=selected)
            if selected == "VIEW_BOOKINGS":
                turn = self._view_bookings(message)
                return DialogueTurn(turn.response, turn.interpretation, "resolve_choice")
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

        # 5. Handle contextual detours and reprompt if the choice is unresolved.
        # An ordinal that was not offered is not a general QA question.
        if CONTEXT_REFERENCE.fullmatch(message.casefold().strip(" .!?")):
            return self._reprompt(message, question)

        name_turn = self._name_turn(message, question)
        if name_turn is not None:
            return name_turn

        detour = self._detour_turn(
            message, question, excluded_intents=question.expected,
        )
        if detour is not None:
            return detour

        return self._reprompt(message, question)

    def process(self, message: str) -> DialogueTurn:
        """Interpret one message and update conversation context safely.

        Routing priority:
        1. Universal commands (exit, discard, reset, help) and court-count guard.
        2. Pending questions, including active booking/availability tasks.
        3. Idle-state identity handling and context-dependent replies.
        4. Rule-based booking, availability and modification requests.
        5. Similarity-based intent matching (clarify uncertain matches).
        6. Dataset QA when the matcher returns unknown.
        7. Fallback when neither component provides a reliable interpretation.

        Contextual replies and safety checks precede open-ended NLP so a
        short confirmation cannot accidentally trigger an unrelated request.
        """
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
        if command in EXIT_PHRASES | DISCARD_PHRASES | RESET_PHRASES:
            self.session.awaiting_name = False
            had_booking = self.session.frame is not None
            exiting = command in EXIT_PHRASES
            discarding = command in DISCARD_PHRASES
            task_action = "abandon_booking" if had_booking else "reset_context"
            responses = {
                "exit": (f"Goodbye, {self.session.name or 'friend'}!", "exit"),
                "discard": (
                    "Draft discarded. No booking has been made."
                    if had_booking else "There is no draft to discard.",
                    task_action,
                ),
                "reset": ("Okay, I've cleared the current task. How can I help?", task_action),
            }
            response, action = responses["exit" if exiting else "discard" if discarding else "reset"]
            self._clear_task()
            return DialogueTurn(
                response=response,
                interpretation=Interpretation(
                    text=message,
                    kind="exit" if exiting else "intent",
                    intent="BOOK" if discarding else None,
                ),
                action=action,
                should_exit=exiting,
            )

        if command in HELP_PHRASES:
            self.session.awaiting_name = False
            question = self.session.pending_question
            if question is None:
                answer = respond("HELP", message, self.session.name)
            else:
                answer = (
                    "I can help you finish this step. "
                    + self._question_prompt(question)
                    + " You can give a different value or type 'start over'."
                )
            return DialogueTurn(
                response=answer,
                interpretation=Interpretation(text=message, kind="intent", intent="HELP"),
                action="intent_response",
            )

        # A quantity greater than one is outside the single-court transaction
        # model. Do not silently collapse it into a one-court reservation.
        multiple_courts = re.search(
            r"\b(?:0*[2-9]\d*|0*[1-9]\d+|two|three|four|five|six|seven|eight|nine|ten|multiple|several)\s+"
            r"(?:(?:tennis|badminton)\s+)?courts\b", message, re.I,
        )
        if multiple_courts and (
            self.session.frame is not None
            or re.search(r"\b(?:book|reserve|want|need|like|rent)\b", message, re.I)
            or re.fullmatch(r"[\w\s]+[.!]?", message) and multiple_courts.start() == 0
        ):
            self.session.awaiting_name = False
            if self.session.frame is not None:
                # Keep the draft but make the scope explicit. Never treat the
                # multiple-court request as a confirmation or slot correction.
                question = self.session.pending_question
                reminder = (" Your previous single-court draft is unchanged. "
                            + self._question_prompt(question)) if question else ""
            else:
                reminder = " Please request a single court to begin."
            return DialogueTurn(
                response="I can book one court at a time." + reminder,
                interpretation=Interpretation(text=message, kind="intent", intent="BOOK"),
                action="reprompt",
            )

        if self.session.pending_question is not None:
            return self._handle_pending(message)

        if command in AFFIRMATIONS or command == "no":
            self.session.awaiting_name = False
            return DialogueTurn(
                response="There's nothing waiting for confirmation. Say 'book a court' to begin.",
                interpretation=Interpretation(text=message, kind="unknown"),
                action="fallback",
            )

        name_turn = self._name_turn(message)
        if name_turn is not None:
            return name_turn

        if CONTEXT_REFERENCE.fullmatch(command):
            return DialogueTurn(
                response="Which option are you referring to? Please tell me what you'd like to do.",
                interpretation=Interpretation(text=message, kind="unknown"),
                action="fallback",
            )

        if command in REPEAT_PHRASES:
            if self.session.last_confirmed_sport:
                return self._start_booking(message)
            return DialogueTurn(
                response=(
                    "I don't have a confirmed booking to repeat yet. "
                    "Say 'book a court' to start a new booking."
                ),
                interpretation=Interpretation(text=message, kind="unknown"),
                action="fallback",
            )

        if is_availability_request(message):
            return self._start_booking(message, task="AVAILABILITY")
        if command in {"badmington", "tenis"}:
            return self._start_booking(message)

        # Explicit booking requests have priority over similarity-based intent
        # ambiguity. Do not mistake a complete court request for a new choice.
        if self._explicit_booking_request(message) or self._implicit_booking_request(message):
            return self._start_booking(message)

        # Explicit requests to move an existing reservation are not cancellation.
        if re.search(r"\b(?:move|reschedule|modify|change)\b.*\b(?:booking|reservation)\b", message, re.I):
            return DialogueTurn(
                response=respond("MODIFY_BOOKING", message, self.session.name),
                interpretation=Interpretation(text=message, kind="intent", intent="MODIFY_BOOKING"),
                action="intent_response",
            )

        result = self.matcher.predict(message)
        interpretation = Interpretation.from_intent_result(message, result)

        if result.status == "unknown":
            qa_turn = self._qa_turn(message)
            if qa_turn is not None:
                return qa_turn
            return DialogueTurn(
                response=(
                    "I couldn't match that request. I can book badminton or tennis "
                    "courts and answer questions from my knowledge dataset. "
                    "Try 'book a tennis court tomorrow at 6pm' or 'help'."
                ),
                interpretation=interpretation,
                action="fallback",
            )

        if result.status == "ambiguous":
            # Both social intents are reversible and harmless. A neutral reply
            # is cheaper than a clarification turn; transactional ambiguity is not.
            if set(result.alternatives) == {"GREETING", "SMALL_TALK"}:
                person = f", {self.session.name}" if self.session.name else ""
                return DialogueTurn(
                    response=f"Hello{person}! How can I help?",
                    interpretation=interpretation,
                    action="intent_response",
                )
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

        if result.intent in {"BOOK", "AVAILABILITY"}:
            return self._start_booking(message, task=result.intent)
        if result.intent == "VIEW_BOOKINGS":
            return self._view_bookings(message)

        if result.intent == "GREETING" and self.session.name is None:
            self.session.awaiting_name = True
        return DialogueTurn(
            response=respond(
                result.intent, message, self.session.name,
                response_key=result.response_key,
                hour=self.clock().hour if result.intent == "GREETING" else None,
            ),
            interpretation=interpretation,
            action="intent_response",
        )
