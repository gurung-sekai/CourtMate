"""Recognise and check user names."""

import re

# Match explicit name introductions.
NAME_PATTERN = re.compile(
    # Allow phrases like "sorry, my name is Alex".
    r"(?:(?:hi|hello|hey|actually|no|sorry|oh)[!,.]?\s+)*"
    r"(?:my name(?:\s+is|['’]s)|(?:you\s+can\s+)?call me|"
    r"i(?:['’]m|\s+am)\s+called)\s+"
    r"([A-Za-z]+(?:[-'][A-Za-z]+)*"
    r"(?:\s+[A-Za-z]+(?:[-'][A-Za-z]+)*)?)[.!]?",
    re.IGNORECASE
)

# Match short introductions such as "Hi, I'm Alex".
INTRO_NAME_PATTERN = re.compile(
    r"(?:(?:hi|hello|hey)[!,.]?\s+)?"
    r"(?:i['’]m|i am)\s+"
    r"([A-Za-z]+(?:[-'][A-Za-z]+)*)[.!]?",
    re.IGNORECASE,
)

# Match names given in response to a name prompt.
CONTEXT_NAME_PATTERN = re.compile(
    r"(?:it(?:['’]s|\s+is)|this\s+is)\s+"
    r"([A-Za-z]+(?:[-'][A-Za-z]+)*"
    r"(?:\s+[A-Za-z]+(?:[-'][A-Za-z]+)*)?)[.!]?",
    re.IGNORECASE,
)

INVALID_INTRO_NAME_WORDS = {
    "a", "an", "the", "not", "fine", "good", "great", "okay", "ok",
    "tired", "hungry", "sad", "happy", "busy", "sick", "sorry",
    "here", "ready", "free", "late", "early", "bored", "well",
    "going", "trying", "looking", "thinking", "booking",
    "done", "finished", "leaving", "off", "out", "in", "all",
    "me", "it", "this", "that", "okay", "wrong", "right", "help", "nothing",
}

# Reject common commands and negations.
INVALID_NAME_WORDS = {
    "later", "back", "tomorrow", "today", "tonight", "now",
    "not", "important", "please", "again", "soon",
    "tennis", "badminton", "booking", "court"
}


def _format_name(candidate: str) -> str:
    """Keep existing capitals; capitalise all-lowercase names."""
    return candidate if any(letter.isupper() for letter in candidate) else candidate.title()


def extract_name(message: str, *, awaiting_name: bool = False,
                 known_name: str | None = None) -> str | None:
    """Recognise names without mistaking commands for names."""
    clean = message.strip()
    match = NAME_PATTERN.fullmatch(clean)
    implicit_intro = False
    contextual_reply = False
    if not match and awaiting_name and known_name is None:
        match = CONTEXT_NAME_PATTERN.fullmatch(clean)
        contextual_reply = match is not None
    if not match and known_name is None:
        # Only accept short introductions after a greeting or name prompt.
        greeted = re.match(r"^(?:hi|hello|hey)[!,.]?\s+", clean, re.I)
        if awaiting_name or greeted:
            match = INTRO_NAME_PATTERN.fullmatch(clean)
            implicit_intro = match is not None
    if not match:
        return None

    candidate = match.group(1)
    # Require capitalisation for an implicit name.
    if implicit_intro and not candidate[0].isupper():
        return None
    if (implicit_intro or contextual_reply) and any(
        word.casefold() in INVALID_INTRO_NAME_WORDS for word in candidate.split()
    ):
        return None
    if any(
        word.casefold() in INVALID_NAME_WORDS
        for word in candidate.split()
    ):
        return None

    return _format_name(candidate)


# Filter bare replies, not explicit name introductions.
NON_NAME_REPLIES = {"what", "why", "how", "who", "when", "where", "idk", "nope",
                    "sure", "stocks", "yes", "no", "done", "nah", "maybe", "dunno", "nothing"}

BARE_NAME_PATTERN = re.compile(
    r"[A-Za-z]+(?:[-'][A-Za-z]+)*(?:\s+[A-Za-z]+(?:[-'][A-Za-z]+)*)?[.!]?"
)


def bare_name(message: str) -> str | None:
    """Find a possible short name for the dialogue manager to check."""
    clean = message.strip().rstrip(".!")
    if not BARE_NAME_PATTERN.fullmatch(clean) or clean.casefold() in NON_NAME_REPLIES:
        return None
    if any(word.casefold() in INVALID_NAME_WORDS | INVALID_INTRO_NAME_WORDS
           for word in clean.split()):
        return None
    # Reject first-person statements such as "I'm Done".
    if re.match(r"^(?:i['’]m|i\s+am|it['’]s|it\s+is|this\s+is)\b", clean, re.I):
        return None
    return _format_name(clean)
