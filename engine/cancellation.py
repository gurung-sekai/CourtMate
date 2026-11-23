"""Recognise instructions and questions about cancelling bookings."""

import re

CANCELLATION_REFERENCE = re.compile(
    r"\b(?:cancel|delete)\s+(?:(?:my|the|a|an existing)\s+)?(?:booking|reservation)\b",
    re.IGNORECASE,
)
CANCELLATION_QUESTION = re.compile(
    r"^(?:can|could|how|what|why|is|are|do|does|would|will)\b",
    re.IGNORECASE,
)
CANCELLATION_NEGATION = re.compile(
    r"\b(?:don't|do not|never|not)\s+(?:want to\s+)?(?:cancel|delete)\b",
    re.IGNORECASE,
)


def cancellation_kind(message: str) -> str | None:
    """Distinguish a cancellation request from a question or negation."""
    if not CANCELLATION_REFERENCE.search(message):
        return None
    if CANCELLATION_NEGATION.search(message):
        return "negated"
    if CANCELLATION_QUESTION.match(message) or message.endswith("?"):
        return "question"
    return "request"
