"""Tests for CourtMate's session state and interpretation objects."""

import unittest
from dataclasses import FrozenInstanceError

from engine.intent_matcher import IntentResult
from engine.interpretation import Interpretation
from engine.session import BookingFrame, DialoguePhase, SessionState


class TestSession(unittest.TestCase):
    """Test session state and interpretation objects."""

    def test_initial_session_state(self):
        """A new conversation should begin with no active task."""
        session = SessionState()

        self.assertIsNone(session.name)
        self.assertEqual(session.phase, DialoguePhase.IDLE)
        self.assertIsNone(session.frame)

    def test_booking_frame_slots(self):
        """A new booking frame should have empty slots."""
        frame = BookingFrame()

        self.assertIsNone(frame.slots["sport"])
        self.assertIsNone(frame.slots["date"])
        self.assertIsNone(frame.slots["start_time"])
        self.assertIsNone(frame.slots["duration"])

    def test_frames_have_independent_slots(self):
        """Changes to one booking must not affect another."""
        first = BookingFrame()
        second = BookingFrame()

        first.slots["sport"] = "badminton"

        self.assertEqual(first.slots["sport"], "badminton")
        self.assertIsNone(second.slots["sport"])

    def test_interpretation_preserves_intent_metadata(self):
        """Keep the matched example and response key."""
        result = IntentResult(
            intent="SMALL_TALK",
            score=0.91,
            status="matched",
            matched_example_index=10,
            response_key="thanks"
        )

        interpretation = Interpretation.from_intent_result(
            "thank you",
            result
        )

        self.assertEqual(interpretation.kind, "intent")
        self.assertEqual(interpretation.intent, "SMALL_TALK")
        self.assertEqual(interpretation.response_key, "thanks")
        self.assertEqual(interpretation.matched_example_index, 10)

        with self.assertRaises(FrozenInstanceError):
            interpretation.kind = "unknown"


if __name__ == "__main__":
    unittest.main()
