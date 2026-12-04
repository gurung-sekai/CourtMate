"""Recognise booking requests."""

import re

# Match requests that begin with a booking phrase.
BOOKING_REQUEST_PATTERN = re.compile(
    r"^(?:(?:hi|hello|hey|hiya)(?:\s+there)?|good\s+(?:morning|afternoon|evening))?[\s,!.]*"
    r"(?:please\s+)?"
    r"(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?"
    r"|(?:can|could|may)\s+i\s+"
    r"|i(?:['’]d|\s+would)\s+like\s+to\s+"
    r"|i\s+(?:want|need)\s+to\s+)?"
    r"(?:book|reserve)\b", re.IGNORECASE,
)


# Match possible booking openers.
# Check the rest of the message in the dialogue manager.
IMPLICIT_BOOKING_PATTERN = re.compile(
    r"^(?:(?:hi|hello|hey|yo|hiya)[!,.]?\s+)?"
    r"(?:please\s+)?"
    r"(?:(?:i(?:['’]d|\s+would)\s+(?:like|love)\s+to\s+play"
    r"|i\s+(?:want|need)(?:\s+to\s+play)?"
    r"|i\s+fancy(?:\s+a\s+game\s+of)?"
    r"|(?:can|could|may)\s+i\s+(?:get|have|play))\s+"
    r"(?:a\s+|some\s+)?)?"
    r"(?:badminton|tennis)\b",
    re.IGNORECASE,
)

# Allow only booking-related words outside the extracted slots.
BOOKING_CONNECTORS = frozenset({
    "court", "please", "on", "at", "for", "a", "an", "the", "in",
    "around", "about", "of", "and", "this", "next", "tmrw",
    "morning", "afternoon", "evening", "tonight",
    "one", "two", "three", "four", "five", "six", "seven", "eight",
    "nine", "ten", "eleven", "twelve",
})
