"""Behavioral tests for session-level pending questions."""

import unittest
from pathlib import Path

from engine.dialogue_manager import DialogueManager
from engine.matcher_factory import build_matcher
from engine.qa_retriever import QARetriever
from engine.session import DialoguePhase, PendingQuestion, SessionState


class TestPendingQuestions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.qa = QARetriever(root / "data" / "COMP3074-CW1-Dataset.csv")
        cls.matcher = build_matcher(root, cls.qa)

    def setUp(self):
        self.manager = DialogueManager(self.matcher, self.qa)

    def open_choice(self):
        turn = self.manager.process("tomorrow")
        self.assertEqual(turn.action, "clarify")
        question = self.manager.session.pending_question
        self.assertIsNotNone(question)
        self.assertEqual(question.kind, "choice")
        return question

    def test_choice_is_resolved_in_context(self):
        question = self.open_choice()
        selected = question.expected[0]
        turn = self.manager.process("the first one")
        self.assertEqual(turn.action, "resolve_choice")
        self.assertEqual(turn.interpretation.intent, selected)
        self.assertIsNone(self.manager.session.pending_question)
        self.assertEqual(self.manager.session.phase, DialoguePhase.IDLE)

    def test_second_choice_and_label(self):
        question = self.open_choice()
        second = question.expected[1]
        turn = self.manager.process("second option")
        self.assertEqual(turn.interpretation.intent, second)
        if second == "BOOK":
            self.assertEqual(self.manager.session.pending_question.kind, "slot")
        else:
            self.assertIsNone(self.manager.session.pending_question)

    def test_unavailable_choice_keeps_question(self):
        question = self.open_choice()
        turn = self.manager.process("the third one")
        self.assertEqual(turn.action, "reprompt")
        self.assertIs(self.manager.session.pending_question, question)
        self.assertEqual(question.attempts, 1)

    def test_qa_detour_preserves_question(self):
        question = self.open_choice()
        turn = self.manager.process("What are stocks and bonds?")
        self.assertEqual(turn.action, "qa_answer")
        self.assertIs(self.manager.session.pending_question, question)
        following = self.manager.process("first")
        self.assertEqual(following.action, "resolve_choice")

    def test_help_preserves_question(self):
        question = self.open_choice()
        turn = self.manager.process("help")
        self.assertEqual(turn.action, "intent_response")
        self.assertIs(self.manager.session.pending_question, question)
        self.assertIn("first", turn.response)

    def test_reset_clears_question_not_name(self):
        self.manager.process("My name is James")
        self.open_choice()
        turn = self.manager.process("start over")
        self.assertEqual(turn.action, "reset_context")
        self.assertIsNone(self.manager.session.pending_question)
        self.assertIsNone(self.manager.session.frame)
        self.assertEqual(self.manager.session.name, "James")
        self.assertEqual(self.manager.process("the first one").action, "fallback")

    def test_exit_clears_question(self):
        self.open_choice()
        turn = self.manager.process("exit")
        self.assertTrue(turn.should_exit)
        self.assertIsNone(self.manager.session.pending_question)
        self.assertIsNone(self.manager.session.frame)

    def test_stale_yes_after_choice_is_not_confirmation(self):
        self.open_choice()
        self.assertEqual(self.manager.process("first").action, "resolve_choice")
        turn = self.manager.process("yes")
        self.assertFalse(turn.should_exit)
        self.assertNotEqual(turn.action, "confirm_booking")
        self.assertIsNone(self.manager.session.pending_question)

    def test_name_detour_preserves_question(self):
        self.open_choice()
        turn = self.manager.process("My name is James")
        self.assertEqual(turn.action, "set_name")
        self.assertEqual(self.manager.session.name, "James")
        self.assertIsNotNone(self.manager.session.pending_question)

    def test_session_pending_question_is_independent(self):
        first = SessionState()
        second = SessionState()
        first.pending_question = PendingQuestion(
            kind="choice", expected=("BOOK", "MODIFY_BOOKING"),
            on_resolve="route_intent",
        )
        self.assertIsNone(second.pending_question)


if __name__ == "__main__":
    unittest.main()
