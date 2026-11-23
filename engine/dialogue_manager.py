"""Manage CourtMate's conversational routing and pending questions."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from datetime import timezone
from engine.uk_clock import to_uk_time

from engine.booking_dialogue import BookingUpdate, collect_details, pending_prompt
from engine.booking_nlg import readable_time, readable_duration, booking_summary, readable_date
from engine.booking_service import BookingService
from engine.cancellation import cancellation_kind
from engine.entity_extractor import extract_entities
from engine.identity import extract_name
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
HELP_PHRASES = {"help", "what can i say", "what can i do", "what can you do"}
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



@dataclass(frozen=True)
class DialogueTurn:
    """The response, interpreted meaning and action from one turn."""

    response: str
    interpretation: Interpretation
    action: str
    should_exit: bool = False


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
                    response="I can check another slot after you finish or discard this draft. " + self._question_prompt(question),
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
        """Read session-owned records only; a name change cannot expose other sessions."""
        records = self.booking_service.bookings_by_reference(self.session.confirmed_booking_ids)
        if not records:
            answer = "You haven't confirmed any bookings in this conversation."
        else:
            lines = [
                f"{record.booking_id}: {record.sport}, {readable_date(record.date)} at "
                f"{readable_time(record.start_time)} for {readable_duration(record.duration)} "
                f"(court {record.court_id})"
                for record in records
            ]
            answer = "Your bookings in this conversation:\n" + "\n".join(lines)
        if question is not None:
            answer += "\n" + self._question_prompt(question)
        return DialogueTurn(
            response=answer,
            interpretation=Interpretation(text=message, kind="intent", intent="VIEW_BOOKINGS"),
            action="intent_response",
        )

    @staticmethod
    def _is_availability_request(message: str) -> bool:
        """Recognise an explicit availability question before booking imperatives."""
        return bool(
            re.search(r"\b(?:available|availability|free|vacant)\b", message, re.I)
            and re.search(r"\b(?:court|courts|tennis|badminton|squash|badmington)\b", message, re.I)
            and not re.match(r"^(?:please\s+)?(?:book|reserve)\b", message, re.I)
        )

    def _availability_update(self, update: BookingUpdate) -> BookingUpdate:
        """Check inventory without creating a reservation; offer booking separately."""
        frame = self.session.frame
        if frame is None or frame.task != "AVAILABILITY":
            return update
        slots = frame.slots
        sport, day, start, duration = (slots[key] for key in ("sport", "date", "start_time", "duration"))
        if self.session.phase != DialoguePhase.AWAITING_CONFIRMATION:
            if (self.session.pending_question and self.session.pending_question.expected == "duration"
                    and sport and day and start and duration is None):
                options = [
                    readable_duration(length) for length in (60, 120)
                    if self.booking_service.find_available(sport, day, start, length, owner=self.session.name)
                ]
                answer = (
                    f"Available for {' or '.join(options)} at {readable_time(start)}. "
                    if options else "No court is available for either supported duration at that time. "
                )
                if not options:
                    frame.slots["start_time"] = None
                    self.session.pending_question = PendingQuestion("slot", "start_time", "fill_slot")
                    return BookingUpdate(answer + "Which other time would you like to check?", "booking_unavailable")
                return BookingUpdate(answer + "How long would you like to check: 1 or 2 hours?", update.action)
            return update
        available = self.booking_service.find_available(
            sport, day, start, duration, owner=self.session.name,
        )
        if available:
            # Only the subsequent explicit approval can create the booking.
            frame.task = "BOOK"
            return BookingUpdate(
                f"Yes, a court is available for {booking_summary(slots)}. "
                "No reservation has been made. Reply 'yes' to book, or 'discard draft' to stop.",
                update.action,
            )
        alternatives = self.booking_service.suggest_alternative_times(
            sport, day, start, duration, owner=self.session.name,
        )
        frame.offered_alternatives = alternatives
        # Do not leave a confirmable draft for a slot known to be unavailable.
        summary = booking_summary(slots)
        frame.slots["start_time"] = None
        self.session.phase = DialoguePhase.COLLECTING
        self.session.pending_question = PendingQuestion("slot", "start_time", "fill_slot")
        options = ", ".join(readable_time(value) for value in alternatives)
        reply = f"That slot is not available for {summary}. "
        if options:
            reply += f"Other available times on that date: {options}. "
        else:
            reply += "No other times are available on that date. You can give another date. "
        return BookingUpdate(reply + "Which time would you like? No booking has been made.", "booking_unavailable")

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

        extraction = extract_entities(message, now=self.clock())
        # A question or an instruction-like digression can be answered without
        # changing the booking. Do not reinterpret short slot answers as detours.
        if not extraction.entities and len(message.split()) >= 3 and (
            message.endswith("?")
            or message.casefold().startswith(("what ", "how ", "who ", "can ", "could "))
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
                self.session.required_repair = None
                self.session.frame = None
                self.session.phase = DialoguePhase.IDLE
                self.session.pending_question = None
                self.session.suspended_question = None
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
            selection = None
            numeric = re.fullmatch(r"(?:option\s+)?([1-9])", command)
            if numeric:
                selection = int(numeric.group(1)) - 1
            elif command in ORDINALS:
                selection = ORDINALS[command]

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
        if re.match(r"^(?:what|who|where|when|why|how|can|could|is|are|do|does)\b", message, re.I):
            detour = self._detour_turn(message, question, excluded_intents={"BOOK", "GOODBYE"})
            if detour is not None:
                return detour
            return DialogueTurn(
                response="I couldn't find a reliable answer. Your draft is unchanged. " + pending_prompt(question),
                interpretation=Interpretation(text=message, kind="unknown"),
                action="reprompt",
            )

        # Any message with booking details (including "yes but 8pm") is a
        # correction, not consent. Slot collection validates it again.
        extraction = extract_entities(message, now=self.clock())
        if extraction.entities:
            update = collect_details(self.session, message, now=self.clock())
            needs_clarification = self.session.phase == DialoguePhase.COLLECTING
            prefix = (
                "I need to clarify that change. "
                if needs_clarification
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

        if question.on_resolve == "resolve_task_switch":
            selected = self._chosen_intent(message, question)

            if selected == "ABANDON_DRAFT":
                self.session.frame = None
                self.session.pending_question = None
                self.session.suspended_question = None
                self.session.phase = DialoguePhase.IDLE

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
                    "Cancelling an existing booking is not available yet. "
                    "Your current draft is unchanged."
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
                "Cancelling an existing booking is not available yet. "
                "No reservation has been changed."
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
                    "or cancel an existing booking? "
                    "No reservation has been changed."
                ),
                interpretation=Interpretation(
                    text=message, kind="intent", intent="CANCEL_BOOKING",
                ),
                action="clarify_task_switch",
            )

        if self._is_availability_request(message) and self.session.frame is not None:
            return DialogueTurn(
                response="Finish or discard this draft before checking another slot. " + self._question_prompt(question),
                interpretation=Interpretation(text=message, kind="intent", intent="AVAILABILITY"),
                action="intent_response",
            )

        if question.kind == "slot":
            return self._handle_booking_slot(message, question)
        if question.kind == "confirm":
            return self._handle_booking_draft(message, question)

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
            self.session.awaiting_name = False
            name = self.session.name
            self.session.pending_question = None
            self.session.suspended_question = None
            self.session.frame = None
            self.session.required_repair = None
            self.session.phase = DialoguePhase.IDLE
            return DialogueTurn(
                response=f"Goodbye, {name or 'friend'}!",
                interpretation=Interpretation(text=message, kind="exit"),
                action="exit",
                should_exit=True,
            )

        if command in DISCARD_PHRASES:
            self.session.awaiting_name = False
            had_booking = self.session.frame is not None
            self.session.pending_question = None
            self.session.suspended_question = None
            self.session.frame = None
            self.session.required_repair = None
            self.session.phase = DialoguePhase.IDLE
            return DialogueTurn(
                response=("Draft discarded. No booking has been made."
                          if had_booking else "There is no draft to discard."),
                interpretation=Interpretation(text=message, kind="intent", intent="BOOK"),
                action="abandon_booking" if had_booking else "reset_context",
            )

        if command in RESET_PHRASES:
            self.session.awaiting_name = False
            had_booking = self.session.frame is not None
            self.session.pending_question = None
            self.session.suspended_question = None
            self.session.frame = None
            self.session.required_repair = None
            self.session.phase = DialoguePhase.IDLE
            return DialogueTurn(
                response="Okay, I've cleared the current task. How can I help?",
                interpretation=Interpretation(text=message, kind="intent"),
                action="abandon_booking" if had_booking else "reset_context",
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

        if self.session.pending_question is not None:
            return self._handle_pending(message)

        if command in AFFIRMATIONS or command == "no":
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

        if self._is_availability_request(message):
            return self._start_booking(message, task="AVAILABILITY")
        if command == "badmington":
            return DialogueTurn(
                response="Did you mean badminton? Say 'book badminton' to begin.",
                interpretation=Interpretation(text=message, kind="unknown"),
                action="fallback",
            )

        # Explicit booking requests have priority over similarity-based intent
        # ambiguity. Do not mistake a complete court request for a new choice.
        if re.match(r"^(?:please\s+)?(?:book|reserve)\b", message, re.IGNORECASE):
            entities = extract_entities(message, now=self.clock())
            if any(e.slot == "sport" for e in entities.entities) or re.search(r"\bcourt\b", message, re.IGNORECASE):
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
