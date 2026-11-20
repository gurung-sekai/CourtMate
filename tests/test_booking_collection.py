"""Test contextual booking draft collection without saving transactions."""

import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from engine.dialogue_manager import DialogueManager
from engine.matcher_factory import build_matcher
from engine.qa_retriever import QARetriever
from engine.session import DialoguePhase

NOW = datetime(2026, 11, 16, 14, 0, tzinfo=ZoneInfo("Europe/London"))


class TestBookingCollection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.qa = QARetriever(root / "data" / "COMP3074-CW1-Dataset.csv")
        cls.matcher = build_matcher(root, cls.qa)

    def setUp(self):
        self.bot = DialogueManager(self.matcher, self.qa, clock=lambda: NOW)

    def test_multiturn_collects_correct_slots(self):
        self.assertEqual(self.bot.process("Book badminton").action, "start_booking")
        self.assertEqual(self.bot.session.pending_question.expected, "date")
        self.assertEqual(self.bot.process("tomorrow").action, "fill_slot")
        self.assertEqual(self.bot.session.frame.slots["date"], "2026-11-17")
        self.assertEqual(self.bot.process("6pm").action, "fill_slot")
        self.assertEqual(self.bot.session.frame.slots["start_time"], "18:00")
        self.assertEqual(self.bot.session.pending_question.expected, "duration")

    def test_complete_request_is_draft_only(self):
        turn = self.bot.process("Book badminton tomorrow at 6pm for an hour")
        self.assertEqual(turn.action, "start_booking")
        self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)
        self.assertEqual(self.bot.session.frame.slots, {
            "sport": "badminton", "date": "2026-11-17",
            "start_time": "18:00", "duration": 60,
        })
        self.assertIn("No reservation has been made", turn.response)

    def test_ambiguous_time_never_fills_slot(self):
        self.bot.process("Book badminton")
        self.bot.process("tomorrow")
        turn = self.bot.process("half six")
        self.assertEqual(turn.action, "reprompt")
        self.assertIsNone(self.bot.session.frame.slots["start_time"])
        self.assertIn("18:30", turn.response)
        self.assertEqual(self.bot.process("6:30pm").action, "fill_slot")

    def test_sport_correction(self):
        self.bot.process("Book badminton")
        self.bot.process("tomorrow")
        turn = self.bot.process("Actually, tennis instead")
        self.assertEqual(turn.action, "fill_slot")
        self.assertEqual(self.bot.session.frame.slots["sport"], "tennis")

    def test_unsupported_sport_is_not_filled(self):
        self.bot.process("Book a court")
        turn = self.bot.process("table tennis")
        self.assertEqual(turn.action, "reprompt")
        self.assertIsNone(self.bot.session.frame.slots["sport"])

    def test_qa_detour_preserves_pending_slot(self):
        self.bot.process("Book badminton")
        question = self.bot.session.pending_question
        turn = self.bot.process("What are stocks and bonds?")
        self.assertEqual(turn.action, "qa_answer")
        self.assertIs(self.bot.session.pending_question, question)
        self.assertEqual(self.bot.process("tomorrow").action, "fill_slot")

    def test_help_does_not_clear_slot(self):
        self.bot.process("Book badminton")
        self.assertEqual(self.bot.process("help").action, "intent_response")
        self.assertEqual(self.bot.session.pending_question.expected, "date")

    def test_abandonment_preserves_name(self):
        self.bot.process("my name is James")
        self.bot.process("Book badminton")
        turn = self.bot.process("start over")
        self.assertEqual(turn.action, "abandon_booking")
        self.assertIsNone(self.bot.session.frame)
        self.assertIsNone(self.bot.session.pending_question)
        self.assertEqual(self.bot.session.phase, DialoguePhase.IDLE)
        self.assertEqual(self.bot.session.name, "James")

    def test_yes_does_not_commit_booking(self):
        self.bot.process("Book badminton tomorrow at 6pm for an hour")
        turn = self.bot.process("yes")
        self.assertEqual(turn.action, "confirmation_unavailable")
        self.assertIn("No court was booked", turn.response)
        self.assertIsNone(self.bot.session.frame)
        self.assertNotEqual(self.bot.process("yes").action, "confirm_booking")

    def test_yes_but_new_time_is_a_correction(self):
        self.bot.process("Book badminton tomorrow at 6pm for an hour")
        turn = self.bot.process("yes but 8pm")
        self.assertEqual(turn.action, "fill_slot")
        self.assertEqual(self.bot.session.frame.slots["start_time"], "20:00")
        self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)
        self.assertIn("No booking has been made", turn.response)

    def test_decline_discards_draft(self):
        self.bot.process("Book badminton tomorrow at 6pm for an hour")
        self.assertEqual(self.bot.process("no").action, "abandon_booking")
        self.assertIsNone(self.bot.session.frame)


if __name__ == "__main__":
    unittest.main()
