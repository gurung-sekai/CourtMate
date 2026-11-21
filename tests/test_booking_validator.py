
"""Tests for CourtMate's booking validation rules."""

import unittest


from engine.booking_validator import (
    BookingPolicy,
    validate_booking,
)
from engine.session import BookingFrame


class TestBookingValidator(unittest.TestCase):

    def setUp(self):
        self.policy = BookingPolicy(
            allowed_sports=frozenset({
                "badminton",
                "tennis"
            })
        )

    def validate_sport(self, sport):
        frame = BookingFrame()
        frame.slots["sport"] = sport

        return validate_booking(
            frame,
            policy=self.policy
        )

    def test_supported_sports(self):
        """Badminton and tennis must be accepted."""

        for sport in ("badminton", "tennis"):
            with self.subTest(sport=sport):
                issues = self.validate_sport(sport)
                self.assertEqual(issues, ())

    def test_unsupported_sport(self):
        """Unsupported sports must be rejected."""

        issues = self.validate_sport("squash")

        self.assertEqual(len(issues), 1)
        self.assertEqual(
            issues[0].code,
            "unsupported_sport"
        )
        self.assertEqual(issues[0].field, "sport")

    def test_sport_error_uses_policy_configuration(self):
        """Error messages must not assume badminton and tennis are universal."""
        policy = BookingPolicy(allowed_sports=frozenset({"squash"}))
        frame = BookingFrame()
        frame.slots["sport"] = "tennis"

        issues = validate_booking(frame, policy=policy)

        self.assertEqual(issues[0].code, "unsupported_sport")
        self.assertIn("squash", issues[0].message)
        self.assertNotIn("badminton", issues[0].message)

    def test_no_sports_available(self):
        """An empty policy gives a useful explanation."""
        policy = BookingPolicy(allowed_sports=frozenset())
        frame = BookingFrame()
        frame.slots["sport"] = "tennis"
        issues = validate_booking(frame, policy=policy)
        self.assertEqual(issues[0].code, "unsupported_sport")
        self.assertIn("no sports", issues[0].message.lower())

    def test_missing_sport(self):
        """A booking without a sport is incomplete."""

        issues = self.validate_sport(None)

        self.assertEqual(len(issues), 1)
        self.assertEqual(
            issues[0].code,
            "missing_sport"
        )


if __name__ == "__main__":
    unittest.main()
