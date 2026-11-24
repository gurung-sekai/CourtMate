"""Realise stored dates, times and durations in readable Lab 3 booking templates."""

from datetime import date


SPORT_PROMPT = "Which sport would you like: badminton or tennis?"


def readable_date(value: str) -> str:
    """Show a stored ISO date as a weekday and calendar date."""
    day = date.fromisoformat(value)
    return f"{day.strftime('%a')} {day.day} {day.strftime('%b %Y')}"


def readable_time(value: str) -> str:
    """Show stored 24-hour time in familiar 12-hour notation."""
    hour, minute = map(int, value.split(":"))
    clock_hour = hour % 12 or 12
    suffix = "am" if hour < 12 else "pm"
    return f"{clock_hour}{':' + f'{minute:02d}' if minute else ''}{suffix}"


def readable_duration(minutes: int) -> str:
    """Choose the singular or plural wording for whole-hour sessions."""
    if minutes % 60 == 0:
        hours = minutes // 60
        return f"{hours} hour" if hours == 1 else f"{hours} hours"
    return f"{minutes} minutes"


def booking_summary(slots: dict[str, str | int | None]) -> str:
    """Put the four known booking facts into one concise sentence."""
    return (
        f"{slots['sport']} on {readable_date(slots['date'])} "
        f"at {readable_time(slots['start_time'])} "
        f"for {readable_duration(slots['duration'])}"
    )


def understood_details(slots: dict[str, str | int | None]) -> str:
    """Echo only valid details already collected, without guessing."""
    facts = []
    if isinstance(slots["sport"], str):
        facts.append(slots["sport"])
    if isinstance(slots["date"], str):
        facts.append(readable_date(slots["date"]))
    if isinstance(slots["start_time"], str):
        facts.append(readable_time(slots["start_time"]))
    if isinstance(slots["duration"], int):
        facts.append(readable_duration(slots["duration"]))
    return ", ".join(facts)
