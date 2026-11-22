"""Duration policy and closing-time safety tests."""
import unittest
from engine.booking_validator import BookingPolicy, validate_duration


class DurationTests(unittest.TestCase):
    def setUp(self):
        self.policy = BookingPolicy(allowed_sports=frozenset({"badminton", "tennis"}))

    def check(self, duration, start="18:00"):
        return validate_duration(duration, start_time=start, policy=self.policy)

    def test_allowed_lengths(self):
        for minutes in (60, 120):
            with self.subTest(minutes=minutes):
                self.assertEqual(self.check(minutes), ())

    def test_disallowed_lengths(self):
        for minutes in (30, 90, 150, 180):
            with self.subTest(minutes=minutes):
                self.assertEqual(self.check(minutes)[0].code, "unsupported_duration")

    def test_bad_duration(self):
        self.assertEqual(self.check(None)[0].code, "missing_duration")
        self.assertEqual(self.check("60")[0].code, "invalid_duration")
        self.assertEqual(self.check(True)[0].code, "invalid_duration")

    def test_at_closing_and_over_closing(self):
        self.assertEqual(self.check(60, "21:00"), ())
        self.assertEqual(self.check(120, "20:00"), ())
        issue = self.check(60, "21:30")[0]
        self.assertEqual(issue.code, "booking_exceeds_closing")
        self.assertEqual(issue.field, "start_time")
        self.assertIn("21:00", issue.message)
        self.assertEqual(self.check(120, "20:30")[0].code, "booking_exceeds_closing")
