"""Read-only inventory and current-session history dialogue helpers.

A successful availability check can prepare a draft, but never creates a booking.
"""

# AI-assisted robustness refinements; see README and the report AI statement.

import re

from engine.booking_requests import BOOKING_REQUEST_PATTERN

from engine.booking_dialogue import BookingUpdate
from engine.booking_nlg import booking_summary, readable_date, readable_duration, readable_time
from engine.booking_service import BookingService
from engine.session import DialoguePhase, PendingQuestion, SessionState


def is_availability_request(message: str) -> bool:
    """Identify explicit court availability queries without overriding booking commands."""
    return bool(
        re.search(r"\b(?:available|availability|free|vacant)\b", message, re.I)
        and re.search(r"\b(?:court|courts|tennis|badminton|squash|badmington|tenis)\b", message, re.I)
        and not BOOKING_REQUEST_PATTERN.match(message)
    )


def view_bookings(session: SessionState, service: BookingService) -> str:
    """List only references created by this session, regardless of name changes."""
    records = service.bookings_by_reference(session.confirmed_booking_ids)
    if not records:
        return "You haven't confirmed any bookings in this conversation."
    return "Your bookings in this conversation:\n" + "\n".join(
        f"{r.booking_id}: {r.sport}, {readable_date(r.date)} at "
        f"{readable_time(r.start_time)} for {readable_duration(r.duration)} (court {r.court_id})"
        for r in records
    )


def select_time_option(command: str, count: int = 3) -> int | None:
    """Resolve numbered or ordinal replies to an offered time."""
    number = re.fullmatch(r"(?:option\s+)?([1-9])", command)
    if number:
        return int(number.group(1)) - 1
    ordinal = re.fullmatch(
        r"(?:the\s+)?(first|second|third|last)(?:\s+(?:one|option))?", command
    )
    if ordinal is None:
        return None
    return {"first": 0, "second": 1, "third": 2}.get(ordinal.group(1), count - 1)


def availability_update(session: SessionState, service: BookingService,
                        update: BookingUpdate) -> BookingUpdate:
    """Report available durations or alternatives and leave booking consent pending."""
    frame = session.frame
    if frame is None or frame.task != "AVAILABILITY":
        return update
    slots = frame.slots
    sport, day, start, duration = (slots[key] for key in ("sport", "date", "start_time", "duration"))
    complete = session.phase == DialoguePhase.AWAITING_CONFIRMATION
    checking_duration = (
        session.pending_question and session.pending_question.expected == "duration"
        and sport and day and start and duration is None
    )
    if not complete and not checking_duration:
        return update
    context = f"a {sport} court on {readable_date(day)} at {readable_time(start)}"
    lengths = (duration,) if complete else (60, 120)
    available = [length for length in lengths if service.find_available(
        sport, day, start, length, owner=session.name)]
    if available and not complete:
        if len(available) == 1:
            # A sole option is a proposal, not consent to book it.
            length = available[0]
            session.pending_question.on_resolve = f"accept_duration_{length}"
            return BookingUpdate(
                f"Yes, {context} is available for {readable_duration(length)} only. "
                f"Would you like it for {readable_duration(length)}? Reply yes or no.",
                update.action,
            )
        session.pending_question.on_resolve = "fill_slot"
        return BookingUpdate(
            f"Yes, {context} is available for 1 or 2 hours. "
            "How long would you like it for: 1 or 2 hours?", update.action)
    if available:
        frame.task = "BOOK"
        return BookingUpdate(
            f"Yes, a court is available for {booking_summary(slots)}. "
            "No reservation has been made. Reply 'yes' to book, or 'discard draft' to stop.",
            update.action)
    # Without a specified duration, offer slots that support at least one hour.
    # Check the actual chosen duration again once supplied.
    alternatives = service.suggest_alternative_times(
        sport, day, start, duration if complete else 60, owner=session.name)
    frame.offered_alternatives = alternatives
    frame.slots["start_time"] = None
    session.phase = DialoguePhase.COLLECTING
    session.pending_question = PendingQuestion("slot", "start_time", "fill_slot")
    reply = f"That slot is not available for {context}. "
    if alternatives:
        options = ", ".join(f"{i}. {readable_time(t)}" for i, t in enumerate(alternatives, 1))
        reply += f"Other available times on that date: {options}. Reply 'first', 'second' or 'third', or give another time. "
    else:
        reply += "No other times are available on that date. You can give another date. "
    return BookingUpdate(reply + "No booking has been made.", "booking_unavailable")
