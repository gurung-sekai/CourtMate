
"""Tests for CourtMate's intent recognition."""

import unittest
from pathlib import Path

from engine.intent_matcher import IntentMatcher


class TestIntentMatcher(unittest.TestCase):
    """Check that user messages are classified correctly."""

    @classmethod
    def setUpClass(cls) -> None:
        """Load the intent examples once for all tests."""
        project_root = Path(__file__).resolve().parents[1]
        intents_file = project_root / "domain" / "intents.json"

        cls.matcher = IntentMatcher(intents_file)

    def test_known_intents(self):
        """Recognise examples from every supported intent."""
        examples = {
            "hello": "GREETING",
            "how are you": "SMALL_TALK",
            "goodbye": "GOODBYE",
            "help": "HELP",
            "what is my name": "GET_NAME",
            "i want to book badminton": "BOOK",
            "check court availability": "AVAILABILITY",
            "show my bookings": "VIEW_BOOKINGS",
            "change my booking time": "MODIFY_BOOKING",
            "cancel my booking": "CANCEL_BOOKING"
        }

        for message, expected_intent in examples.items():
            with self.subTest(message=message):
                result = self.matcher.predict(message)

                self.assertEqual(result.status, "matched")
                self.assertEqual(result.intent, expected_intent)

    def test_capitalisation(self):
        """Capital letters and punctuation should not change intent."""
        result = self.matcher.predict("HELLO!!!")

        self.assertEqual(result.intent, "GREETING")

    def test_unknown_request(self):
        """Reject messages containing only unfamiliar words."""
        result = self.matcher.predict("pineapple spaceship galaxy")

        self.assertEqual(result.status, "unknown")
        self.assertIsNone(result.intent)

    def test_empty_message(self):
        """Empty messages should not produce an intent."""
        result = self.matcher.predict("   ")

        self.assertEqual(result.status, "unknown")

    def test_invalid_input(self):
        """Reject inputs that are not strings."""
        with self.assertRaises(TypeError):
            self.matcher.predict(None)

    def test_similarity_range(self):
        """Similarity scores should remain within valid bounds."""
        result = self.matcher.predict("hello")

        self.assertGreaterEqual(result.score, 0.0)
        self.assertLessEqual(result.score, 1.0)


if __name__ == "__main__":
    unittest.main()
