"""Extract booking details while preserving the original text spans."""

import re
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Literal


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


# The longer sport name must be matched before the shorter word "tennis".
SPORT_PATTERN = re.compile(
    r"\b(?:table[\s-]+tennis|badminton|tennis|squash)\b",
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
            )
        )

    return tuple(entities)


# UK day/month[/year], and the simple relative dates used in this stage.
DATE_PATTERN = re.compile(
    r"\b(?:today|tomorrow)\b"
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

    for match in DATE_PATTERN.finditer(text):
        original = match.group()
        relative = original.casefold()
        resolved_date: date | None = None
        past_reference = False

        if match.group("past_relative") is not None:
            resolved_date = now.date() - timedelta(days=1)
            past_reference = True
        elif match.group("last_weekday") is not None:
            weekday = match.group("last_weekday").casefold().split()[-1]
            days_back = (now.weekday() - WEEKDAYS[weekday]) % 7 or 7
            resolved_date = now.date() - timedelta(days=days_back)
            past_reference = True
        elif match.group("ago_count") is not None:
            amount = int(match.group("ago_count"))
            multiplier = 7 if match.group("ago_unit").casefold().startswith("week") else 1
            resolved_date = now.date() - timedelta(days=amount * multiplier)
            past_reference = True
        elif relative == "today":
            resolved_date = now.date()
        elif relative == "tomorrow":
            resolved_date = now.date() + timedelta(days=1)
        elif match.group("weekday") is not None:
            spoken = match.group("weekday").casefold().split()
            desired = WEEKDAYS[spoken[-1]]
            days_ahead = (desired - now.weekday()) % 7
            if len(spoken) == 2:
                days_ahead += 7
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

        entities.append(
            EntityMatch(
                slot="date",
                text=original,
                span=match.span(),
                value=resolved_date.isoformat() if resolved_date else None,
                status="invalid" if past_reference or resolved_date is None else "resolved",
                reason="That date is in the past. Which date would you like?" if past_reference else None,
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


VAGUE_TIME_PATTERN = re.compile(r"\b(?:morning|afternoon|evening|tonight)\b", re.IGNORECASE)


HOUR_WORDS = {
    word: hour
    for hour, word in enumerate(
        ("one", "two", "three", "four", "five", "six",
         "seven", "eight", "nine", "ten", "eleven", "twelve"),
        start=1,
    )
}

TIME_PATTERN = re.compile(
    r"\b(?P<half>half\s+(?:past\s+)?"
    r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve))\b"
    r"|\b(?P<special>noon|midnight)\b"
    r"|(?<![\w/])(?P<colon_hour>\d{1,2}):(?P<minute>\d{2})"
    r"\s*(?P<colon_suffix>am|pm)?\b"
    r"|(?<![\w/])(?P<dot_hour>\d{1,2})\.(?P<dot_minute>\d{2})\s*(?P<dot_suffix>am|pm)\b"
    r"|(?<![\w/])(?P<ampm_hour>\d{1,2})\s*(?P<ampm_suffix>am|pm)\b"
    r"|\b(?:make\s+it|change\s+to|move\s+to)\s+(?P<change_hour>\d{1,2})\b(?!\s*(?:am|pm|:|\.\d))"
    r"|\bat\s+(?P<at_hour>\d{1,2})\b(?![:.])"
    r"(?!\s*(?:hours?|hrs?|minutes?|mins?)\b)",
    re.IGNORECASE,
)


def format_time(hour: int, minute: int) -> str:
    """Return canonical 24-hour HH:MM time."""
    return f"{hour:02d}:{minute:02d}"


def extract_times(text: str) -> tuple[EntityMatch, ...]:
    """Extract clock times; preserve AM/PM ambiguities instead of guessing."""
    entities = []

    # Avoid treating the end of "from 6 to 8pm" as its start time.
    range_pattern = re.compile(
        r"\bfrom\s+\d{1,2}(?::\d{2})?\s+(?:to|until|-)\s+"
        r"\d{1,2}(?::\d{2})?\s*(?:am|pm)?\b"
        r"|(?<![\w/])\d{1,2}(?::\d{2})?\s*[-–—]\s*"
        r"\d{1,2}(?::\d{2})?\s*(?:am|pm)\b", re.I
    )
    ranges = list(range_pattern.finditer(text))
    for match in ranges:
        entities.append(EntityMatch(
            slot="start_time", text=match.group(), span=match.span(),
            value=None, status="ambiguous",
        ))

    for match in TIME_PATTERN.finditer(text):
        if any(rng.start() <= match.start() < rng.end() for rng in ranges):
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
            value = "12:00" if original.casefold() == "noon" else "00:00"
        else:
            if match.group("half"):
                hour = HOUR_WORDS[original.casefold().split()[-1]]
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
            ) or (source == "at" and hour > 12):
                value = format_time(hour, minute)
            else:
                status = "ambiguous"
                candidates = (
                    format_time(hour % 12, minute),
                    format_time(hour % 12 + 12, minute),
                )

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
            )
        )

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

DURATION_PATTERN = re.compile(
    r"(?<!\w)(?:"
    r"(?P<half>half\s+an?\s+hour)"
    r"|(?P<amount>\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten)"
    r"\s*(?P<unit>hours?|hrs?|h|minutes?|mins?)"
    r")(?!\w)",
    re.IGNORECASE,
)

# Match compound durations first, so their two quantities cannot overlap
# with separate duration matches.
DURATION_RANGE_PATTERN = re.compile(
    r"(?<!\w)(?:\d+|one|two|three|four|five)\s*(?:-|–|—|to)\s*"
    r"(?:\d+|one|two|three|four|five)\s*(?:hours?|hrs?|minutes?|mins?)\b",
    re.IGNORECASE,
)

# Shared-unit alternatives ("1 or 2 hours") must never become a firm duration.
DURATION_SHARED_UNIT_ALTERNATIVE_PATTERN = re.compile(
    r"(?<!\w)(?:\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten)"
    r"\s+or\s+"
    r"(?:\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten)"
    r"\s*(?:hours?|hrs?|h)\b",
    re.IGNORECASE,
)

DURATION_ALTERNATIVE_PATTERN = re.compile(
    r"(?<!\w)(?:\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten)"
    r"\s*(?:hours?|hrs?)\s+or\s+"
    r"(?:\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten)"
    r"\b(?!\s*(?:hours?|hrs?)\b)",
    re.IGNORECASE,
)
INCOMPLETE_DURATION_PATTERN = re.compile(
    r"(?<!\w)(?:\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten)"
    r"\s*(?:hours?|hrs?)\s+\d{1,2}\b"
    r"(?!\s*(?:minutes?|mins?)\b)",
    re.IGNORECASE,
)
DECIMAL_DURATION_PATTERN = re.compile(
    r"(?<![\w.])\d+\.\d+\s*(?:hours?|hrs?|minutes?|mins?)\b",
    re.IGNORECASE,
)
SPOKEN_HALF_DURATION_PATTERN = re.compile(
    r"(?<!\w)(?P<hours>\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten)"
    r"\s+and\s+a\s+half\s*(?:hours?|hrs?)\b",
    re.IGNORECASE,
)

HALF_ADDED_DURATION_PATTERN = re.compile(
    r"(?<!\w)(?P<hours>\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten)"
    r"\s*(?:hours?|hrs?)\s+and\s+a\s+half\b", re.IGNORECASE,
)

COMPOUND_DURATION_PATTERN = re.compile(
    r"(?<!\w)"
    r"(?P<hours>\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten)"
    r"\s*(?:hours?|hrs?)"
    r"\s*,?\s*(?:and\s+)?"
    r"(?P<minutes>\d+|one|two|three|four|five|six|seven|eight|nine|ten)"
    r"\s*(?:minutes?|mins?)"
    r"(?!\w)",
    re.IGNORECASE,
)


def parse_duration_amount(text: str) -> int:
    """Convert a number or a supported number word to an integer."""
    text = text.casefold()
    return int(text) if text.isdecimal() else AMOUNT_WORDS[text]


def extract_durations(text: str) -> tuple[EntityMatch, ...]:
    """Extract durations in minutes without double-counting text spans."""
    entities = []

    for pattern in (
        DURATION_RANGE_PATTERN, DURATION_SHARED_UNIT_ALTERNATIVE_PATTERN,
        DURATION_ALTERNATIVE_PATTERN, INCOMPLETE_DURATION_PATTERN,
        DECIMAL_DURATION_PATTERN,
    ):
        for match in pattern.finditer(text):
            if any(match.start() < e.span[1] and e.span[0] < match.end()
                   for e in entities):
                continue
            entities.append(EntityMatch(
                slot="duration", text=match.group(), span=match.span(),
                value=None, status="ambiguous",
            ))

    for match in SPOKEN_HALF_DURATION_PATTERN.finditer(text):
        if any(match.start() < e.span[1] and e.span[0] < match.end()
               for e in entities):
            continue
        hours = parse_duration_amount(match.group("hours"))
        entities.append(EntityMatch(
            slot="duration", text=match.group(), span=match.span(),
            value=hours * 60 + 30, status="resolved",
        ))

    for match in HALF_ADDED_DURATION_PATTERN.finditer(text):
        if any(match.start() < e.span[1] and e.span[0] < match.end()
               for e in entities):
            continue
        hours = parse_duration_amount(match.group("hours"))
        entities.append(EntityMatch(
            slot="duration", text=match.group(), span=match.span(),
            value=hours * 60 + 30, status="resolved",
        ))

    for match in COMPOUND_DURATION_PATTERN.finditer(text):
        if any(match.start() < e.span[1] and e.span[0] < match.end()
               for e in entities):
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

    occupied_spans = [entity.span for entity in entities]
    for match in DURATION_PATTERN.finditer(text):
        start, end = match.span()
        if any(start < right and left < end for left, right in occupied_spans):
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


def extract_entities(text: str, *, now: datetime) -> ExtractionResult:
    """Combine independent entity extractors, retaining source positions."""
    if not isinstance(text, str):
        raise TypeError("Input must be a string.")
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("The reference time must be timezone-aware.")

    entities = (
        *extract_sports(text),
        *extract_dates(text, now),
        *extract_times(text),
        *extract_durations(text),
    )

    return ExtractionResult(
        entities=tuple(sorted(entities, key=lambda entity: entity.span[0]))
    )
