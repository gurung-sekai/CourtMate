"""Verify the researcher-only booking fixtures (not usability results)."""
import unittest
from datetime import datetime, timezone
from engine.booking_service import COURTS_BY_SPORT
from evaluation.launch_usability import prepare


class UsabilitySetupTests(unittest.TestCase):
    def setUp(self):
        self.clock = lambda: datetime(2026, 11, 26, 12, tzinfo=timezone.utc)
        self.day = '2026-11-27'

    def test_task_2_blocks_all_tennis_courts(self):
        service = prepare(2, self.clock)
        self.assertEqual(service.find_available('tennis', self.day, '19:00', 60), ())
        self.assertTrue(service.suggest_alternative_times('tennis', self.day, '19:00', 60))

    def test_tasks_1_and_3_have_fresh_inventory(self):
        prepare(2, self.clock)
        for task in (1, 3):
            with self.subTest(task=task):
                service = prepare(task, self.clock)
                self.assertEqual(service.find_available('tennis', self.day, '19:00', 60),
                                 COURTS_BY_SPORT['tennis'])

    def test_task_2_leaves_other_times_and_sports_available(self):
        service = prepare(2, self.clock)
        self.assertEqual(service.find_available('tennis', self.day, '18:00', 60),
                         COURTS_BY_SPORT['tennis'])
        self.assertEqual(service.find_available('badminton', self.day, '19:00', 60),
                         COURTS_BY_SPORT['badminton'])


if __name__ == '__main__':
    unittest.main()
