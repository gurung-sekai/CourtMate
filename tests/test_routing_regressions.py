"""Regression tests for routing, identity and safe session endings."""

import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from engine.matcher_factory import build_matcher
from engine.qa_retriever import QARetriever
from engine.identity import extract_name
from main import main


ROOT = Path(__file__).resolve().parents[1]


class TestRoutingRegressions(unittest.TestCase):
    """Prevent known mistakes from returning as the chatbot grows."""

    @classmethod
    def setUpClass(cls) -> None:
        """Use the same intent configuration as production."""
        cls.qa = QARetriever(
            ROOT / "data" / "COMP3074-CW1-Dataset.csv"
        )
        cls.matcher = build_matcher(ROOT, cls.qa)

    def test_background_idf_is_used(self):
        """Ensure the matcher learns vocabulary from QA questions."""
        self.assertIn(
            "stocks",
            self.matcher.vectoriser.idf_
        )
        self.assertNotIn(
            "stocks",
            self.matcher.known_words
        )

    def test_general_questions_reach_qa(self):
        """General knowledge must not be mistaken for a user intent."""
        for question in (
            "What are stocks and bonds?",
            "What continent is Australia?"
        ):
            with self.subTest(question=question):
                self.assertEqual(
                    self.matcher.predict(question).status,
                    "unknown"
                )
                self.assertIsNotNone(self.qa.search(question))

    def test_general_question_hijack_rate(self):
        """Check misrouting across distinct questions in the lab dataset."""
        questions = {row["Question"] for row in self.qa.records}
        hijacked = sum(
            self.matcher.predict(question).status != "unknown"
            for question in questions
        )
        self.assertLess(hijacked / len(questions), 0.02)

    def test_name_validation(self):
        """Commands and negations must not be stored as names."""
        for phrase in (
            "call me back", "call me later", "call me tomorrow",
            "my name is not important"
        ):
            with self.subTest(phrase=phrase):
                self.assertIsNone(extract_name(phrase))
        self.assertEqual(extract_name("Hi, my name is james"), "James")
        self.assertEqual(extract_name("Hello I'm Laura"), "Laura")
        self.assertEqual(extract_name("I'm Laura", awaiting_name=True), "Laura")
        self.assertIsNone(extract_name("I'm Laura"))
        for phrase in ("I'm tired", "I'm fine", "I'm a student"):
            with self.subTest(phrase=phrase):
                self.assertIsNone(extract_name(phrase))

    def test_fuzzy_goodbye_does_not_end_session(self):
        """Only explicit farewell commands may close the chatbot."""
        output = StringIO()
        with patch("builtins.input", side_effect=["i quit tennis", "help", "exit"]):
            with redirect_stdout(output):
                main()
        text = output.getvalue()
        self.assertIn("I can answer general knowledge questions", text)
        self.assertIn("Goodbye", text)

    def test_checkpoint_dialogue(self):
        """All core checkpoint prompts work together."""
        output = StringIO()
        messages = [
            "hello", "my name is James", "what is my name",
            "how are you", "what can you do", "what are stocks and bonds?",
            "exit"
        ]
        with patch("builtins.input", side_effect=messages):
            with redirect_stdout(output):
                main()
        text = output.getvalue()
        self.assertIn("Nice to meet you, James", text)
        self.assertIn("Your name is James", text)
        self.assertIn("I'm doing well", text)
        self.assertIn("Bonds and stocks are both securities", text)
        self.assertIn("Goodbye, James", text)

    def test_small_talk_in_real_chat(self):
        """Check small-talk response selection in the CLI."""
        output = StringIO()
        messages = [
            "how are you",
            "thank you",
            "are you a robot",
            "who made you",
            "exit"
        ]

        with patch("builtins.input", side_effect=messages):
            with redirect_stdout(output):
                main()

        text = output.getvalue()
        self.assertIn("I'm doing well", text)
        self.assertIn("You're welcome!", text)
        self.assertIn("sports booking chatbot", text)
        self.assertIn("student-built chatbot", text)


if __name__ == "__main__":
    unittest.main()
