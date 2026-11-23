
"""Tests for CourtMate's structured conversation logger."""

import json
import tempfile
import unittest

from contextlib import redirect_stdout
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from engine.conversation_logger import ConversationLogger
from engine.dialogue_manager import DialogueTurn
from engine.interpretation import Interpretation
from engine.session import BookingFrame, DialoguePhase, SessionState
from main import main


class TestConversationLogger(unittest.TestCase):
    """Verify the logger writes consistent JSONL records."""

    def setUp(self):
        """Create an isolated temporary log location."""

        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.log_path = (
            Path(self.temp_dir.name) / "conversation.jsonl"
        )

        self.logger = ConversationLogger(
            self.log_path,
            clock=lambda: datetime(
                2026, 11, 20, 17, 30,
                tzinfo=timezone.utc
            )
        )

        self.turn = DialogueTurn(
            response="You're welcome!",
            interpretation=Interpretation(
                text="thank you",
                kind="intent",
                intent="SMALL_TALK",
                score=0.95,
                response_key="thanks"
            ),
            action="intent_response"
        )

    def read_records(self):
        """Read all records from the temporary log."""

        with self.log_path.open(encoding="utf-8") as file:
            return [json.loads(line) for line in file]

    def test_log_record_fields(self):
        """Write the required fields with a consistent timestamp."""

        self.logger.log(self.turn, SessionState())

        record = self.read_records()[0]

        self.assertEqual(
            set(record),
            {
                "timestamp", "state", "input", "intent",
                "score", "slots", "action", "response", "session_id", "participant_id"
            }
        )

        self.assertEqual(
            record["timestamp"],
            "2026-11-20T17:30:00+00:00"
        )
        self.assertEqual(record["state"], "IDLE")
        self.assertEqual(record["intent"], "SMALL_TALK")
        self.assertEqual(record["action"], "intent_response")

    def test_logs_current_booking_slots(self):
        """Record a snapshot of the current booking frame."""

        frame = BookingFrame()
        frame.slots["sport"] = "badminton"

        session = SessionState(
            phase=DialoguePhase.COLLECTING,
            frame=frame
        )

        self.logger.log(self.turn, session)

        frame.slots["sport"] = "tennis"

        record = self.read_records()[0]

        self.assertEqual(record["state"], "COLLECTING")
        self.assertEqual(
            record["slots"]["sport"],
            "badminton"
        )

    def test_multiple_turns_append(self):
        """Keep earlier records when new turns are logged."""

        session = SessionState()

        self.logger.log(self.turn, session)
        self.logger.log(self.turn, session)

        self.assertEqual(len(self.read_records()), 2)

    def test_session_and_participant_ids(self):
        logger = ConversationLogger(self.log_path, participant_id="AB1234")
        logger.log(self.turn, SessionState())
        logger.log(self.turn, SessionState())
        second = ConversationLogger(self.log_path, participant_id="CD5678")
        second.log(self.turn, SessionState())
        first, repeat, other = self.read_records()
        self.assertEqual(first["session_id"], repeat["session_id"])
        self.assertNotEqual(first["session_id"], other["session_id"])
        self.assertEqual(first["participant_id"], "AB1234")
        self.assertEqual(other["participant_id"], "CD5678")
        with self.assertRaises(ValueError):
            ConversationLogger(self.log_path, participant_id="name@example.com")

    def test_cli_logging(self):
        """Verify real chatbot turns can be logged."""

        with patch(
            "builtins.input",
            side_effect=["My name is James", "exit"]
        ):
            with redirect_stdout(StringIO()):
                main(log_path=self.log_path)

        records = self.read_records()

        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["action"], "set_name")
        self.assertEqual(records[1]["action"], "exit")
        self.assertIn("James", records[1]["response"])


if __name__ == "__main__":
    unittest.main()
