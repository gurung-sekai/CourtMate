"""Manage court bookings in memory.

Bookings are not saved permanently. The dialogue manager calls
create_booking only after clear user approval.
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


# Fictional centre policy: two courts per sport.
COURTS_BY_SPORT = {
    "badminton": ("B1", "B2"),
    "tennis": ("T1", "T2"),
}


@dataclass(frozen=True)
class BookingRecord:
    """Store a confirmed booking."""

    booking_id: str
    owner: str
    court_id: str
    sport: str
    date: str
    start_time: str
    duration: int


@dataclass(frozen=True)
class BookingResult:
    """Store the booking result and message."""

    status: str
    message: str
    booking: BookingRecord | None = None
    issues: tuple[ValidationIssue, ...] = ()

    @property
    def success(self) -> bool:
        return self.status == "created"


def _minutes(clock_time: str) -> int:
    """Convert a valid HH:MM time to minutes since midnight."""
    hour, minute = map(int, clock_time.split(":"))
    return hour * 60 + minute


def _overlap(
    first_start: str,
    first_duration: int,
    second_start: str,
    second_duration: int,
) -> bool:
    """Check if two bookings share time, not just an end or start point."""
    first = _minutes(first_start)
    second = _minutes(second_start)
    return first < second + second_duration and second < first + first_duration


class BookingService:
    """Check bookings and assign the first free court."""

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
        """List bookings for a name.

        Names are not verified. This is not a real booking service.
        """
        if not isinstance(owner, str) or not owner.strip():
            return ()
        key = owner.strip().casefold()
        return tuple(
            booking for booking in self._bookings
            if booking.owner.casefold() == key
        )

    def bookings_by_reference(self, references: list[str]) -> tuple[BookingRecord, ...]:
        """List bookings made in the current chat."""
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
        """Find free courts without booking them.

        If a name is given, also check that person's other bookings.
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
        """Suggest nearby free times on the same date."""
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

    def check_conflict(
        self, frame: BookingFrame, *, owner: str | None = None,
    ) -> BookingResult | None:
        """Return the reason a valid draft cannot be booked, or None.

        This only reads bookings. It is used before asking for confirmation
        and again by create_booking.
        """
        slots = frame.slots
        sport = slots["sport"]
        day = slots["date"]
        start = slots["start_time"]
        duration = slots["duration"]

        if owner and self._owner_has_overlap(owner, day, start, duration):
            return BookingResult(
                status="owner_overlap",
                message=(
                    "You already have a booking that overlaps this time. "
                    "Please choose another time."
                ),
            )

        if not self.find_available(sport, day, start, duration):
            return BookingResult(
                status="unavailable",
                message=(
                    "All courts for that sport are booked at that time. "
                    "Please choose another time."
                ),
            )
        return None

    def create_booking(self, owner: str, frame: BookingFrame) -> BookingResult:
        """Check the details again and book one court, or change nothing.

        This prototype does not support simultaneous users.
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

        conflict = self.check_conflict(frame, owner=owner)
        if conflict is not None:
            return conflict

        slots = frame.slots
        sport = slots["sport"]
        day = slots["date"]
        start = slots["start_time"]
        duration = slots["duration"]
        available = self.find_available(sport, day, start, duration)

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
