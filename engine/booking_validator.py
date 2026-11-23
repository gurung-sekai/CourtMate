
"""Validate sports court bookings against configurable policies."""

import re
from dataclasses import dataclass
from datetime import date, datetime, time
from engine.uk_clock import to_uk_time

from engine.session import BookingFrame
from engine.booking_nlg import readable_time


@dataclass(frozen=True)
class BookingPolicy:
    """Define configurable sports centre policies."""

    allowed_sports: frozenset[str]
    max_advance_days: int = 14
    opening_time: time = time(8, 0)
    closing_time: time = time(22, 0)
    allowed_durations: tuple[int, ...] = (60, 120)


# One policy is shared by draft collection and the booking service.
DEFAULT_BOOKING_POLICY = BookingPolicy(
    allowed_sports=frozenset({"badminton", "tennis"})
)


@dataclass(frozen=True)
class ValidationIssue:
    """Describe why a booking detail is unacceptable."""

    field: str
    code: str
    message: str


def validate_booking(
    frame: BookingFrame,
    *,
    policy: BookingPolicy
) -> tuple[ValidationIssue, ...]:
    """Return any validation problems found in the booking."""

    issues: list[ValidationIssue] = []

    sport = frame.slots.get("sport")

    # Check 1: Has the user provided a sport?
    if sport is None or sport == "":
        issues.append(
            ValidationIssue(
                field="sport",
                code="missing_sport",
                message="Please choose a sport to book."
            )
        )

    # Check 2: Does the sports centre support it?
    elif sport not in policy.allowed_sports:
        supported = sorted(policy.allowed_sports)
        if not supported:
            message = "Sorry, no sports are currently available for booking."
        elif len(supported) == 1:
            message = f"Sorry, we only support {supported[0]} bookings."
        else:
            names = ", ".join(supported[:-1]) + f" and {supported[-1]}"
            message = f"Sorry, we only support {names} bookings."

        issues.append(
            ValidationIssue(
                field="sport",
                code="unsupported_sport",
                message=message,
            )
        )

    return tuple(issues)


def validate_date(
    value: str | int | None,
    *,
    today: date,
    policy: BookingPolicy
) -> tuple[ValidationIssue, ...]:
    """Validate a date using the centre's booking policy."""

    # 1. Check whether a date was supplied.
    if value is None or value == "":
        return (
            ValidationIssue(
                field="date",
                code="missing_date",
                message="Please provide a booking date."
            ),
        )

    # 2. Check that the value is a valid ISO date.
    try:
        if not isinstance(value, str):
            raise ValueError("Expected a date string.")

        booking_date = date.fromisoformat(value)

        if booking_date.isoformat() != value:
            raise ValueError("Expected YYYY-MM-DD format.")

    except ValueError:
        return (
            ValidationIssue(
                field="date",
                code="invalid_date",
                message="Please enter a valid date in YYYY-MM-DD format."
            ),
        )

    # 3. Reject dates that have already passed.
    if booking_date < today:
        return (
            ValidationIssue(
                field="date",
                code="past_date",
                message="You cannot book a date in the past."
            ),
        )

    # 4. Check the advance-booking window.
    days_ahead = (booking_date - today).days

    if days_ahead > policy.max_advance_days:
        return (
            ValidationIssue(
                field="date",
                code="outside_booking_window",
                message=(
                    "Bookings can only be made up to "
                    f"{policy.max_advance_days} days in advance."
                )
            ),
        )

    # 5. The date is valid.
    return ()

def validate_start_time(
    value: str | int | None,
    *,
    booking_date: date,
    now: datetime,
    policy: BookingPolicy
) -> tuple[ValidationIssue, ...]:
    """Validate a booking start time against centre policies."""

    # 1. Check whether a start time was supplied.
    if value is None or value == "":
        return (
            ValidationIssue(
                field="start_time",
                code="missing_start_time",
                message="Please provide a booking start time."
            ),
        )

    # 2. Validate the canonical HH:MM format.
    if (
        not isinstance(value, str)
        or re.fullmatch(r"\d{2}:\d{2}", value) is None
    ):
        return (
            ValidationIssue(
                field="start_time",
                code="invalid_start_time",
                message="Please enter a valid time in HH:MM format."
            ),
        )

    try:
        start_time = time.fromisoformat(value)
    except ValueError:
        return (
            ValidationIssue(
                field="start_time",
                code="invalid_start_time",
                message="Please enter a valid time in HH:MM format."
            ),
        )

    # 3. Check the centre's opening hours.
    if not (
        policy.opening_time <= start_time < policy.closing_time
    ):
        return (
            ValidationIssue(
                field="start_time",
                code="outside_opening_hours",
                message=(
                    "The centre is open from "
                    f"{readable_time(policy.opening_time.strftime('%H:%M'))}–"
                    f"{readable_time(policy.closing_time.strftime('%H:%M'))}. "
                    "Bookings must finish by closing time."
                )
            ),
        )

    # 4. Compare against the centre's local time, not the caller's zone.
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be a timezone-aware datetime")

    local_now = to_uk_time(now)
    if booking_date == local_now.date():
        current_time = local_now.time().replace(tzinfo=None)

        if start_time <= current_time:
            return (
                ValidationIssue(
                    field="start_time",
                    code="past_start_time",
                    message="The requested start time has already passed."
                ),
            )

    # Phase 0: reservations begin on the hour, not at half-hour times.
    if start_time.minute != 0:
        return (
            ValidationIssue(
                field="start_time",
                code="not_on_the_hour",
                message="Bookings must start on the hour (for example, 7pm).",
            ),
        )

    # 5. The start time is valid.
    return ()



def validate_duration(
    value: str | int | None,
    *,
    start_time: str | int | None,
    policy: BookingPolicy,
) -> tuple[ValidationIssue, ...]:
    """Validate an allowed duration and the resulting closing time."""
    if value is None or value == "":
        return (ValidationIssue("duration", "missing_duration",
                                "How long would you like to book for?"),)

    if type(value) is not int:
        return (ValidationIssue("duration", "invalid_duration",
                                "Please give the duration in minutes."),)

    if value not in policy.allowed_durations:
        return (ValidationIssue("duration", "unsupported_duration",
                                "Bookings are 1 or 2 hours."),)

    # Standalone validation cannot check a finishing time without a valid start.
    if not isinstance(start_time, str) or not re.fullmatch(r"\d{2}:\d{2}", start_time):
        return ()
    try:
        start = time.fromisoformat(start_time)
    except ValueError:
        return ()

    finish_minutes = start.hour * 60 + start.minute + value
    close_minutes = policy.closing_time.hour * 60 + policy.closing_time.minute
    if finish_minutes > close_minutes:
        latest_start = close_minutes - value
        suggestion = f"{latest_start // 60:02d}:{latest_start % 60:02d}"
        return (ValidationIssue(
            "start_time", "booking_exceeds_closing",
            f"A {value // 60}-hour booking must start by {readable_time(suggestion)} "
            "to finish before the centre closes.",
        ),)
    return ()


def validate_complete_booking(
    frame: BookingFrame,
    *,
    policy: BookingPolicy,
    now: datetime,
) -> tuple[ValidationIssue, ...]:
    """Validate all booking fields before a reservation can be stored.

    This reuses the field checks used during conversation, but does not trust
    that a caller has already collected or validated the draft.
    """
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be a timezone-aware datetime")

    issues = list(validate_booking(frame, policy=policy))
    slots = frame.slots
    day_value = slots.get("date")
    date_issues = validate_date(day_value, today=to_uk_time(now).date(), policy=policy)
    issues.extend(date_issues)

    start = slots.get("start_time")
    if not date_issues:
        issues.extend(validate_start_time(
            start,
            booking_date=date.fromisoformat(day_value),
            now=now,
            policy=policy,
        ))
    elif start is None or start == "":
        issues.append(ValidationIssue(
            "start_time", "missing_start_time", "Please provide a booking start time."
        ))
    # Date format errors should be repaired before checking relative times.

    issues.extend(validate_duration(
        slots.get("duration"), start_time=start, policy=policy,
    ))
    return tuple(issues)
