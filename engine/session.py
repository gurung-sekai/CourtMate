"""Store the current state of a CourtMate conversation."""

from dataclasses import dataclass, field
from enum import Enum


class DialoguePhase(str, Enum):
    """Represent the current stage of a conversation."""

    IDLE = "IDLE"
    COLLECTING = "COLLECTING"
    AWAITING_CONFIRMATION = "AWAITING_CONFIRMATION"


@dataclass
class BookingFrame:
    """Store information collected for a booking transaction."""

    task: str = "BOOK"
    slots: dict[str, str | int | None] = field(
        default_factory=lambda: {
            "sport": None,
            "date": None,
            "start_time": None,
            "duration": None
        }
    )
    pending_slot: str | None = None
    reprompt_count: int = 0


@dataclass
class SessionState:
    """Store information remembered during a conversation."""

    name: str | None = None
    phase: DialoguePhase = DialoguePhase.IDLE
    frame: BookingFrame | None = None
