"""Regression tests for UK civil time without tzdata."""
import unittest
from datetime import datetime, timedelta, timezone

from engine.uk_clock import to_uk_time


class TestUKClock(unittest.TestCase):
    def test_winter_and_summer(self):
        winter = to_uk_time(datetime(2026, 11, 16, 14, tzinfo=timezone.utc))
        summer = to_uk_time(datetime(2026, 7, 1, 14, tzinfo=timezone.utc))
        self.assertEqual(winter.hour, 14)
        self.assertEqual(summer.hour, 15)
        self.assertEqual(summer.utcoffset(), timedelta(hours=1))

    def test_bst_transition(self):
        before = to_uk_time(datetime(2026, 3, 29, 0, 59, tzinfo=timezone.utc))
        after = to_uk_time(datetime(2026, 3, 29, 1, tzinfo=timezone.utc))
        self.assertEqual((before.hour, before.minute), (0, 59))
        self.assertEqual((after.hour, after.minute), (2, 0))
        before_end = to_uk_time(datetime(2026, 10, 25, 0, 59, tzinfo=timezone.utc))
        after_end = to_uk_time(datetime(2026, 10, 25, 1, tzinfo=timezone.utc))
        self.assertEqual((before_end.hour, before_end.minute), (1, 59))
        self.assertEqual((after_end.hour, after_end.minute), (1, 0))

    def test_naive_time_rejected(self):
        with self.assertRaises(ValueError):
            to_uk_time(datetime(2026, 11, 16, 14))
