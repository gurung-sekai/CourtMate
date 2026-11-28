"""Check clarification recovery and context-sensitive help."""

import unittest
from datetime import datetime, timezone
from pathlib import Path

from engine.dialogue_manager import DialogueManager
from engine.matcher_factory import build_matcher
from engine.qa_retriever import QARetriever

NOW = datetime(2026, 11, 16, 14, tzinfo=timezone.utc)


class TestDialogueRecovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.qa = QARetriever(root / "data" / "COMP3074-CW1-Dataset.csv")
        cls.matcher = build_matcher(root, cls.qa)

    def setUp(self):
        self.bot = DialogueManager(self.matcher, self.qa, clock=lambda: NOW)

    def test_friendly_thanks_without_an_unnecessary_choice(self):
        turn = self.bot.process("thanks")
        self.assertEqual(turn.action, "intent_response")
        self.assertEqual(turn.response, "You're welcome!")
        self.assertIsNone(self.bot.session.pending_question)

    def test_user_can_escape_ambiguous_intent_choice(self):
        first = self.bot.process("tomorrow")
        self.assertEqual(first.action, "clarify")
        second = self.bot.process("how are you")
        self.assertEqual(second.action, "intent_response")
        self.assertIsNone(self.bot.session.pending_question)

    def test_explicit_booking_escapes_choice_with_all_slots(self):
        for message, sport, hour in (
            ("book tennis tomorrow at 5pm for one hour", "tennis", "17:00"),
            ("I'd like to book badminton tomorrow at 6pm for an hour", "badminton", "18:00"),
            ("Could you reserve tennis tomorrow at 5pm for an hour?", "tennis", "17:00"),
        ):
            with self.subTest(message=message):
                bot = DialogueManager(self.matcher, self.qa, clock=lambda: NOW)
                bot.process("My name is Alex")
                self.assertEqual(bot.process("tomorrow").action, "clarify")
                turn = bot.process(message)
                self.assertEqual(turn.action, "resolve_choice")
                self.assertEqual(bot.session.frame.slots, {
                    "sport": sport, "date": "2026-11-17",
                    "start_time": hour, "duration": 60,
                })
                self.assertEqual(bot.session.pending_question.kind, "confirm")
                self.assertFalse(bot.booking_service.list_bookings("Alex"))
                bot.process("yes")
                self.assertEqual(len(bot.booking_service.list_bookings("Alex")), 1)

    def test_polite_booking_preserves_slots_from_idle(self):
        self.bot.process("My name is Alex")
        self.bot.process("Could you reserve tennis tomorrow at 5pm for an hour?")
        self.assertEqual(self.bot.session.frame.slots, {
            "sport": "tennis", "date": "2026-11-17",
            "start_time": "17:00", "duration": 60,
        })
        self.assertFalse(self.bot.booking_service.list_bookings("Alex"))

    def test_pending_choice_not_bypassed_by_negation_or_unrelated_booking(self):
        from engine.booking_requests import BOOKING_REQUEST_PATTERN
        for message in ("I don't want to book tennis", "Could you not book tennis",
                        "What does book a court mean?"):
            self.assertIsNone(BOOKING_REQUEST_PATTERN.match(message))
        self.bot.process("My name is Alex")
        self.bot.process("tomorrow")
        self.bot.process("Could you reserve a table at a restaurant?")
        self.assertIsNone(self.bot.session.frame)
        self.assertFalse(self.bot.booking_service.list_bookings("Alex"))

    def test_unanswerable_question_keeps_booking_question_active(self):
        self.bot.process("book a court")
        question = self.bot.session.pending_question
        turn = self.bot.process("what is the colour of my invisible shoes")
        self.assertEqual(turn.action, "reprompt")
        self.assertIn("booking details are unchanged", turn.response)
        self.assertIs(self.bot.session.pending_question, question)

    def test_qa_detour_keeps_booking_question_active(self):
        self.bot.process("book badminton")
        question = self.bot.session.pending_question
        turn = self.bot.process("What are stocks and bonds")
        self.assertEqual(turn.action, "qa_answer")
        self.assertIs(self.bot.session.pending_question, question)


if __name__ == "__main__":
    unittest.main()
