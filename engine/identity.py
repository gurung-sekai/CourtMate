"""Recognise and validate a user's name."""

import re

# Recognise clear name statements without treating every
# sentence containing "I am" as a person's name.
NAME_PATTERN = re.compile(
    r"(?:(?:hi|hello|hey)[!,.]?\s+)?"
    r"(?:my name is|call me)\s+"
    r"([A-Za-z]+(?:[-'][A-Za-z]+)*"
    r"(?:\s+[A-Za-z]+(?:[-'][A-Za-z]+)*)?)[.!]?",
    re.IGNORECASE
)

# Reject common commands and negations mistaken for names.
INVALID_NAME_WORDS = {
    "later", "back", "tomorrow", "today", "tonight", "now",
    "not", "important", "please", "again", "soon",
    "tennis", "badminton", "booking", "court"
}


def extract_name(message: str) -> str | None:
    """Recognise a name without confusing it with a command."""
    match = NAME_PATTERN.fullmatch(message.strip())
    if not match:
        return None

    candidate = match.group(1)
    if any(
        word.casefold() in INVALID_NAME_WORDS
        for word in candidate.split()
    ):
        return None

    return candidate.title()
