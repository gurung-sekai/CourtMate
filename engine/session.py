"""Store the current state of a CourtMate conversation."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Literal


class DialoguePhase(str, Enum):
    """Represent the current stage of a conversation."""

    IDLE = "IDLE"
    COLLECTING = "COLLECTING"
    AWAITING_CONFIRMATION = "AWAITING_CONFIRMATION"


@dataclass
class BookingFrame:
    """Store information collected for a booking transaction."""

    task: str = "BOOK"
    # Available times offered after a booking conflict.
    offered_alternatives: tuple[str, ...] = ()
    # A period is a constraint, not an exact start time. It belongs to this draft.
    time_period: str | None = None
    slots: dict[str, str | int | None] = field(
        default_factory=lambda: {
            "sport": None,
            "date": None,
            "start_time": None,
            "duration": None
        }
    )



PendingKind = Literal["slot", "choice", "confirm"]


@dataclass
class PendingQuestion:
    """Record the one reply CourtMate is currently expecting.

    A named resolution action is stored, never a callback.
    The current dialogue manager resolves choices; slot and confirm
    questions are reserved for the following booking stages.
    """

    kind: PendingKind
    expected: str | tuple[str, ...]
    on_resolve: str
    attempts: int = 0

    def __post_init__(self) -> None:
        if self.kind == "choice":
            if not isinstance(self.expected, tuple) or len(self.expected) < 2:
                raise ValueError("Choice questions need at least two options.")
        elif not isinstance(self.expected, str) or not self.expected:
            raise ValueError("Slot/confirm questions need a named target.")
        if not self.on_resolve:
            raise ValueError("A pending question needs a resolution action.")


@dataclass
class SessionState:
    """Store information remembered during a conversation."""

    name: str | None = None
    awaiting_name: bool = False
    # References of bookings created through this conversation, not merely matching a name.
    confirmed_booking_ids: list[str] = field(default_factory=list)
    phase: DialoguePhase = DialoguePhase.IDLE
    frame: BookingFrame | None = None
    pending_question: PendingQuestion | None = None
    suspended_question: PendingQuestion | None = None
    last_confirmed_sport: str | None = None
    last_confirmed_duration: int | None = None
    required_repair: str | None = None
