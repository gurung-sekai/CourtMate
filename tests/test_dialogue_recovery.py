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
