"""Phase 4.4B: in-memory booking service and safety checks."""

import unittest
from pathlib import Path
from datetime import datetime, timezone

from engine.booking_dialogue import BOOKING_POLICY
from engine.booking_service import BookingService
from engine.booking_validator import validate_complete_booking
from engine.session import BookingFrame

NOW = datetime(2026, 11, 16, 14, tzinfo=timezone.utc)


def draft(
    sport="badminton",
    day="2026-11-17",
    start="18:00",
    duration=60,
):
    return BookingFrame(slots={
        "sport": sport, "date": day,
        "start_time": start, "duration": duration,
    })


class TestBookingService(unittest.TestCase):
    def setUp(self):
        self.service = BookingService(clock=lambda: NOW)

    def test_court_inventory_is_available_without_writing(self):
        available = self.service.find_available(
            "badminton", "2026-11-17", "18:00", 60
        )
        self.assertEqual(available, ("B1", "B2"))
        self.assertEqual(self.service.list_bookings("Alex"), ())

    def test_create_assigns_first_court_and_reference(self):
        result = self.service.create_booking("Alex", draft())
        self.assertTrue(result.success)
        self.assertEqual(result.status, "created")
        self.assertEqual(result.booking.booking_id, "CM0001")
        self.assertEqual(result.booking.court_id, "B1")
        self.assertEqual(self.service.list_bookings("Alex"), (result.booking,))
        self.assertIn("B1", result.message)
        self.assertIn("CM0001", result.message)

    def test_second_owner_gets_second_court(self):
        first = self.service.create_booking("Alex", draft())
        second = self.service.create_booking("Beth", draft())
        self.assertEqual(first.booking.court_id, "B1")
        self.assertEqual(second.booking.court_id, "B2")
        self.assertEqual(second.booking.booking_id, "CM0002")
        self.assertEqual(self.service.find_available(
            "badminton", "2026-11-17", "18:00", 60
        ), ())

    def test_third_simultaneous_booking_fails_without_writing(self):
        self.service.create_booking("Alex", draft())
        self.service.create_booking("Beth", draft())
        result = self.service.create_booking("Charlie", draft())
        self.assertFalse(result.success)
        self.assertEqual(result.status, "unavailable")
        self.assertIn("another time", result.message)
        self.assertEqual(self.service.list_bookings("Charlie"), ())

    def test_overlapping_two_hour_booking_blocks_shared_hour(self):
        self.service.create_booking("Alex", draft(start="18:00", duration=120))
        self.service.create_booking("Beth", draft(start="19:00"))
        result = self.service.create_booking("Chris", draft(start="19:00"))
        self.assertEqual(result.status, "unavailable")

    def test_adjacent_reservations_do_not_overlap(self):
        self.service.create_booking("Alex", draft(start="18:00", duration=60))
        result = self.service.create_booking("Alex", draft(start="19:00"))
        self.assertTrue(result.success)
        self.assertEqual(result.booking.court_id, "B1")

    def test_owner_cannot_double_book_even_different_sports(self):
        self.service.create_booking("Alex", draft("badminton", duration=120))
        blocked = self.service.create_booking("alex", draft("tennis", start="19:00"))
        self.assertEqual(blocked.status, "owner_overlap")
        self.assertEqual(self.service.list_bookings("Alex")[0].court_id, "B1")
        self.assertEqual(len(self.service.list_bookings("Alex")), 1)
        self.assertEqual(self.service.find_available(
            "tennis", "2026-11-17", "19:00", 60, owner="Alex"
        ), ())
        self.assertEqual(self.service.find_available(
            "tennis", "2026-11-17", "19:00", 60
        ), ("T1", "T2"))

    def test_other_sport_has_independent_inventory(self):
        self.service.create_booking("Alex", draft())
        self.service.create_booking("Beth", draft())
        result = self.service.create_booking("Chris", draft("tennis"))
        self.assertTrue(result.success)
        self.assertEqual(result.booking.court_id, "T1")

    def test_different_days_do_not_conflict(self):
        self.service.create_booking("Alex", draft())
        result = self.service.create_booking("Alex", draft(day="2026-11-18"))
        self.assertTrue(result.success)

    def test_invalid_requests_do_not_create_records(self):
        cases = (
            draft("squash"),
            draft(day="2026-11-15"),
            draft(day="2026-12-05"),
            draft(start="23:00"),
            draft(start="18:30"),
            draft(start="21:00", duration=120),
            draft(duration=90),
            draft(start=None),
            draft(day=None),
            draft(duration=None),
            draft(sport=None),
            draft(day="nonsense"),
            draft(start="not-a-time"),
        )
        for frame in cases:
            with self.subTest(slots=frame.slots):
                result = self.service.create_booking("Alex", frame)
                self.assertEqual(result.status, "invalid")
                self.assertTrue(result.issues)
        self.assertEqual(self.service.list_bookings("Alex"), ())
        self.assertEqual(self.service.create_booking(
            "Alex", draft()
        ).booking.booking_id, "CM0001")

    def test_invalid_owner_does_not_create_records(self):
        for owner in ("", "   ", None):
            with self.subTest(owner=owner):
                result = self.service.create_booking(owner, draft())
                self.assertEqual(result.status, "identity_required")
        self.assertEqual(self.service.find_available(
            "badminton", "2026-11-17", "18:00", 60, owner=""
        ), ())

    def test_mutating_draft_does_not_change_saved_reservation(self):
        frame = draft()
        result = self.service.create_booking("Alex", frame)
        frame.slots["start_time"] = "20:00"
        frame.slots["sport"] = "tennis"
        self.assertEqual(result.booking.start_time, "18:00")
        self.assertEqual(result.booking.sport, "badminton")

    def test_records_do_not_leak_between_owners(self):
        self.service.create_booking("Alex", draft())
        self.assertEqual(len(self.service.list_bookings(" Alex ")), 1)
        self.assertEqual(self.service.list_bookings("Beth"), ())

    def test_separate_services_do_not_share_reservations(self):
        self.service.create_booking("Alex", draft())
        fresh = BookingService(clock=lambda: NOW)
        self.assertEqual(fresh.list_bookings("Alex"), ())
        self.assertEqual(fresh.find_available(
            "badminton", "2026-11-17", "18:00", 60
        ), ("B1", "B2"))

    def test_find_available_rejects_invalid_details(self):
        self.assertEqual(self.service.find_available(
            "badminton", "2026-11-17", "21:00", 120
        ), ())
        self.assertEqual(self.service.find_available(
            "football", "2026-11-17", "18:00", 60
        ), ())

    def test_service_uses_same_policy_as_dialogue(self):
        self.assertIs(self.service.policy, BOOKING_POLICY)

    def test_complete_validator_checks_every_slot(self):
        frame = draft(sport=None, day=None, start=None, duration=None)
        issues = validate_complete_booking(frame, policy=BOOKING_POLICY, now=NOW)
        self.assertEqual({issue.code for issue in issues}, {
            "missing_sport", "missing_date",
            "missing_start_time", "missing_duration",
        })

    def test_complete_validator_accepts_valid_draft(self):
        self.assertEqual(validate_complete_booking(
            draft(), policy=BOOKING_POLICY, now=NOW,
        ), ())

    def test_complete_validator_rejects_naive_clock(self):
        with self.assertRaises(ValueError):
            validate_complete_booking(
                draft(), policy=BOOKING_POLICY, now=datetime(2026, 11, 16),
            )

    def test_chatbot_confirmation_uses_injected_service(self):
        # A shared service lets tests observe a real reservation written
        # through the dialogue manager, rather than through a direct call.
        from engine.dialogue_manager import DialogueManager
        from engine.matcher_factory import build_matcher
        from engine.qa_retriever import QARetriever

        root = Path(__file__).resolve().parents[1]
        qa = QARetriever(root / "data" / "COMP3074-CW1-Dataset.csv")
        matcher = build_matcher(root, qa)
        bot = DialogueManager(
            matcher, qa, clock=lambda: NOW, booking_service=self.service
        )
        bot.process("my name is Alex")
        bot.process("Book badminton tomorrow at 6pm for an hour")
        answer = bot.process("yes")
        self.assertEqual(answer.action, "confirm_booking")
        self.assertEqual(len(self.service.list_bookings("Alex")), 1)


    def test_alternative_times_offer_nearest_free_hours(self):
        self.service.create_booking("Alex", draft())
        self.service.create_booking("Beth", draft())
        offered = self.service.suggest_alternative_times(
            "badminton", "2026-11-17", "18:00", 60, owner="Chris"
        )
        self.assertEqual(offered, ("19:00", "17:00", "20:00"))
        self.assertEqual(self.service.list_bookings("Chris"), ())

    def test_alternative_times_avoid_owner_overlaps(self):
        self.service.create_booking("Alex", draft(duration=120))
        offered = self.service.suggest_alternative_times(
            "tennis", "2026-11-17", "19:00", 60, owner="Alex"
        )
        self.assertNotIn("18:00", offered)
        self.assertNotIn("19:00", offered)
        self.assertIn("20:00", offered)
        self.assertEqual(len(self.service.list_bookings("Alex")), 1)

    def test_alternatives_for_late_booking_include_earlier_hours(self):
        self.service.create_booking("Alex", draft(start="21:00"))
        self.service.create_booking("Beth", draft(start="21:00"))
        offered = self.service.suggest_alternative_times(
            "badminton", "2026-11-17", "21:00", 60, owner="Chris"
        )
        self.assertEqual(offered, ("20:00", "19:00", "18:00"))

    def test_alternatives_respect_two_hour_closing_time(self):
        self.service.create_booking("Alex", draft(start="20:00", duration=120))
        self.service.create_booking("Beth", draft(start="20:00", duration=120))
        offered = self.service.suggest_alternative_times(
            "badminton", "2026-11-17", "20:00", 120, owner="Chris"
        )
        self.assertNotIn("21:00", offered)
        # 19:00 would overlap the 20:00 booking, so 18:00 is nearest.
        self.assertEqual(offered[0], "18:00")

    def test_no_alternatives_when_both_courts_are_full_all_day(self):
        for hour in range(8, 22, 2):
            for name in ("Alex", "Beth"):
                result = self.service.create_booking(
                    f"{name}{hour}",
                    draft(start=f"{hour:02d}:00", duration=120),
                )
                self.assertTrue(result.success)

        offered = self.service.suggest_alternative_times(
            "badminton", "2026-11-17", "18:00", 60, owner="Chris"
        )
        self.assertEqual(offered, ())

    def test_alternative_request_is_read_only_and_validated(self):
        before = self.service.list_bookings("Alex")
        self.assertEqual(self.service.suggest_alternative_times(
            "badminton", "2026-11-15", "18:00", 60, owner="Alex"
        ), ())
        self.assertEqual(self.service.suggest_alternative_times(
            "badminton", "2026-11-17", "22:00", 60, owner="Alex"
        ), ())
        self.assertEqual(self.service.suggest_alternative_times(
            "badminton", "2026-11-17", "18:00", 60, owner=""
        ), ())
        self.assertEqual(self.service.list_bookings("Alex"), before)


if __name__ == "__main__":
    unittest.main()
