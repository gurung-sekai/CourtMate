
"""Test CourtMate's date validation rules."""

import unittest
from datetime import date, datetime, timedelta, timezone

from engine.entity_extractor import extract_dates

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

    def test_validation_window_every_weekday(self):
        monday = date(2026, 11, 16)
        for offset in range(7):
            today = monday + timedelta(days=offset)
            for days in (-1, 0, 14, 15):
                with self.subTest(today=today, days=days):
                    value = (today + timedelta(days=days)).isoformat()
                    issues = validate_date(value, today=today, policy=self.policy)
                    self.assertEqual(not issues, 0 <= days <= 14)

    def test_beyond_booking_window(self):
        issues = self.check("2026-12-01")
        self.assertEqual(
            issues[0].code,
            "outside_booking_window"
        )


class TestWeekdayExtraction(unittest.TestCase):
    """Cover every reference and requested weekday, including relative idioms."""

    def test_all_reference_and_target_weekdays(self):
        monday = date(2026, 11, 16)
        names = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
        for reference in range(7):
            today = monday + timedelta(days=reference)
            now = datetime(today.year, today.month, today.day, 14, tzinfo=timezone.utc)
            for target, name in enumerate(names):
                nearest = today + timedelta(days=(target - reference) % 7)
                previous = today - timedelta(days=(reference - target) % 7 or 7)
                next_week = monday + timedelta(days=7 + target)
                for phrase, expected, status in (
                    (name, nearest, "resolved"),
                    (f"this {name}", nearest, "resolved"),
                    (f"next {name}", next_week, "resolved"),
                    (f"{name} week", nearest + timedelta(days=7), "resolved"),
                    (f"a week on {name}", nearest + timedelta(days=7), "resolved"),
                    (f"last {name}", previous, "invalid"),
                ):
                    with self.subTest(reference=today, phrase=phrase):
                        matches = extract_dates(phrase, now)
                        self.assertEqual(len(matches), 1)
                        self.assertEqual(matches[0].value, expected.isoformat())
                        self.assertEqual(matches[0].status, status)

    def test_relative_idioms_every_weekday(self):
        monday = date(2026, 11, 16)
        for offset in range(7):
            today = monday + timedelta(days=offset)
            now = datetime(today.year, today.month, today.day, 14, tzinfo=timezone.utc)
            for phrase, days in (("today", 0), ("tomorrow", 1),
                                 ("day after tomorrow", 2), ("a week today", 7),
                                 ("a week tomorrow", 8), ("tomorrow week", 8)):
                with self.subTest(reference=today, phrase=phrase):
                    matches = extract_dates(phrase, now)
                    self.assertEqual(len(matches), 1)
                    self.assertEqual(matches[0].value, (today + timedelta(days=days)).isoformat())
                    self.assertEqual(matches[0].status, "resolved")


if __name__ == "__main__":
    unittest.main()
