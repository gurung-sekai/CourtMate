
"""Test CourtMate's date validation rules."""

import unittest
from datetime import date

from engine.booking_validator import BookingPolicy, validate_date


class TestBookingDates(unittest.TestCase):

    def setUp(self):
        self.today = date(2026, 11, 16)
        self.policy = BookingPolicy(
            allowed_sports=frozenset({"badminton", "tennis"}),
            max_advance_days=14
        )

    def check(self, value):
        return validate_date(
            value,
            today=self.today,
            policy=self.policy
        )

    def test_today_is_allowed(self):
        self.assertEqual(self.check("2026-11-16"), ())

    def test_last_allowed_date(self):
        self.assertEqual(self.check("2026-11-30"), ())

    def test_missing_date(self):
        issues = self.check(None)
        self.assertEqual(issues[0].code, "missing_date")

    def test_invalid_date(self):
        issues = self.check("2026-02-31")
        self.assertEqual(issues[0].code, "invalid_date")

    def test_past_date(self):
        issues = self.check("2026-11-15")
        self.assertEqual(issues[0].code, "past_date")

    def test_beyond_booking_window(self):
        issues = self.check("2026-12-01")
        self.assertEqual(
            issues[0].code,
            "outside_booking_window"
        )


if __name__ == "__main__":
    unittest.main()
