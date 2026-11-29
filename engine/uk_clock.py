"""UK local time using UTC and modern statutory BST boundaries.

BST runs from 01:00 UTC on the last Sunday of March until 01:00 UTC
on the last Sunday of October. The calculation needs only the standard
library, avoiding a separate tzdata dependency on Windows installations
where zoneinfo cannot find an IANA timezone database.
"""
from datetime import date, datetime, timedelta, timezone


def _last_sunday(year: int, month: int) -> date:
    """Find the last Sunday of the given calendar month."""
    next_month = date(year + (month == 12), month % 12 + 1, 1)
    last_day = next_month - timedelta(days=1)
    return last_day - timedelta(days=(last_day.weekday() + 1) % 7)


def to_uk_time(instant: datetime) -> datetime:
    """Convert an aware instant into UK local time (GMT or BST)."""
    if not isinstance(instant, datetime) or instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("A timezone-aware datetime is required.")
    utc = instant.astimezone(timezone.utc)
    year = utc.year
    # Summer Time Order 2002, art. 2: 01:00 GMT on the last Sundays of March and October.
    # https://www.legislation.gov.uk/uksi/2002/262/made
    starts = datetime.combine(_last_sunday(year, 3), datetime.min.time(), timezone.utc) + timedelta(hours=1)
    ends = datetime.combine(_last_sunday(year, 10), datetime.min.time(), timezone.utc) + timedelta(hours=1)
    offset = timedelta(hours=1) if starts <= utc < ends else timedelta()
    return utc.astimezone(timezone(offset))
