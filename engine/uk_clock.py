"""Convert UTC to UK time using standard Python.

BST starts and ends at 01:00 UTC on the last Sundays of March and October.
No external timezone data is needed.
"""
from datetime import date, datetime, timedelta, timezone


def _last_sunday(year: int, month: int) -> date:
    """Find the last Sunday of a month."""
    next_month = date(year + (month == 12), month % 12 + 1, 1)
    last_day = next_month - timedelta(days=1)
    return last_day - timedelta(days=(last_day.weekday() + 1) % 7)


def to_uk_time(instant: datetime) -> datetime:
    """Convert a timezone-aware instant to GMT or BST."""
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
