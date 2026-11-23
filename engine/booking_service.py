"""Simple in-memory court allocation, separate from chatbot dialogue.

Uses ordinary Python lists and conditionals. Booking records last only as
long as this BookingService instance exists; this is not persistent storage.
The dialogue manager calls create_booking only after an explicit confirmation.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from engine.booking_validator import (
    BookingPolicy,
    DEFAULT_BOOKING_POLICY,
    ValidationIssue,
    validate_complete_booking,
)
from engine.session import BookingFrame
from engine.booking_nlg import booking_summary


# Phase 0's fictional sports centre: two courts for each sport.
COURTS_BY_SPORT = {
    "badminton": ("B1", "B2"),
    "tennis": ("T1", "T2"),
}


@dataclass(frozen=True)
class BookingRecord:
    """A snapshot of one successful reservation."""

    booking_id: str
    owner: str
    court_id: str
    sport: str
    date: str
    start_time: str
    duration: int


@dataclass(frozen=True)
class BookingResult:
    """An outcome and an explanation the chatbot can present to the user."""

    status: str
    message: str
    booking: BookingRecord | None = None
    issues: tuple[ValidationIssue, ...] = ()

    @property
    def success(self) -> bool:
        return self.status == "created"


def _minutes(clock_time: str) -> int:
    """Convert an already validated HH:MM value into minutes since midnight."""
    hour, minute = map(int, clock_time.split(":"))
    return hour * 60 + minute


def _overlap(
    first_start: str,
    first_duration: int,
    second_start: str,
    second_duration: int,
) -> bool:
    """Intervals overlap only when they share time, not when they touch."""
    first = _minutes(first_start)
    second = _minutes(second_start)
    return first < second + second_duration and second < first + first_duration


class BookingService:
    """Check bookings and assign the first available court deterministically."""

    def __init__(
        self,
        policy: BookingPolicy = DEFAULT_BOOKING_POLICY,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.policy = policy
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._bookings: list[BookingRecord] = []
        self._next_id = 1

    def list_bookings(self, owner: str) -> tuple[BookingRecord, ...]:
        """Read only the records associated with the supplied session name.

        This prototype does not authenticate owners. Do not use it for a
        real-world booking service without proper identity checks.
        """
        if not isinstance(owner, str) or not owner.strip():
            return ()
        key = owner.strip().casefold()
        return tuple(
            booking for booking in self._bookings
            if booking.owner.casefold() == key
        )

    def bookings_by_reference(self, references: list[str]) -> tuple[BookingRecord, ...]:
        """Return snapshots of reservations created by the current dialogue session."""
        allowed = set(references)
        return tuple(booking for booking in self._bookings if booking.booking_id in allowed)

    def _owner_has_overlap(
        self, owner: str, day: str, start: str, duration: int
    ) -> bool:
        return any(
            booked.date == day
            and _overlap(start, duration, booked.start_time, booked.duration)
            for booked in self.list_bookings(owner)
        )

    def find_available(
        self,
        sport: str,
        day: str,
        start_time: str,
        duration: int,
        *,
        owner: str | None = None,
    ) -> tuple[str, ...]:
        """Return available court IDs for valid details (never reserve them).

        When an owner is supplied, overlapping bookings belonging to that
        owner also make the requested interval unavailable.
        """
        frame = BookingFrame(slots={
            "sport": sport,
            "date": day,
            "start_time": start_time,
            "duration": duration,
        })
        if validate_complete_booking(frame, policy=self.policy, now=self.clock()):
            return ()

        courts = COURTS_BY_SPORT.get(sport, ())
        if owner is not None and (
            not isinstance(owner, str) or not owner.strip()
            or self._owner_has_overlap(owner, day, start_time, duration)
        ):
            return ()

        available = []
        for court in courts:
            occupied = any(
                booking.court_id == court and booking.date == day
                and _overlap(
                    start_time, duration, booking.start_time, booking.duration
                )
                for booking in self._bookings
            )
            if not occupied:
                available.append(court)
        return tuple(available)

    def suggest_alternative_times(
        self,
        sport: str,
        day: str,
        start_time: str,
        duration: int,
        *,
        owner: str | None = None,
        limit: int = 3,
    ) -> tuple[str, ...]:
        """Find nearby free start times on the same date without booking them."""
        frame = BookingFrame(slots={
            "sport": sport, "date": day,
            "start_time": start_time, "duration": duration,
        })
        if (
            (owner is not None and (not isinstance(owner, str) or not owner.strip()))
            or limit < 1
            or validate_complete_booking(
                frame, policy=self.policy, now=self.clock()
            )
        ):
            return ()

        opening = (
            self.policy.opening_time.hour * 60
            + self.policy.opening_time.minute
        )
        closing = (
            self.policy.closing_time.hour * 60
            + self.policy.closing_time.minute
        )
        # Every offered time must start on the hour and finish by closing.
        first_hour = (opening + 59) // 60
        last_hour = (closing - duration) // 60
        nearby = []
        for hour in range(first_hour, last_hour + 1):
            candidate = f"{hour:02d}:00"
            if candidate == start_time:
                continue
            if self.find_available(
                sport, day, candidate, duration, owner=owner
            ):
                nearby.append(candidate)

        requested = _minutes(start_time)
        # Prefer the closest time; offer a later time first if equally close.
        nearby.sort(key=lambda candidate: (
            abs(_minutes(candidate) - requested),
            _minutes(candidate) < requested,
        ))
        return tuple(nearby[:limit])

    def create_booking(self, owner: str, frame: BookingFrame) -> BookingResult:
        """Revalidate and reserve exactly one court, or make no changes.

        This single-process prototype performs checks and insertion within
        one call. It is not designed for simultaneous multi-user access.
        """
        if not isinstance(owner, str) or not owner.strip():
            return BookingResult(
                status="identity_required",
                message="Please tell me your name before making a booking.",
            )

        issues = validate_complete_booking(
            frame, policy=self.policy, now=self.clock(),
        )
        if issues:
            return BookingResult(
                status="invalid",
                message=issues[0].message + " Please correct the booking details.",
                issues=issues,
            )

        slots = frame.slots
        sport = slots["sport"]
        day = slots["date"]
        start = slots["start_time"]
        duration = slots["duration"]

        if self._owner_has_overlap(owner, day, start, duration):
            return BookingResult(
                status="owner_overlap",
                message=(
                    "You already have a booking that overlaps this time. "
                    "Please choose another time."
                ),
            )

        available = self.find_available(sport, day, start, duration)
        if not available:
            return BookingResult(
                status="unavailable",
                message=(
                    "All courts for that sport are booked at that time. "
                    "Please choose another time."
                ),
            )

        # Store an immutable snapshot, not the caller's mutable booking frame.
        booking = BookingRecord(
            booking_id=f"CM{self._next_id:04d}",
            owner=owner.strip(),
            court_id=available[0],
            sport=sport,
            date=day,
            start_time=start,
            duration=duration,
        )
        self._bookings.append(booking)
        self._next_id += 1
        return BookingResult(
            status="created",
            message=(
                f"Court {booking.court_id} has been reserved for "
                f"{booking_summary(slots)}. "
                f"Booking reference: {booking.booking_id}."
            ),
            booking=booking,
        )
