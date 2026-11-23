"""Check that shared dialogue routing keeps existing conversation behaviour."""

import unittest
from datetime import datetime, timezone
from pathlib import Path

from engine.cancellation import cancellation_kind
from engine.dialogue_manager import DialogueManager
from engine.matcher_factory import build_matcher
from engine.qa_retriever import QARetriever
from engine.session import DialoguePhase

NOW = datetime(2026, 11, 16, 14, tzinfo=timezone.utc)


class TestDialogueRoutingRefactor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.qa = QARetriever(root / "data" / "COMP3074-CW1-Dataset.csv")
        cls.matcher = build_matcher(root, cls.qa)

    def setUp(self):
        self.bot = DialogueManager(self.matcher, self.qa, clock=lambda: NOW)

    def test_cancellation_phrases_have_distinct_meanings(self):
        self.assertEqual(cancellation_kind("cancel my booking"), "request")
        self.assertEqual(cancellation_kind("Can I cancel my booking?"), "question")
        self.assertEqual(cancellation_kind("I don't want to cancel my booking"), "negated")
        self.assertIsNone(cancellation_kind("book a tennis court"))

    def test_name_in_idle_state(self):
        turn = self.bot.process("my name is Alex")
        self.assertEqual(turn.action, "set_name")
        self.assertEqual(self.bot.session.name, "Alex")

    def test_name_during_booking_keeps_slot_question(self):
        self.bot.process("book a badminton court")
        question = self.bot.session.pending_question
        turn = self.bot.process("my name is Alex")
        self.assertEqual(turn.action, "set_name")
        self.assertIs(self.bot.session.pending_question, question)

    def test_qa_during_booking_keeps_slot_question(self):
        self.bot.process("book a badminton court")
        question = self.bot.session.pending_question
        turn = self.bot.process("What are stocks and bonds?")
        self.assertEqual(turn.action, "qa_answer")
        self.assertIs(self.bot.session.pending_question, question)

    def test_qa_during_clarification_keeps_choice(self):
        self.bot.process("tomorrow")
        question = self.bot.session.pending_question
        self.assertEqual(question.kind, "choice")
        self.assertEqual(self.bot.process("What are stocks and bonds?").action, "qa_answer")
        self.assertIs(self.bot.session.pending_question, question)
        self.assertEqual(self.bot.process("first").action, "resolve_choice")

    def test_name_during_confirmation_does_not_reserve(self):
        self.bot.process("book badminton tomorrow at 6pm for an hour")
        self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)
        self.assertEqual(self.bot.process("my name is Alex").action, "set_name")
        self.assertEqual(self.bot.booking_service.list_bookings("Alex"), ())
        self.assertEqual(self.bot.process("yes").action, "confirm_booking")

    def test_cancellation_question_preserves_draft(self):
        self.bot.process("book badminton")
        frame = self.bot.session.frame
        question = self.bot.session.pending_question
        self.assertEqual(self.bot.process("Can I cancel my booking?").action, "qa_answer")
        self.assertIs(self.bot.session.frame, frame)
        self.assertIs(self.bot.session.pending_question, question)

    def test_cancellation_request_still_clarifies(self):
        self.bot.process("book badminton")
        self.assertEqual(self.bot.process("cancel my booking").action, "clarify_task_switch")
        self.assertIsNotNone(self.bot.session.suspended_question)
        self.assertEqual(self.bot.process("abandon draft").action, "abandon_booking")
        self.assertIsNone(self.bot.session.frame)

    def test_idle_qa_still_works(self):
        self.assertEqual(self.bot.process("What are stocks and bonds?").action, "qa_answer")


if __name__ == "__main__":
    unittest.main()
