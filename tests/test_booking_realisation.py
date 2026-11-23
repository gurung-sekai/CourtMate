"""Check rule-based booking realisation and implicit confirmation."""

import unittest
from datetime import datetime, timezone
from pathlib import Path

from engine.booking_nlg import (
    booking_summary, readable_date, readable_duration, readable_time,
)
from engine.dialogue_manager import DialogueManager
from engine.matcher_factory import build_matcher
from engine.qa_retriever import QARetriever
from engine.session import DialoguePhase

NOW = datetime(2026, 11, 16, 14, tzinfo=timezone.utc)


class TestBookingRealisation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.qa = QARetriever(root / "data" / "COMP3074-CW1-Dataset.csv")
        cls.matcher = build_matcher(root, cls.qa)

    def setUp(self):
        self.bot = DialogueManager(self.matcher, self.qa, clock=lambda: NOW)

    def test_dates_times_and_duration_read_naturally(self):
        self.assertEqual(readable_date("2026-11-17"), "Tue 17 Nov 2026")
        self.assertEqual(readable_time("18:00"), "6pm")
        self.assertEqual(readable_time("08:00"), "8am")
        self.assertEqual(readable_time("12:30"), "12:30pm")
        self.assertEqual(readable_duration(60), "1 hour")
        self.assertEqual(readable_duration(120), "2 hours")

    def test_summary_uses_readable_format(self):
        slots = {
            "sport": "tennis", "date": "2026-11-17",
            "start_time": "18:00", "duration": 60,
        }
        self.assertEqual(
            booking_summary(slots),
            "tennis on Tue 17 Nov 2026 at 6pm for 1 hour",
        )

    def test_slot_acknowledgement_echoes_recognised_detail(self):
        self.bot.process("book a court")
        turn = self.bot.process("tennis")
        self.assertEqual(turn.action, "fill_slot")
        self.assertIn("Got it: tennis", turn.response)
        self.assertEqual(self.bot.session.frame.slots["sport"], "tennis")
        self.assertEqual(self.bot.session.phase, DialoguePhase.COLLECTING)

    def test_progress_marker_and_implicit_confirmation(self):
        self.bot.process("book tennis tomorrow at 6pm")
        turn = self.bot.process("one hour")
        self.assertEqual(turn.action, "await_confirmation")
        self.assertIn("tennis on Tue 17 Nov 2026 at 6pm for 1 hour", turn.response)
        self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)

    def test_confirmation_names_user_and_preserves_reference(self):
        self.bot.process("my name is Alex")
        self.bot.process("book tennis tomorrow at 6pm for an hour")
        turn = self.bot.process("yes")
        self.assertEqual(turn.action, "confirm_booking")
        self.assertIn("Alex", turn.response)
        self.assertIn("Tue 17 Nov 2026", turn.response)
        self.assertIn("CM0001", turn.response)


if __name__ == "__main__":
    unittest.main()
