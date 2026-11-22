
"""Tests for CourtMate's booking start-time validation."""

import unittest
from datetime import date, datetime, timezone
from datetime import timezone

from engine.booking_validator import (
    BookingPolicy,
    validate_start_time,
)


class TestBookingTimes(unittest.TestCase):

    def setUp(self):
        self.now = datetime(
            2026, 11, 16, 14, 0,
            tzinfo=timezone.utc
        )

        self.policy = BookingPolicy(
            allowed_sports=frozenset({
                "badminton",
                "tennis"
            }),
            max_advance_days=14
        )

    def check(self, value, booking_date=None):
        if booking_date is None:
            booking_date = date(2026, 11, 17)

        return validate_start_time(
            value,
            booking_date=booking_date,
            now=self.now,
            policy=self.policy
        )

    def test_valid_start_time(self):
        """A normal time during opening hours is valid."""
        self.assertEqual(self.check("18:00"), ())

    def test_opening_time_allowed(self):
        """Bookings may start exactly at opening time."""
        self.assertEqual(self.check("08:00"), ())

    def test_future_time_today(self):
        """A later time today can still be booked."""
        issues = self.check(
            "16:00",
            booking_date=date(2026, 11, 16)
        )
        self.assertEqual(issues, ())

    def test_missing_time(self):
        """A booking must contain a start time."""
        issues = self.check(None)

        self.assertEqual(
            issues[0].code,
            "missing_start_time"
        )

    def test_invalid_time(self):
        """Impossible clock times must be rejected."""
        issues = self.check("25:00")

        self.assertEqual(
            issues[0].code,
            "invalid_start_time"
        )

    def test_before_opening(self):
        """Bookings cannot start before opening."""
        issues = self.check("07:30")

        self.assertEqual(
            issues[0].code,
            "outside_opening_hours"
        )

    def test_on_the_hour_required(self):
        for clock in ("07:30", "07:45"):
            with self.subTest(clock=clock):
                self.assertEqual(self.check(clock)[0].code, "outside_opening_hours")
        for clock in ("08:30", "18:15", "19:30", "21:30"):
            with self.subTest(clock=clock):
                issue = self.check(clock)[0]
                self.assertEqual(issue.code, "not_on_the_hour")
                self.assertIn("on the hour", issue.message)

    def test_at_closing_time(self):
        """Bookings cannot start when the centre closes."""
        issues = self.check("22:00")

        self.assertEqual(
            issues[0].code,
            "outside_opening_hours"
        )

    def test_clock_converts_utc_to_local_time(self):
        """A UTC clock must be converted before comparing UK same-day times."""
        from datetime import time

        # November: 15:00 UTC is 15:00 in the UK.
        utc_now = datetime(2026, 11, 16, 15, 0, tzinfo=timezone.utc)
        issues = validate_start_time(
            "14:30",
            booking_date=date(2026, 11, 16),
            now=utc_now,
            policy=self.policy,
        )
        self.assertEqual(issues[0].code, "past_start_time")

        # In July the UK is one hour ahead of UTC.
        summer_now = datetime(2026, 7, 1, 13, 30, tzinfo=timezone.utc)
        issues = validate_start_time(
            "14:00",
            booking_date=date(2026, 7, 1),
            now=summer_now,
            policy=self.policy,
        )
        self.assertEqual(issues[0].code, "past_start_time")

    def test_clock_must_be_timezone_aware(self):
        """Reject naive datetimes instead of silently assuming a zone."""
        with self.assertRaises(ValueError):
            validate_start_time(
                "18:00", booking_date=date(2026, 11, 17),
                now=datetime(2026, 11, 16, 14, 0),
                policy=self.policy,
            )

    def test_past_time_today(self):
        """A same-day booking cannot start in the past."""
        issues = self.check(
            "13:00",
            booking_date=date(2026, 11, 16)
        )

        self.assertEqual(
            issues[0].code,
            "past_start_time"
        )


if __name__ == "__main__":
    unittest.main()
