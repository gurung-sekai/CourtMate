"""Collect booking details without committing a reservation.

This module owns slot filling and draft-state transitions. It intentionally has
no access to a database or booking service.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime

from engine.booking_validator import BookingPolicy, validate_date, validate_start_time
from engine.uk_clock import to_uk_time
from engine.entity_extractor import extract_entities
from engine.session import BookingFrame, DialoguePhase, PendingQuestion, SessionState


SLOT_ORDER = ("sport", "date", "start_time", "duration")
SLOT_PROMPTS = {
    "sport": "Which sport would you like: badminton or tennis?",
    "date": "What date would you like? Say 'tomorrow' or a UK date like '21/11'.",
    "start_time": "What time would you like? Please include am/pm or use 24-hour time.",
    "duration": "How long would you like the court for? For example, 'one hour'.",
}


@dataclass(frozen=True)
class BookingUpdate:
    """The state transition and user-facing explanation for a draft."""

    response: str
    action: str


def pending_prompt(question: PendingQuestion) -> str:
    """Describe a slot or draft question to the user."""
    if question.kind == "slot":
        assert isinstance(question.expected, str)
        return SLOT_PROMPTS[question.expected]
    if question.kind == "confirm":
        return (
            "This is only a draft; booking confirmation is not available yet. "
            "Correct any detail, or type 'start over'."
        )
    raise ValueError("Choice questions are handled by the dialogue manager.")


def collect_details(
    session: SessionState,
    text: str,
    *,
    now: datetime,
    initial: bool = False,
) -> BookingUpdate:
    """Merge one utterance into a booking frame, retaining ambiguities."""
    frame = session.frame
    if frame is None:
        frame = BookingFrame()
        session.frame = frame

    previous = dict(frame.slots)
    result = extract_entities(text, now=now)

    for slot in SLOT_ORDER:
        matches = [entity for entity in result.entities if entity.slot == slot]
        if len(matches) != 1 or matches[0].status != "resolved":
            continue
        entity = matches[0]
        before = text[max(0, entity.span[0] - 15):entity.span[0]]
        # Prevent simple negative mentions from being entered as positive slots.
        if re.search(r"\b(?:not|no|instead of)\s*$", before, re.IGNORECASE):
            continue
        frame.slots[slot] = entity.value

    # Enforce implemented business rules before treating a draft as ready.
    # Duration and availability checks will be added in later phases.
    policy = BookingPolicy(allowed_sports=frozenset({"badminton", "tennis"}))
    validation_notice = ""
    date_value = frame.slots["date"]
    if date_value is not None:
        date_issues = validate_date(
            date_value, today=to_uk_time(now).date(), policy=policy
        )
        if date_issues:
            validation_notice = date_issues[0].message + " "
            frame.slots["date"] = None

    time_value = frame.slots["start_time"]
    date_value = frame.slots["date"]
    if time_value is not None and isinstance(date_value, str):
        time_issues = validate_start_time(
            time_value, booking_date=date.fromisoformat(date_value),
            now=now, policy=policy,
        )
        if time_issues:
            validation_notice = time_issues[0].message + " "
            frame.slots["start_time"] = None

    changed = frame.slots != previous
    missing = next((key for key in SLOT_ORDER if frame.slots[key] is None), None)

    if missing is None:
        session.phase = DialoguePhase.AWAITING_CONFIRMATION
        session.pending_question = PendingQuestion(
            kind="confirm", expected="BOOK", on_resolve="confirm_booking",
        )
        summary = (
            f"{frame.slots['sport']} on {frame.slots['date']} "
            f"at {frame.slots['start_time']} for {frame.slots['duration']} minutes"
        )
        return BookingUpdate(
            response=(
                f"I've recorded the following draft: {summary}. "
                "No reservation has been made. Booking confirmation is not available yet. "
                "You can correct a detail or type 'start over'."
            ),
            action="start_booking" if initial else "await_confirmation",
        )

    session.phase = DialoguePhase.COLLECTING
    prior = session.pending_question
    if (
        prior is not None and prior.kind == "slot"
        and prior.expected == missing and not changed
    ):
        prior.attempts += 1
    else:
        prior = PendingQuestion(
            kind="slot", expected=missing, on_resolve="fill_slot",
        )
    session.pending_question = prior

    problem = next(
        (entity for entity in result.entities
         if entity.slot == missing and entity.status != "resolved"),
        None,
    )
    notice = validation_notice
    if problem is not None and not validation_notice:
        if problem.status == "ambiguous" and problem.candidates:
            notice = f"That could mean {' or '.join(map(str, problem.candidates))}. "
        elif problem.status == "unsupported":
            notice = "That sport isn't supported. "
        else:
            notice = "I couldn't use that value. "
    if prior.attempts >= 3:
        notice += "You can type 'start over' to abandon the draft. "

    return BookingUpdate(
        response=f"{notice}{SLOT_PROMPTS[missing]}",
        action="start_booking" if initial else ("fill_slot" if changed else "reprompt"),
    )
