"""Shared recognition of explicit booking commands."""

import re

# A command beginning with "book" or "reserve" (optionally "please").
BOOKING_REQUEST_PATTERN = re.compile(r"^(?:please\s+)?(?:book|reserve)\b", re.IGNORECASE)
