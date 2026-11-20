
"""Tests for CourtMate's dialogue manager."""

import unittest
from pathlib import Path

from engine.dialogue_manager import DialogueManager
from engine.matcher_factory import build_matcher
from engine.qa_retriever import QARetriever
from engine.session import DialoguePhase


class TestDialogueManager(unittest.TestCase):
    """Check conversation routing and session memory."""

    @classmethod
    def setUpClass(cls):
        """Load the NLP components using production configuration."""

        root = Path(__file__).resolve().parents[1]
        dataset = root / "data" / "COMP3074-CW1-Dataset.csv"

        cls.qa = QARetriever(dataset)
        cls.matcher = build_matcher(root, cls.qa)

    def setUp(self):
        """Start a new conversation for each test."""

        self.manager = DialogueManager(self.matcher, self.qa)

    def test_new_session(self):
        """Conversations start without an active transaction."""

        self.assertIsNone(self.manager.session.name)
        self.assertEqual(
            self.manager.session.phase,
            DialoguePhase.IDLE
        )

    def test_name_memory(self):
        """Remember a name across multiple turns."""

        first = self.manager.process("My name is James")
        second = self.manager.process("What is my name?")

        self.assertEqual(first.action, "set_name")
        self.assertEqual(self.manager.session.name, "James")
        self.assertIn("James", second.response)

    def test_question_answering(self):
        """Unknown intents should reach the QA dataset."""

        turn = self.manager.process("What are stocks and bonds?")

        self.assertEqual(turn.action, "qa_answer")
        self.assertEqual(turn.interpretation.kind, "qa")
        self.assertIn("stockholders", turn.response.lower())

    def test_small_talk(self):
        """Use the matched example's response key."""

        turn = self.manager.process("Thank you")

        self.assertEqual(turn.action, "intent_response")
        self.assertEqual(
            turn.interpretation.response_key,
            "thanks"
        )
        self.assertEqual(turn.response, "You're welcome!")

    def test_safe_exit(self):
        """Only explicit farewell commands terminate a session."""

        first = self.manager.process("I quit tennis")
        second = self.manager.process("exit")

        self.assertFalse(first.should_exit)
        self.assertTrue(second.should_exit)
        self.assertEqual(second.action, "exit")

    def test_booking_is_draft_only(self):
        """Recognising a booking starts collection but never commits."""
        turn = self.manager.process("Book a court")
        self.assertEqual(turn.action, "start_booking")
        self.assertEqual(self.manager.session.phase, DialoguePhase.COLLECTING)
        self.assertIsNotNone(self.manager.session.frame)
        self.assertEqual(self.manager.session.pending_question.kind, "slot")

    def test_context_references_do_not_trigger_qa(self):
        """Short references without a pending question need context."""
        for message in ("the first one", "second option", "the last one"):
            with self.subTest(message=message):
                turn = self.manager.process(message)
                self.assertEqual(turn.action, "fallback")
                self.assertEqual(turn.interpretation.kind, "unknown")
                self.assertFalse(turn.should_exit)

    def test_empty_message(self):
        """Empty input must not crash the conversation."""

        turn = self.manager.process("   ")

        self.assertEqual(turn.action, "empty_input")
        self.assertFalse(turn.should_exit)


if __name__ == "__main__":
    unittest.main()
