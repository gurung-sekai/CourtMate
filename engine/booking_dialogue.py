"""Collect booking details without making a reservation."""

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from engine.booking_validator import (
    DEFAULT_BOOKING_POLICY, validate_date, validate_duration, validate_start_time,
)
from engine.uk_clock import to_uk_time
from engine.entity_extractor import ExtractionResult, extract_entities, time_period
from engine.booking_nlg import (
    SPORT_PROMPT, booking_summary, readable_date, readable_duration, readable_time,
    understood_details,
)
from engine.session import BookingFrame, DialoguePhase, PendingQuestion, SessionState


SLOT_ORDER = ("sport", "date", "start_time", "duration")
SLOT_PROMPTS = {
    "sport": SPORT_PROMPT,
    "date": "What date would you like? Say 'tomorrow' or a UK date like '21/11'.",
    "start_time": "What time would you like? Please include am/pm or use 24-hour time.",
    "duration": "How long would you like the court for: 1 or 2 hours?",
}


BOOKING_POLICY = DEFAULT_BOOKING_POLICY


@dataclass(frozen=True)
class BookingUpdate:
    """Store the draft update and reply."""

    response: str
    action: str


PERIOD_EXAMPLES = {
    "morning": "8am or 9am",
    "afternoon": "2pm or 3pm",
    "evening": "6pm or 7pm",
    "tonight": "6pm or 7pm",
}


def period_prompt(period: str) -> str:
    return f"What time would you like, e.g. {PERIOD_EXAMPLES[period]}?"


def pending_prompt(question: PendingQuestion, period: str | None = None) -> str:
    """Explain the question waiting for an answer."""
    if question.kind == "slot":
        assert isinstance(question.expected, str)
        if question.expected == "start_time" and period:
            return period_prompt(period)
        return SLOT_PROMPTS[question.expected]
    if question.kind == "confirm":
        return (
            "Reply 'yes' to book, or tell me what to change. "
            "Say 'discard draft' to stop without booking."
        )
    raise ValueError("Choice questions are handled by the dialogue manager.")


def _merge_slots(session: SessionState, frame: BookingFrame, result: ExtractionResult, text: str, *,
                 now: datetime, correcting: bool, spoken_period: str | None,
                 rejected_past: bool) -> None:
    """Update booking details without guessing unclear changes."""
    # Fill duration before time so duration may disambiguate "at 9".
    for slot in ("sport", "date", "duration", "start_time"):
        matches = [entity for entity in result.entities if entity.slot == slot]
        if slot == "date" and rejected_past:
            continue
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
            if correcting or (slot == "start_time" and spoken_period):
                frame.slots[slot] = None
            continue
        before = text[max(0, entity.span[0] - 15):entity.span[0]]
        if re.search(r"\b(?:not|no|instead of)\s*$", before, re.IGNORECASE):
            continue
        frame.slots[slot] = value
        if slot == session.required_repair:
            session.required_repair = None



def _validate_slots(frame: BookingFrame, now: datetime) -> str:
    """Remove invalid details and explain the first problem."""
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

    return validation_notice


def _restore_cleared_slots(frame: BookingFrame, previous: dict, now: datetime) -> list[str]:
    """Put back valid details that an unusable change removed.

    A value is restored only if the whole draft is still valid with it.
    For example, a new 9pm start can make an old 2-hour length invalid.
    """
    restored = []
    for slot in SLOT_ORDER:
        if frame.slots[slot] is not None or previous[slot] is None:
            continue
        trial = BookingFrame(slots={**frame.slots, slot: previous[slot]})
        if not _validate_slots(trial, now):
            frame.slots[slot] = previous[slot]
            restored.append(slot)
    return restored


def slot_value(slots: dict, slot: str) -> str:
    """Show one booking detail in words."""
    value = slots[slot]
    if slot == "date":
        return readable_date(value)
    if slot == "start_time":
        return readable_time(value)
    if slot == "duration":
        return readable_duration(value)
    return str(value)


SLOT_LABELS = {
    "sport": "sport",
    "date": "date",
    "start_time": "start time",
    "duration": "duration",
}

KEEP_PHRASES = {
    "keep it", "keep that", "keep it the same", "keep the old one",
    "leave it", "leave it as it is", "no change", "don't change it",
}


def collect_details(
    session: SessionState,
    text: str,
    *,
    now: datetime,
    initial: bool = False,
    force_correction: bool = False,
) -> BookingUpdate:
    """Add booking details and leave unclear values unresolved."""
    # 1. Initialise or reuse the draft before extracting booking details.
    frame = session.frame
    if frame is None:
        frame = BookingFrame()
        session.frame = frame

    previous = dict(frame.slots)
    repair = session.required_repair
    if (
        repair is not None and frame.slots[repair] is not None
        and text.casefold().strip(" .!?") in KEEP_PHRASES
    ):
        # The user chose to keep the detail they were asked to change.
        session.required_repair = None
    question = session.pending_question
    expecting_time = bool(question and question.kind == "slot" and question.expected == "start_time")
    spoken_period = time_period(text)
    result = extract_entities(
        text, now=now, expected_time=expecting_time,
        period_hint=frame.time_period,
    )
    if spoken_period:
        frame.time_period = spoken_period
    rejected_past = any(e.slot == "date" and e.status == "invalid" and e.reason for e in result.entities)
    if rejected_past:
        session.required_repair = "date"
    if result.entities:
        # New booking details make any earlier suggested times out of date.
        frame.offered_alternatives = ()
    # 2. Distinguish corrections from ordinary slot filling.
    explicit_correction = re.search(
        r"\b(?:make it|change(?: it)? to|move(?: it)? to|actually|instead|rather|yes but)\b",
        text, re.IGNORECASE,
    ) is not None
    # In the confirmation stage, a newly offered value is a correction even
    # without "make it". An unclear correction clears the slot here; the old
    # value is restored after validation and asked about again.
    # The dialogue manager can recognise a question-shaped correction too.
    correcting = force_correction or explicit_correction or (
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

    # 3. Merge recognised slots and revalidate the combined draft.
    _merge_slots(session, frame, result, text, now=now, correcting=correcting,
                 spoken_period=spoken_period, rejected_past=rejected_past)
    validation_notice = _validate_slots(frame, now)

    if frame.slots["start_time"] is not None:
        frame.time_period = None

    # An invalid or unclear change must not delete a valid detail. Keep the
    # old value, but ask about it again so 'yes' cannot confirm by accident.
    restored = _restore_cleared_slots(frame, previous, now)
    if restored and session.required_repair is None:
        session.required_repair = restored[0]

    changed = frame.slots != previous
    missing = session.required_repair or next((key for key in SLOT_ORDER if frame.slots[key] is None), None)

    # 4. A complete draft still requires explicit confirmation.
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

    # 5. Ask for the first unresolved slot and track repeated attempts.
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

    # 6. Explain invalid or ambiguous input before repeating the prompt.
    problem = next(
        (entity for entity in result.entities
         if entity.slot == missing and entity.status != "resolved"),
        None,
    )
    notice = validation_notice
    prompt = SLOT_PROMPTS[missing]
    if missing == "start_time" and frame.time_period:
        prompt = period_prompt(frame.time_period)
    vague_period = bool(
        missing == "start_time" and problem and problem.status == "ambiguous"
        and problem.text.casefold() in PERIOD_EXAMPLES
    )
    if rejected_past and missing == "date":
        notice = "That date is in the past. "
    elif problem is not None and not validation_notice:
        if problem.reason and missing == "sport" and problem.text.casefold() in {"badmington", "tenis"}:
            target = "badminton" if problem.text.casefold() == "badmington" else "tennis"
            prior.on_resolve = f"confirm_{target}"
            return BookingUpdate(f"Did you mean {target}? Reply yes, no, or name the sport.", "start_booking" if initial else "reprompt")
        elif problem.reason:
            notice = problem.reason + " "
        elif vague_period:
            notice = f"{problem.text.capitalize()} covers several times. "
        elif problem.status == "ambiguous" and missing == "start_time" and not problem.candidates:
            notice = "Please give a specific start time. "
        elif problem.status == "ambiguous" and problem.candidates:
            if missing == "start_time" and all(
                isinstance(candidate, str) and candidate.endswith(("30", "15", "45"))
                for candidate in problem.candidates
            ):
                notice = "Bookings must start on the hour (for example, 6pm). "
            else:
                candidates = problem.candidates
                if missing == "start_time":
                    day = (date.fromisoformat(frame.slots["date"]) if isinstance(frame.slots["date"], str)
                           else to_uk_time(now).date() + timedelta(days=1))
                    candidates = tuple(c for c in candidates if isinstance(c, str)
                                       and not validate_start_time(c, booking_date=day, now=now, policy=BOOKING_POLICY)
                                       and not (isinstance(frame.slots["duration"], int) and validate_duration(
                                           frame.slots["duration"], start_time=c, policy=BOOKING_POLICY)))
                options = [
                    readable_time(c) if missing == "start_time" and isinstance(c, str)
                    else readable_date(c) if missing == "date" and isinstance(c, str)
                    else str(c) for c in candidates
                ]
                if not options:
                    notice = "None of those times fits the booking rules. "
                elif missing == "start_time" and len(options) == 1:
                    notice = f"Only {options[0]} fits the booking rules. "
                else:
                    notice = f"That could mean {' or '.join(options)}. "
        elif problem.status == "ambiguous" and missing == "duration":
            notice = "That could mean more than one duration. "
        elif problem.status == "unsupported":
            notice = "That sport isn't supported. We only have badminton and tennis courts. "
        else:
            notice = "I couldn't use that value. "
    if not changed and not result.entities and text.strip() and missing == "start_time":
        notice = "I couldn't recognise a start time. " + notice
    # Say which old value is still in the draft and how to keep it.
    kept_notice = keep_hint = ""
    if missing == session.required_repair and frame.slots[missing] is not None:
        if not notice and any(entity.slot == missing for entity in result.entities):
            notice = "I couldn't use that change. "
        kept = slot_value(frame.slots, missing)
        kept_notice = f"I've kept the {SLOT_LABELS[missing]} as {kept}. "
        keep_hint = f" Or say 'keep it' to keep {kept}."
    # Pearl (2017), Designing Voice User Interfaces, ch. 2, Escalating Error.
    # https://www.oreilly.com/library/view/designing-voice-user/9781491955406/ch02.html
    if prior.attempts == 2 and not frame.time_period:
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
    elif changed and vague_period and not validation_notice:
        known = understood_details(frame.slots)
        if known:
            notice = known[0].upper() + known[1:] + ". " + notice
    remaining = sum(frame.slots[key] is None for key in SLOT_ORDER)
    if changed and remaining == 1 and not rejected_past and problem is None and not validation_notice:
        notice += "One more detail: "

    return BookingUpdate(
        response=f"{notice}{kept_notice}{prompt}{keep_hint}",
        action="start_booking" if initial else ("fill_slot" if changed else "reprompt"),
    )
