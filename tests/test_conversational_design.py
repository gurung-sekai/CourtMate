"""Representative tests of six taught conversational-design principles."""

import unittest
from datetime import datetime, timezone
from pathlib import Path

from engine.dialogue_manager import DialogueManager
from engine.matcher_factory import build_matcher
from engine.qa_retriever import QARetriever
from engine.session import DialoguePhase

NOW = datetime(2026, 11, 16, 14, tzinfo=timezone.utc)


class TestConversationalDesign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.qa = QARetriever(root / "data" / "COMP3074-CW1-Dataset.csv")
        cls.matcher = build_matcher(root, cls.qa)

    def setUp(self):
        self.bot = DialogueManager(self.matcher, self.qa, clock=lambda: NOW)

    def draft(self):
        self.bot.process("my name is Alex")
        self.bot.process("book badminton tomorrow at 6pm for an hour")

    def test_prompt_design_lists_supported_choices(self):
        turn = self.bot.process("book a court")
        self.assertIn("badminton or tennis", turn.response.lower())
        self.assertEqual(self.bot.session.pending_question.expected, "sport")

    def test_discoverability_help_is_contextual(self):
        self.bot.process("book a court")
        question = self.bot.session.pending_question
        turn = self.bot.process("what can I say")
        self.assertEqual(turn.action, "intent_response")
        self.assertIn("badminton or tennis", turn.response)
        self.assertIs(self.bot.session.pending_question, question)

    def test_error_handling_reprompts_with_an_example(self):
        self.bot.process("book a court")
        self.bot.process("banana")
        second = self.bot.process("banana")
        self.assertIn("tennis", second.response)
        self.assertEqual(self.bot.session.phase, DialoguePhase.COLLECTING)

    def test_personalisation_uses_time_and_name(self):
        self.bot.process("my name is Alex")
        turn = self.bot.process("hello")
        self.assertIn("Good afternoon, Alex", turn.response)

    def test_confirmation_requires_whole_message(self):
        self.draft()
        turn = self.bot.process("yes but 8pm")
        self.assertNotEqual(turn.action, "confirm_booking")
        self.assertFalse(self.bot.booking_service.list_bookings("Alex"))

    def test_confirmation_accepts_clear_affirmation(self):
        self.draft()
        turn = self.bot.process("yes please")
        self.assertEqual(turn.action, "confirm_booking")

    def test_refusal_preserves_draft_for_repair(self):
        self.draft()
        frame = self.bot.session.frame
        turn = self.bot.process("no")
        self.assertEqual(turn.action, "reprompt")
        self.assertIs(self.bot.session.frame, frame)
        self.assertEqual(self.bot.process("discard draft").action, "abandon_booking")

    def test_context_preserved_through_qa_detour(self):
        self.bot.process("book a badminton court")
        question = self.bot.session.pending_question
        turn = self.bot.process("What are stocks and bonds")
        self.assertEqual(turn.action, "qa_answer")
        self.assertIs(self.bot.session.pending_question, question)

    def test_ambiguous_confirmation_is_not_saved(self):
        self.draft()
        for utterance in ("yes? what's the price", "not yet", "no wait yes"):
            with self.subTest(utterance=utterance):
                turn = self.bot.process(utterance)
                self.assertNotEqual(turn.action, "confirm_booking")
        self.assertEqual(self.bot.booking_service.list_bookings("Alex"), ())


if __name__ == "__main__":
    unittest.main()
