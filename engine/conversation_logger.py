
"""Record CourtMate conversations as structured JSONL data."""

import json
import re
from uuid import uuid4
from datetime import datetime, timezone
from pathlib import Path
from collections.abc import Callable

from engine.dialogue_manager import DialogueTurn
from engine.session import SessionState


class ConversationLogger:
    """Save one structured record for each conversation turn."""

    def __init__(
        self,
        log_path: str | Path,
        clock: Callable[[], datetime] | None = None,
        *, participant_id: str | None = None
    ) -> None:
        """Set the log location and optional clock."""

        self.log_path = Path(log_path)
        if participant_id is not None and not re.fullmatch(r"[A-Za-z0-9]{6,10}", participant_id):
            raise ValueError("Use a non-identifying 6–10 character participant code.")
        self.participant_id = participant_id
        self.session_id = uuid4().hex
        self.clock = clock or (
            lambda: datetime.now(timezone.utc)
        )

    def log(
        self,
        turn: DialogueTurn,
        session: SessionState
    ) -> None:
        """Append a conversation turn to the JSONL file."""

        timestamp = self.clock()

        if timestamp.tzinfo is None:
            raise ValueError("The clock must provide a timezone.")

        # Store a copy of the current booking slots, if any.
        slots = (
            dict(session.frame.slots)
            if session.frame is not None
            else {}
        )

        record = {
            "session_id": self.session_id,
            "participant_id": self.participant_id,
            "timestamp": timestamp.astimezone(
                timezone.utc
            ).isoformat(timespec="seconds"),
            "state": session.phase.value,
            "input": turn.interpretation.text,
            "intent": turn.interpretation.intent,
            "score": round(turn.interpretation.score, 4),
            "slots": slots,
            "action": turn.action,
            "response": turn.response
        }

        # Create the log directory when necessary.
        self.log_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        # Append one JSON object per line.
        with self.log_path.open("a", encoding="utf-8") as file:
            file.write(
                json.dumps(record, ensure_ascii=False) + "\n"
            )
