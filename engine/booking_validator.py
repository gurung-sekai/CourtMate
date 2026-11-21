
"""Validate sports court bookings against configurable policies."""

import re
from dataclasses import dataclass
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from engine.session import BookingFrame


@dataclass(frozen=True)
class BookingPolicy:
    """Define configurable sports centre policies."""

    allowed_sports: frozenset[str]
    max_advance_days: int = 14
    opening_time: time = time(8, 0)
    closing_time: time = time(22, 0)
    timezone_name: str = "Europe/London"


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
                    "Bookings must start between "
                    f"{policy.opening_time.strftime('%H:%M')} and "
                    f"{policy.closing_time.strftime('%H:%M')}."
                )
            ),
        )

    # 4. Compare against the centre's local time, not the caller's zone.
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be a timezone-aware datetime")

    local_now = now.astimezone(ZoneInfo(policy.timezone_name))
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

    # 5. The start time is valid.
    return ()


