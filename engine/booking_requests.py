"""Shared recognition of explicit booking commands."""

# AI-assisted robustness refinements; see README and the report AI statement.

import re

# Anchored affirmative request prefixes, not arbitrary mentions of booking.
BOOKING_REQUEST_PATTERN = re.compile(
    r"^(?:(?:hi|hello|hey|hiya)(?:\s+there)?|good\s+(?:morning|afternoon|evening))?[\s,!.]*"
    r"(?:please\s+)?"
    r"(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?"
    r"|(?:can|could|may)\s+i\s+"
    r"|i(?:['’]d|\s+would)\s+like\s+to\s+"
    r"|i\s+(?:want|need)\s+to\s+)?"
    r"(?:book|reserve)\b", re.IGNORECASE,
)
