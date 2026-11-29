"""Extract booking details while preserving the original text spans."""

import re
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Literal

from engine.uk_clock import to_uk_time


SlotName = Literal["sport", "date", "start_time", "duration"]
EntityStatus = Literal["resolved", "ambiguous", "unsupported", "invalid"]
SlotValue = str | int


@dataclass(frozen=True)
class EntityMatch:
    """One recognised piece of information and its location in the message."""

    slot: SlotName
    text: str
    span: tuple[int, int]  # Half-open: message[start:end]
    value: SlotValue | None
    status: EntityStatus
    candidates: tuple[SlotValue, ...] = ()
    reason: str | None = None


@dataclass(frozen=True)
class ExtractionResult:
    """Entities recognised in one user message."""

    entities: tuple[EntityMatch, ...] = ()
    unparsed: tuple[str, ...] = ()

    @property
    def values(self) -> dict[str, SlotValue]:
        """Return only unambiguous values, not unsupported or invalid ones."""
        return {
            entity.slot: entity.value
            for entity in self.entities
            if entity.status == "resolved" and entity.value is not None
        }


# COMP3074 Lecture 3: rule-based NLP using regular expressions.
# Python re reference: https://docs.python.org/3.13/library/re.html
# The longer sport name must be matched before the shorter word "tennis".
SPORT_PATTERN = re.compile(
    r"\b(?:table[\s-]+tennis|badminton|badmington|tennis|tenis|squash)\b",
    re.IGNORECASE,
)
SUPPORTED_SPORTS = {"badminton", "tennis"}


def extract_sports(text: str) -> tuple[EntityMatch, ...]:
    """Recognise supported and unsupported sports without substring matches."""
    matches = list(SPORT_PATTERN.finditer(text))
    # Negated alternatives and repeated mentions are not conflicting sports.
    positive = [
        match for match in matches
        if not re.search(r"\b(?:not|no|instead of)\s*$",
                         text[max(0, match.start() - 18):match.start()], re.I)
    ]
    multiple = len({match.group().casefold() for match in positive}) > 1
    entities = []
    seen = set()

    for match in positive:
        sport = match.group().casefold()
        if sport in seen:
            continue
        seen.add(sport)
        if multiple:
            status: EntityStatus = "ambiguous"
            value = None
        elif sport in {"badmington", "tenis"}:
            status = "ambiguous"
            value = None
        elif sport in SUPPORTED_SPORTS:
            status = "resolved"
            value = sport
        else:
            status = "unsupported"
            value = None

        entities.append(
            EntityMatch(
                slot="sport",
                text=match.group(),
                span=match.span(),
                value=value,
                status=status,
                candidates=tuple(sorted(SUPPORTED_SPORTS)) if multiple else (),
                reason=({"badmington": "Did you mean badminton?", "tenis": "Did you mean tennis?"}.get(sport) if not multiple else None),
            )
        )

    return tuple(entities)


# UK dates: "21/11", "21 November", "November 21", "the 21st",
# relative dates ("next Friday", "last week", "3 days ago") and complete idioms.
DATE_PATTERN = re.compile(
    # Longest idioms first: otherwise "day after tomorrow" becomes tomorrow.
    r"\b(?P<after_tomorrow>(?:the\s+)?day\s+after\s+tomorrow)\b"
    r"|\b(?P<week_relative>(?:(?:a|one)\s+week\s+(?:today|tomorrow)|(?:today|tomorrow)\s+week))\b"
    r"|\b(?P<week_on_weekday>(?:a|one)\s+week\s+on\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b"
    r"|\b(?P<weekday_week>(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\s+week)\b"
    r"|\b(?:today|tomorrow|tonight)\b"
    r"|\b(?P<last_week>last\s+week)\b"
    r"|\b(?P<past_relative>yesterday)\b"
    r"|\b(?P<last_weekday>last\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b"
    r"|\b(?P<ago_count>\d+)\s+(?P<ago_unit>days?|weeks?)\s+ago\b"
    r"|\b(?P<weekday>(?:next\s+)?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b"
    r"|\b(?:the\s+)?(?P<named_day>\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?"
    r"(?P<named_month>jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b"
    r"|\b(?P<month_first>jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"\s+(?P<month_first_day>\d{1,2})(?:st|nd|rd|th)?\b"
    r"|\b(?:the\s+)?(?P<ordinal_day>\d{1,2})(?:st|nd|rd|th)\b"
    r"|(?<!\d)(?P<day>\d{1,2})/(?P<month>\d{1,2})"
    r"(?:/(?P<year>\d{4}))?(?![\d/])",
    re.IGNORECASE,
)

WEEKDAYS = {
    name: index for index, name in enumerate(
        ("monday", "tuesday", "wednesday", "thursday",
         "friday", "saturday", "sunday")
    )
}
MONTHS = {
    name[:3]: index for index, name in enumerate(
        ("january", "february", "march", "april", "may", "june",
         "july", "august", "september", "october", "november", "december"), 1
    )
}


def extract_dates(text: str, now: datetime) -> tuple[EntityMatch, ...]:
    """Normalise dates to ISO strings using the provided local clock."""
    entities = []
    now = to_uk_time(now)

    for match in DATE_PATTERN.finditer(text):
        original = match.group()
        relative = original.casefold()
        resolved_date: date | None = None
        past_reference = False

        if match.group("after_tomorrow"):
            resolved_date = now.date() + timedelta(days=2)
        elif match.group("week_relative"):
            offset = 8 if "tomorrow" in relative.split() else 7
            resolved_date = now.date() + timedelta(days=offset)
        elif match.group("weekday_week") or match.group("week_on_weekday"):
            weekday = WEEKDAYS[relative.split()[-1] if match.group("week_on_weekday") else relative.split()[0]]
            resolved_date = now.date() + timedelta(days=(weekday - now.weekday()) % 7 + 7)
        elif match.group("last_week") is not None:
            # A past week is not one particular date.
            past_reference = True
        elif match.group("past_relative") is not None:
            resolved_date = now.date() - timedelta(days=1)
            past_reference = True
        elif match.group("last_weekday") is not None:
            weekday = match.group("last_weekday").casefold().split()[-1]
            days_back = (now.weekday() - WEEKDAYS[weekday]) % 7 or 7
            resolved_date = now.date() - timedelta(days=days_back)
            past_reference = True
        elif match.group("ago_count") is not None:
            # Very large numeric references still denote the past; avoid integer
            # conversion and date underflow on deliberately malformed inputs.
            raw = match.group("ago_count").lstrip("0") or "0"
            multiplier = 7 if match.group("ago_unit").casefold().startswith("week") else 1
            if len(raw) <= 7:
                days = int(raw) * multiplier
                if days < now.date().toordinal():
                    resolved_date = now.date() - timedelta(days=days)
            past_reference = True
        elif relative in {"today", "tonight"}:
            resolved_date = now.date()
        elif relative == "tomorrow":
            resolved_date = now.date() + timedelta(days=1)
        elif match.group("weekday") is not None:
            spoken = match.group("weekday").casefold().split()
            desired = WEEKDAYS[spoken[-1]]
            # "Next Monday" refers to the following Monday–Sunday calendar week.
            # Adding seven to the modulo result incorrectly skips a week when
            # the requested weekday precedes the reference weekday.
            if len(spoken) == 2:
                days_ahead = 7 - now.weekday() + desired
            else:
                days_ahead = (desired - now.weekday()) % 7
            resolved_date = now.date() + timedelta(days=days_ahead)
        else:
            day = int(match.group("named_day") or match.group("month_first_day")
                      or match.group("ordinal_day") or match.group("day"))
            named_month = match.group("named_month") or match.group("month_first")
            explicit_year = match.group("year")

            if match.group("ordinal_day") is not None:
                # Bare ordinals mean the next occurrence of that day number,
                # not the same month next year (e.g. 5th Nov -> 5th Dec).
                month_index = now.year * 12 + now.month - 1
                for offset in range(12):
                    index = month_index + offset
                    year, month = divmod(index, 12)
                    month += 1
                    try:
                        candidate = date(year, month, day)
                    except ValueError:
                        continue
                    if candidate >= now.date():
                        resolved_date = candidate
                        break
            else:
                month = (MONTHS[named_month.casefold()[:3]] if named_month
                         else int(match.group("month")))
                years = (
                    (int(explicit_year),)
                    if explicit_year is not None
                    else range(now.year, now.year + 9)
                )
                for year in years:
                    try:
                        candidate = date(year, month, day)
                    except ValueError:
                        continue
                    if candidate >= now.date():
                        resolved_date = candidate
                        break
                    if explicit_year is not None:
                        resolved_date = candidate
                        past_reference = True
                        break

        entities.append(
            EntityMatch(
                slot="date",
                text=original,
                span=match.span(),
                value=resolved_date.isoformat() if resolved_date else None,
                status="invalid" if past_reference or resolved_date is None else "resolved",
                reason="That date is in the past." if past_reference else None,
            )
        )

    options = tuple(dict.fromkeys(
        entity.value for entity in entities
        if entity.status == "resolved" and entity.value is not None
    ))
    if len(options) > 1:
        entities = [
            replace(entity, value=None, status="ambiguous", candidates=options)
            if entity.status == "resolved" else entity
            for entity in entities
        ]

    return tuple(entities)


# Example: 'tomorrow evening' supplies a period, not a clock time.
VAGUE_TIME_PATTERN = re.compile(r"\b(?:morning|afternoon|evening|tonight)\b", re.IGNORECASE)

# Periods constrain a supplied clock hour; they never supply one themselves.
PERIOD_HOURS = {
    "morning": range(0, 12),
    "afternoon": range(12, 18),
    "evening": range(17, 24),
    "tonight": range(17, 24),
}


def time_period(text: str) -> str | None:
    """Return a single non-negated period, or None for competing periods."""
    periods = {
        match.group().casefold()
        for match in VAGUE_TIME_PATTERN.finditer(text)
        if not re.search(r"\b(?:not|no|instead of)\s*$", text[:match.start()], re.I)
    }
    return next(iter(periods)) if len(periods) == 1 else None


HOUR_WORDS = {
    word: hour
    for hour, word in enumerate(
        ("one", "two", "three", "four", "five", "six",
         "seven", "eight", "nine", "ten", "eleven", "twelve"),
        start=1,
    )
}

# Examples: 'half six', 'noon', '18:00', '6.30pm', 'at 7'.
# Named groups preserve which format supplied the hour and minute.
TIME_PATTERN = re.compile(
    r"\b(?P<half>half\s+(?:past\s+)?"
    r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\d{1,2}))\b"
    r"|\b(?P<special>noon|midday|midnight)\b"
    r"|(?<![\w/])(?P<colon_hour>\d{1,2}):(?P<minute>\d{2})"
    r"\s*(?P<colon_suffix>am|pm)?\b"
    r"|(?<![\w/])(?P<dot_hour>\d{1,2})\.(?P<dot_minute>\d{2})\s*(?P<dot_suffix>am|pm)\b"
    # Bare dotted 24-hour notation only when the hour has two digits and
    # the token is not part of a duration (e.g. 18.00, not 1.50 hours).
    r"|(?<![\w/.])(?P<dot24_hour>\d{2})\.(?P<dot24_minute>\d{2})\b(?!\s*(?:hours?|hrs?|minutes?|mins?|h)\b)"
    # Compact 24-hour time is restricted to an explicit time cue or reply.
    r"|\bat\s+(?P<compact_hour>\d{2})(?P<compact_minute>\d{2})\b"
    r"|(?<![\w/])(?P<ampm_hour>\d{1,2})\s*(?P<ampm_suffix>am|pm)\b"
    r"|\b(?:make\s+it|change\s+to|move\s+to)\s+(?P<change_hour>\d{1,2})\b(?!\s*(?:am|pm|:|\.\d|h\b|hrs?\b|hours?\b|mins?\b|minutes?\b))"
    r"|\bat\s+(?P<at_hour>\d{1,2})\b(?![:.])"
    r"(?!\s*(?:hours?|hrs?|minutes?|mins?)\b)",
    re.IGNORECASE,
)


def format_time(hour: int, minute: int) -> str:
    """Return canonical 24-hour HH:MM time."""
    return f"{hour:02d}:{minute:02d}"


def extract_times(
    text: str, *, expected_time: bool = False, period_hint: str | None = None,
) -> tuple[EntityMatch, ...]:
    """Extract times, using a known period only to constrain ambiguous hours."""
    entities = []
    # 1. Derive a period constraint without inventing an exact time.
    explicit_period = time_period(text)
    competing_periods = bool(VAGUE_TIME_PATTERN.search(text)) and explicit_period is None
    period = explicit_period or (None if competing_periods else period_hint)
    # Bare four-digit clock replies are only meaningful in the time slot.
    if expected_time and re.fullmatch(r"\s*\d{4}\s*[.!]?\s*", text):
        match = re.search(r"\d{4}", text)
        hour, minute = int(match.group()[:2]), int(match.group()[2:])
        valid = hour < 24 and minute < 60
        return (EntityMatch("start_time", match.group(), match.span(),
                            format_time(hour, minute) if valid else None,
                            "resolved" if valid else "invalid"),)
    # Bare numbers are clock replies only when the dialogue asks for a time.
    if expected_time and re.fullmatch(r"\s*\d{1,2}\s*[.!]?\s*", text):
        bare = re.search(r"\d{1,2}", text)
        hour = int(bare.group())
        if not 1 <= hour <= 23:
            return (EntityMatch("start_time", bare.group(), bare.span(),
                                None, "invalid"),)
        candidates = (
            (format_time(hour % 12, 0), format_time(hour % 12 + 12, 0))
            if hour <= 12 else (format_time(hour, 0),)
        )
        if period:
            candidates = tuple(c for c in candidates
                               if int(c[:2]) in PERIOD_HOURS[period])
        return (EntityMatch(
            "start_time", bare.group(), bare.span(),
            candidates[0] if len(candidates) == 1 else None,
            "resolved" if len(candidates) == 1 else "ambiguous",
            candidates if len(candidates) != 1 else (),
            "That hour does not match the requested period." if not candidates else None,
        ),)

    # 2. Detect ranges and alternatives before individual times.
    # Time ranges and bounds are not exact start times; ask for clarification.
    # A clock marker distinguishes these from ranges of durations or dates.
    range_pattern = re.compile(
        r"\bfrom\s+\d{1,2}(?::\d{2})?\s+(?:to|until|-)\s+"
        r"\d{1,2}(?::\d{2})?\s*(?:am|pm)?\b"
        r"|(?<![\w/])\d{1,2}(?::\d{2})?\s*(?:am|pm)?\s*"
        r"(?:\bto\b|\buntil\b|[-–—])\s*"
        r"(?:\d{1,2}:\d{2}\s*(?:am|pm)?|\d{1,2}\s*(?:am|pm))\b"
        r"|\bbetween\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?\s+and\s+"
        r"(?:\d{1,2}:\d{2}\s*(?:am|pm)?|\d{1,2}\s*(?:am|pm))\b"
        r"|\b(?:before|after)\s+"
        r"(?:\d{1,2}:\d{2}\s*(?:am|pm)?|\d{1,2}\s*(?:am|pm))\b",
        re.I,
    )
    ranges = list(range_pattern.finditer(text))
    for match in ranges:
        entities.append(EntityMatch(
            slot="start_time", text=match.group(), span=match.span(),
            value=None, status="ambiguous",
        ))

    # A shared suffix in "6 or 7pm" applies to both hours. Keep the
    # alternatives explicit rather than silently selecting the last clock.
    shared_suffix = re.compile(
        r"(?<![\w/])(?:at\s+)?(\d{1,2})\s+or\s+(\d{1,2})\s*(am|pm)\b", re.I
    )
    alternatives = list(shared_suffix.finditer(text))
    for match in alternatives:
        first, second = int(match.group(1)), int(match.group(2))
        suffix = match.group(3).casefold()
        valid = all(1 <= hour <= 12 for hour in (first, second))
        options = tuple(dict.fromkeys(
            format_time(hour % 12 + (12 if suffix == "pm" else 0), 0)
            for hour in (first, second)
        )) if valid else ()
        if period and not competing_periods:
            options = tuple(c for c in options if int(c[:2]) in PERIOD_HOURS[period])
        if competing_periods:
            options = ()
        entities.append(EntityMatch(
            "start_time", match.group(), match.span(), None,
            "ambiguous" if options or competing_periods else "invalid", options,
            "Please choose one period and start time." if competing_periods else None,
        ))

    # 3. Interpret individual clock expressions outside those spans.
    for match in TIME_PATTERN.finditer(text):
        if any(rng.start() <= match.start() < rng.end() for rng in (*ranges, *alternatives)):
            continue
        original = match.group()
        end_time_context = re.search(
            r"\b(?:until|till|ends? at)\s*$", text[:match.start()], re.I
        ) is not None
        value: str | None = None
        candidates: tuple[str, ...] = ()
        status: EntityStatus = "resolved"
        suffix = (match.group("colon_suffix") or match.group("ampm_suffix")
                  or match.group("dot_suffix"))
        suffix = suffix.casefold() if suffix else None

        if match.group("special"):
            value = "12:00" if original.casefold() in {"noon", "midday"} else "00:00"
        else:
            if match.group("half"):
                spoken_hour = original.casefold().split()[-1]
                hour = int(spoken_hour) if spoken_hour.isdecimal() else HOUR_WORDS[spoken_hour]
                minute = 30
                source = "half"
            elif match.group("colon_hour") is not None:
                hour = int(match.group("colon_hour"))
                minute = int(match.group("minute"))
                source = "colon"
            elif match.group("dot_hour") is not None:
                hour = int(match.group("dot_hour"))
                minute = int(match.group("dot_minute"))
                source = "dot"
            elif match.group("dot24_hour") is not None:
                hour = int(match.group("dot24_hour"))
                minute = int(match.group("dot24_minute"))
                source = "24hour"
            elif match.group("compact_hour") is not None:
                hour = int(match.group("compact_hour"))
                minute = int(match.group("compact_minute"))
                source = "24hour"
            elif match.group("ampm_hour") is not None:
                hour = int(match.group("ampm_hour"))
                minute = 0
                source = "ampm"
            else:
                hour = int(match.group("change_hour") or match.group("at_hour"))
                minute = 0
                source = "at"

            if minute > 59 or hour > 23 or (source == "at" and hour == 0):
                status = "invalid"
            elif suffix:
                if not 1 <= hour <= 12:
                    status = "invalid"
                else:
                    hour24 = hour % 12 + (12 if suffix == "pm" else 0)
                    value = format_time(hour24, minute)
            elif (
                source == "colon"
                and (hour == 0 or hour >= 12 or match.group("colon_hour").startswith("0"))
            ) or source == "24hour" or (source == "at" and hour > 12):
                value = format_time(hour, minute)
            else:
                status = "ambiguous"
                candidates = (
                    format_time(hour % 12, minute),
                    format_time(hour % 12 + 12, minute),
                )

        reason = None
        if competing_periods:
            value, status, candidates = None, "ambiguous", ()
            reason = "Please choose one period and start time."
        elif status == "ambiguous" and candidates and period:
            candidates = tuple(c for c in candidates
                               if int(c[:2]) in PERIOD_HOURS[period])
            if len(candidates) == 1:
                value, status, candidates = candidates[0], "resolved", ()
            elif not candidates:
                status = "invalid"
                reason = "That hour does not match the requested period."
        elif value is not None and explicit_period and int(value[:2]) not in PERIOD_HOURS[explicit_period]:
            value, status = None, "invalid"
            reason = "That time does not match the requested period."
        if end_time_context:
            value, status, candidates = None, "invalid", ()

        entities.append(
            EntityMatch(
                slot="start_time",
                text=original,
                span=match.span(),
                value=value,
                status=status,
                candidates=candidates,
                reason=reason,
            )
        )

    # 4. Preserve unresolved periods and conflicting clock candidates.
    # A period of the day is contextual information, not a bookable clock time.
    # Keep its source span and ambiguity so the dialogue can ask a useful question.
    if not entities:
        for match in VAGUE_TIME_PATTERN.finditer(text):
            entities.append(EntityMatch(
                slot="start_time", text=match.group(), span=match.span(),
                value=None, status="ambiguous",
            ))

    options = tuple(sorted({
        option
        for entity in entities
        if entity.status in ("resolved", "ambiguous")
        for option in ((entity.value,) if entity.value is not None else entity.candidates)
    }))
    if len(entities) > 1 and len(options) > 1:
        entities = [
            replace(entity, value=None, status="ambiguous", candidates=options)
            if entity.status in ("resolved", "ambiguous") else entity
            for entity in entities
        ]

    return tuple(entities)


AMOUNT_WORDS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3,
    "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10,
}

# Reuse the same alternatives without broadening the existing regex vocabulary.
NUMBER_WORD = r"\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten"
MINUTE_NUMBER_WORD = r"\d+|one|two|three|four|five|six|seven|eight|nine|ten"
RANGE_NUMBER_WORD = r"\d+|one|two|three|four|five"

# Examples: 'an hour', '90 minutes', 'half an hour'.
DURATION_PATTERN = re.compile(
    r"(?<!\w)(?:"
    r"(?P<half>half\s+an?\s+hour)"
    rf"|(?P<amount>{NUMBER_WORD})"
    r"\s*(?P<unit>hours?|hrs?|h|minutes?|mins?)"
    r")(?!\w)",
    re.IGNORECASE,
)

# Match compound durations first, so their two quantities cannot overlap
# with separate duration matches.
DURATION_RANGE_PATTERN = re.compile(
    rf"(?<!\w)(?:{RANGE_NUMBER_WORD})\s*(?:-|–|—|to)\s*"
    rf"(?:{RANGE_NUMBER_WORD})\s*(?:hours?|hrs?|minutes?|mins?)\b",
    re.IGNORECASE,
)

# Shared-unit alternatives ("1 or 2 hours") must never become a firm duration.
DURATION_SHARED_UNIT_ALTERNATIVE_PATTERN = re.compile(
    rf"(?<!\w)(?:{NUMBER_WORD})"
    r"\s+or\s+"
    rf"(?:{NUMBER_WORD})"
    r"\s*(?:hours?|hrs?|h)\b",
    re.IGNORECASE,
)

# Example: 'an hour or two' requires clarification.
DURATION_ALTERNATIVE_PATTERN = re.compile(
    rf"(?<!\w)(?:{NUMBER_WORD})"
    r"\s*(?:hours?|hrs?)\s+or\s+"
    rf"(?:{NUMBER_WORD})"
    r"\b(?!\s*(?:hours?|hrs?)\b)",
    re.IGNORECASE,
)
# Example: '1 hour 30' is incomplete without a minute unit.
INCOMPLETE_DURATION_PATTERN = re.compile(
    rf"(?<!\w)(?:{NUMBER_WORD})"
    r"\s*(?:hours?|hrs?)\s+\d{1,2}\b"
    r"(?!\s*(?:minutes?|mins?)\b)",
    re.IGNORECASE,
)
# Example: '2.5 hours' has an exact duration of 150 minutes, not an ambiguity.
DECIMAL_DURATION_PATTERN = re.compile(
    r"(?<![\w.])(?P<whole>\d+)\.(?P<fraction>\d+)\s*(?P<unit>hours?|hrs?|minutes?|mins?)\b",
    re.IGNORECASE,
)
# Example: 'one and a half hours' yields 90 minutes before validation.
SPOKEN_HALF_DURATION_PATTERN = re.compile(
    rf"(?<!\w)(?P<hours>{NUMBER_WORD})"
    r"\s+and\s+a\s+half\s*(?:hours?|hrs?)\b",
    re.IGNORECASE,
)

# Example: 'one hour and a half' also yields 90 minutes.
HALF_ADDED_DURATION_PATTERN = re.compile(
    rf"(?<!\w)(?P<hours>{NUMBER_WORD})"
    r"\s*(?:hours?|hrs?)\s+and\s+a\s+half\b", re.IGNORECASE,
)

# Example: '2 hours and 30 minutes' yields 150 minutes as one span.
COMPOUND_DURATION_PATTERN = re.compile(
    r"(?<!\w)"
    rf"(?P<hours>{NUMBER_WORD})"
    r"\s*(?:hours?|hrs?)"
    r"\s*,?\s*(?:and\s+)?"
    rf"(?P<minutes>{MINUTE_NUMBER_WORD})"
    r"\s*(?:minutes?|mins?)"
    r"(?!\w)",
    re.IGNORECASE,
)


def parse_duration_amount(text: str) -> int:
    """Convert a number or a supported number word to an integer."""
    text = text.casefold()
    # Cap huge input before converting; any such duration fails policy validation.
    if text.isdecimal():
        significant = text.lstrip("0") or "0"
        return int(significant) if len(significant) <= 9 else 10**9
    return AMOUNT_WORDS[text]


def _overlaps(match: re.Match[str], entities: list[EntityMatch]) -> bool:
    """Check whether a match intersects an already recognised entity span."""
    return any(match.start() < entity.span[1] and entity.span[0] < match.end()
               for entity in entities)


def extract_durations(text: str) -> tuple[EntityMatch, ...]:
    """Extract durations in minutes without double-counting text spans."""
    entities = []

    # 1. Preserve ambiguous ranges and incomplete expressions first.
    for pattern in (
        DURATION_RANGE_PATTERN, DURATION_SHARED_UNIT_ALTERNATIVE_PATTERN,
        DURATION_ALTERNATIVE_PATTERN, INCOMPLETE_DURATION_PATTERN,
    ):
        for match in pattern.finditer(text):
            if _overlaps(match, entities):
                continue
            entities.append(EntityMatch(
                slot="duration", text=match.group(), span=match.span(),
                value=None, status="ambiguous",
            ))

    # 2. Parse decimal durations exactly, before overlapping simple patterns.
    # Parse exact minute values without rounding or converting enormous integers.
    # Policy validation, not ambiguity handling, rejects unsupported durations.
    for match in DECIMAL_DURATION_PATTERN.finditer(text):
        if _overlaps(match, entities):
            continue
        whole = parse_duration_amount(match.group("whole"))
        fraction = match.group("fraction").rstrip("0")
        multiplier = 60 if match.group("unit").casefold().startswith("h") else 1
        total = whole * multiplier
        valid = len(fraction) <= 9
        if valid and fraction:
            extra, remainder = divmod(int(fraction) * multiplier, 10 ** len(fraction))
            total += extra
            valid = remainder == 0
        valid = valid and total > 0
        entities.append(EntityMatch(
            "duration", match.group(), match.span(), total if valid else None,
            "resolved" if valid else "invalid",
            reason=None if valid else "Bookings are 1 or 2 hours.",
        ))

    # 3. Interpret half-hour and compound expressions as a single span.
    for pattern in (SPOKEN_HALF_DURATION_PATTERN, HALF_ADDED_DURATION_PATTERN):
        for match in pattern.finditer(text):
            if _overlaps(match, entities):
                continue
            hours = parse_duration_amount(match.group("hours"))
            entities.append(EntityMatch(
                slot="duration", text=match.group(), span=match.span(),
                value=hours * 60 + 30, status="resolved",
            ))

    for match in COMPOUND_DURATION_PATTERN.finditer(text):
        if _overlaps(match, entities):
            continue
        hours = parse_duration_amount(match.group("hours"))
        minutes = parse_duration_amount(match.group("minutes"))
        total = 60 * hours + minutes
        valid = total > 0
        entities.append(
            EntityMatch(
                slot="duration", text=match.group(), span=match.span(),
                value=total if valid else None,
                status="resolved" if valid else "invalid",
            )
        )

    # 4. Extract simple durations only from previously unused spans.
    occupied_entities = entities.copy()
    for match in DURATION_PATTERN.finditer(text):
        if _overlaps(match, occupied_entities):
            continue

        if match.group("half"):
            total = 30
        else:
            amount = parse_duration_amount(match.group("amount"))
            unit = match.group("unit").casefold()
            total = amount * 60 if unit.startswith("h") else amount

        valid = total > 0
        entities.append(
            EntityMatch(
                slot="duration", text=match.group(), span=match.span(),
                value=total if valid else None,
                status="resolved" if valid else "invalid",
            )
        )

    # 5. Distinct resolved values represent ambiguity, not a choice to guess.
    options = tuple(sorted({
        entity.value for entity in entities if entity.value is not None
    }))
    if len(options) > 1:
        entities = [
            replace(entity, value=None, status="ambiguous", candidates=options)
            if entity.status == "resolved" else entity
            for entity in entities
        ]

    return tuple(sorted(entities, key=lambda entity: entity.span[0]))


def extract_entities(
    text: str, *, now: datetime, expected_time: bool = False,
    period_hint: str | None = None,
) -> ExtractionResult:
    """Combine independent entity extractors, retaining source positions."""
    if not isinstance(text, str):
        raise TypeError("Input must be a string.")
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("The reference time must be timezone-aware.")

    entities = (
        *extract_sports(text),
        *extract_dates(text, now),
        *extract_times(text, expected_time=expected_time, period_hint=period_hint),
        *extract_durations(text),
    )

    return ExtractionResult(
        entities=tuple(sorted(entities, key=lambda entity: entity.span[0]))
    )
