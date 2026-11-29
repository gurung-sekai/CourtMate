"""Test conversation routing and session safety."""

import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from engine.conversation_logger import ConversationLogger
from engine.dialogue_manager import DialogueManager
from engine.matcher_factory import build_matcher
from engine.qa_retriever import QARetriever
from main import main


class TestArchitectureRegressions(unittest.TestCase):
    """Check core conversation behaviour."""

    @classmethod
    def setUpClass(cls):
        """Use the chatbot's NLP setup."""

        root = Path(__file__).resolve().parents[1]

        cls.qa = QARetriever(
            root / "data" / "COMP3074-CW1-Dataset.csv"
        )

        cls.matcher = build_matcher(root, cls.qa)

    def setUp(self):
        """Create a fresh dialogue session."""

        self.manager = DialogueManager(self.matcher, self.qa)

    def test_explicit_exit_phrases(self):
        """End the session on explicit farewells."""

        phrases = [
            "exit",
            "quit",
            "goodbye",
            "bye",
            "see you later",
            "talk to you later",
            "i'm done for now",
            "see yah"
        ]

        for phrase in phrases:
            with self.subTest(phrase=phrase):
                manager = DialogueManager(self.matcher, self.qa)
                turn = manager.process(phrase)

                self.assertTrue(turn.should_exit)
                self.assertEqual(turn.action, "exit")

    def test_non_exit_messages(self):
        """Keep the session open on unclear farewells."""

        phrases = [
            "later",
            "I quit tennis",
            "I'm done for now, actually wait"
        ]

        for phrase in phrases:
            with self.subTest(phrase=phrase):
                manager = DialogueManager(self.matcher, self.qa)
                turn = manager.process(phrase)

                self.assertFalse(turn.should_exit)

    def test_independent_sessions(self):
        """Keep names separate between sessions."""

        first = DialogueManager(self.matcher, self.qa)
        second = DialogueManager(self.matcher, self.qa)

        first.process("My name is James")

        self.assertEqual(first.session.name, "James")
        self.assertIsNone(second.session.name)

        response = second.process("What is my name?")

        self.assertIn(
            "don't know your name",
            response.response
        )

    def test_logging_disabled_by_default(self):
        """Keep logging off by default."""

        with patch(
            "builtins.input",
            side_effect=["hello", "exit"]
        ):
            with patch.object(
                ConversationLogger, "log"
            ) as mock_log:
                with redirect_stdout(StringIO()):
                    main()

        mock_log.assert_not_called()


if __name__ == "__main__":
    unittest.main()
