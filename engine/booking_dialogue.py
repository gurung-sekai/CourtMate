"""Collect booking details without committing a reservation.

This module owns slot filling and draft-state transitions. It intentionally has
no access to a database or booking service.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from engine.booking_validator import (
    DEFAULT_BOOKING_POLICY, validate_date, validate_duration, validate_start_time,
)
from engine.uk_clock import to_uk_time
from engine.entity_extractor import extract_entities
from engine.booking_nlg import booking_summary, understood_details, readable_time
from engine.session import BookingFrame, DialoguePhase, PendingQuestion, SessionState


SLOT_ORDER = ("sport", "date", "start_time", "duration")
SLOT_PROMPTS = {
    "sport": "Which sport would you like: badminton or tennis?",
    "date": "What date would you like? Say 'tomorrow' or a UK date like '21/11'.",
    "start_time": "What time would you like? Please include am/pm or use 24-hour time.",
    "duration": "How long would you like the court for: 1 or 2 hours?",
}


BOOKING_POLICY = DEFAULT_BOOKING_POLICY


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
            "Reply 'yes' to book, or tell me what to change. "
            "Say 'discard draft' to stop without booking."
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
    rejected_past = any(e.slot == "date" and e.reason for e in result.entities)
    if result.entities:
        # New booking details make any earlier suggested times out of date.
        frame.offered_alternatives = ()
    explicit_correction = re.search(
        r"\b(?:make it|change(?: it)? to|move(?: it)? to|actually|instead|rather|yes but)\b",
        text, re.IGNORECASE,
    ) is not None
    # In the confirmation stage, a newly offered value is a correction even
    # without "make it". An ambiguous correction must clear the old slot.
    correcting = explicit_correction or (
        session.phase == DialoguePhase.AWAITING_CONFIRMATION
        and bool(result.entities)
        and not text.rstrip().endswith("?")
    )

    # The duration question explicitly offers 1 or 2 hours, so these short
    # replies are unambiguous ONLY when answering that particular question.
    question = session.pending_question
    if (
        question is not None and question.kind == "slot"
        and question.expected == "duration"
    ):
        short_answer = text.strip().casefold()
        if short_answer in {"1", "one", "2", "two"}:
            frame.slots["duration"] = 60 if short_answer in {"1", "one"} else 120

    # Fill duration before time so duration may disambiguate "at 9".
    for slot in ("sport", "date", "duration", "start_time"):
        matches = [entity for entity in result.entities if entity.slot == slot]
        if len(matches) != 1:
            if matches and correcting:
                frame.slots[slot] = None
            continue
        entity = matches[0]
        value = entity.value if entity.status == "resolved" else None

        # Use booking policy to remove impossible AM/PM interpretations.
        # Only make the choice when exactly one candidate is bookable.
        if slot == "start_time" and entity.status == "ambiguous" and entity.candidates:
            candidate_date = frame.slots["date"]
            if isinstance(candidate_date, str):
                day = date.fromisoformat(candidate_date)
            else:
                day = to_uk_time(now).date() + timedelta(days=1)
            allowed = [
                candidate for candidate in entity.candidates
                if isinstance(candidate, str)
                and not validate_start_time(candidate, booking_date=day,
                                            now=now, policy=BOOKING_POLICY)
                and not (
                    isinstance(frame.slots["duration"], int)
                    and validate_duration(frame.slots["duration"],
                                          start_time=candidate, policy=BOOKING_POLICY)
                )
            ]
            if len(allowed) == 1:
                value = allowed[0]

        if value is None:
            if slot == "date" and rejected_past:
                # Preserve the old date, but require a replacement before confirming.
                session.required_repair = "date"
            elif correcting:
                frame.slots[slot] = None
            continue
        before = text[max(0, entity.span[0] - 15):entity.span[0]]
        if re.search(r"\b(?:not|no|instead of)\s*$", before, re.IGNORECASE):
            continue
        frame.slots[slot] = value
        if slot == session.required_repair:
            session.required_repair = None

    # Enforce basic booking rules before presenting a draft for confirmation.
    # The booking service checks these rules and court availability again on 'yes'.
    policy = BOOKING_POLICY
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

    duration_value = frame.slots["duration"]
    if duration_value is not None:
        duration_issues = validate_duration(
            duration_value, start_time=frame.slots["start_time"],
            policy=policy,
        )
        if duration_issues:
            issue = duration_issues[0]
            if not validation_notice:
                validation_notice = issue.message + " "
            frame.slots[issue.field] = None

    changed = frame.slots != previous
    missing = session.required_repair or next((key for key in SLOT_ORDER if frame.slots[key] is None), None)

    if missing is None:
        session.phase = DialoguePhase.AWAITING_CONFIRMATION
        session.pending_question = PendingQuestion(
            kind="confirm", expected="BOOK", on_resolve="confirm_booking",
        )
        summary = booking_summary(frame.slots)
        return BookingUpdate(
            response=(
                f"I've recorded the following draft: {summary}. "
                "No reservation has been made. "
                "Reply 'yes' to book, or tell me what to change. "
                "Say 'discard draft' to stop."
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
    if rejected_past and missing == "date":
        notice = "That date is in the past. Which date would you like? "
    elif problem is not None and not validation_notice:
        if problem.status == "ambiguous" and problem.candidates:
            if missing == "start_time" and all(
                isinstance(candidate, str) and candidate.endswith(("30", "15", "45"))
                for candidate in problem.candidates
            ):
                notice = "Bookings must start on the hour (for example, 6pm). "
            else:
                options = [
                    readable_time(c) if missing == "start_time" and isinstance(c, str)
                    else str(c) for c in problem.candidates
                ]
                notice = f"That could mean {' or '.join(options)}. "
        elif problem.status == "ambiguous" and missing == "start_time":
            period = problem.text.casefold()
            if period in {"morning", "afternoon", "evening", "tonight"}:
                notice = (
                    f"{period.capitalize()} covers several times. "
                    "What time would you like, e.g. 6pm or 7pm? "
                )
            else:
                notice = "Please give a specific start time. "
        elif problem.status == "ambiguous" and missing == "duration":
            notice = "Please choose one duration: 1 or 2 hours. "
        elif problem.status == "unsupported":
            notice = "That sport isn't supported. "
        else:
            notice = "I couldn't use that value. "
    if prior.attempts == 2:
        examples = {
            "sport": "For example, 'tennis'. ",
            "date": "For example, 'tomorrow'. ",
            "start_time": "For example, '6pm'. ",
            "duration": "For example, '1 hour'. ",
        }
        notice += examples[missing]
    if prior.attempts >= 3:
        notice += "You can type 'start over' to abandon the draft. "

    # Repeat collected facts as implicit confirmation, and show progress.
    if changed and not rejected_past and not validation_notice and problem is None:
        known = understood_details(frame.slots)
        if known:
            notice += f"Got it: {known}. "
    remaining = sum(frame.slots[key] is None for key in SLOT_ORDER)
    if changed and remaining == 1 and not rejected_past:
        notice += "One more detail: "

    return BookingUpdate(
        response=f"{notice}{SLOT_PROMPTS[missing]}",
        action="start_booking" if initial else ("fill_slot" if changed else "reprompt"),
    )
