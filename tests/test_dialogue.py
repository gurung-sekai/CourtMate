
"""Tests for CourtMate's basic conversation features."""

import unittest

from engine.identity import extract_name
from engine.nlg import respond, small_talk_response


class TestDialogue(unittest.TestCase):
    """Check name handling and chatbot responses."""

    def test_name_extraction(self):
        """Recognise names from clear user statements."""
        self.assertEqual(
            extract_name("My name is James"),
            "James"
        )

        self.assertEqual(
            extract_name("Call me Alex"),
            "Alex"
        )

    def test_non_name_statements(self):
        """Avoid interpreting unrelated messages as names."""
        self.assertIsNone(extract_name("I am tired"))
        self.assertIsNone(extract_name("I want to book tennis"))

    def test_greeting(self):
        """Ask for the user's name when it is unknown."""
        response = respond("GREETING", "hello", None)

        self.assertIn("What's your name", response)

    def test_personalisation(self):
        """Use a remembered name in later responses."""
        response = respond("GET_NAME", "what is my name", "James")

        self.assertIn("James", response)

    def test_help(self):
        """Explain what the current prototype can do."""
        response = respond("HELP", "help", None)

        self.assertIn("book a badminton or tennis court", response)
        self.assertIn("Please give your name", response)

    def test_small_talk(self):
        """Respond appropriately when thanked."""
        response = small_talk_response("thanks")

        self.assertEqual(response, "You're welcome!")

    def test_small_talk_uses_response_key(self):
        """Responses must depend on keys, not message substrings."""
        response = respond(
            "SMALL_TALK",
            "both courts please",
            None,
            response_key="thanks"
        )

        self.assertEqual(response, "You're welcome!")
        self.assertNotEqual(
            small_talk_response("both courts please"),
            "Yes! I'm CourtMate, a sports booking chatbot."
        )

    def test_booking_safety(self):
        """Do not claim that an unfinished transaction succeeded."""
        booking = respond("BOOK", "book tennis", None)
        cancellation = respond(
            "CANCEL_BOOKING",
            "cancel my booking",
            None
        )

        self.assertIn("Say 'book a court'", booking)
        self.assertIn("can't cancel bookings yet", cancellation)


if __name__ == "__main__":
    unittest.main()
