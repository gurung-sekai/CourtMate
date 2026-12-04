"""Test clear booking approval using a fixed clock and temporary bookings."""

import unittest
from datetime import datetime, timezone
from pathlib import Path

from engine.booking_service import BookingService
from engine.dialogue_manager import DialogueManager
from engine.matcher_factory import build_matcher
from engine.qa_retriever import QARetriever
from engine.session import DialoguePhase

NOW = datetime(2026, 11, 16, 14, 0, tzinfo=timezone.utc)


class TestBookingConfirmation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.qa = QARetriever(root / "data" / "COMP3074-CW1-Dataset.csv")
        cls.matcher = build_matcher(root, cls.qa)

    def setUp(self):
        self.service = BookingService(clock=lambda: NOW)
        self.bot = DialogueManager(
            self.matcher, self.qa,
            clock=lambda: NOW,
            booking_service=self.service,
        )

    def start(self, *, owner="Alex", sport="badminton",
              time="6pm", duration="an hour"):
        if owner is not None:
            self.bot.process(f"my name is {owner}")
        return self.bot.process(
            f"Book {sport} tomorrow at {time} for {duration}"
        )

    def test_draft_is_only_a_proposal(self):
        turn = self.start()
        self.assertIn("No reservation has been made", turn.response)
        self.assertIn("Reply 'yes'", turn.response)
        self.assertEqual(self.service.list_bookings("Alex"), ())
        self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)

    def test_yes_creates_single_reservation_and_clears_pending_state(self):
        self.start()
        response = self.bot.process("yes")
        self.assertEqual(response.action, "confirm_booking")
        self.assertIn("CM0001", response.response)
        self.assertIn("B1", response.response)
        self.assertEqual(len(self.service.list_bookings("Alex")), 1)
        self.assertIsNone(self.bot.session.frame)
        self.assertIsNone(self.bot.session.pending_question)
        self.assertEqual(self.bot.session.phase, DialoguePhase.IDLE)

        self.assertNotEqual(self.bot.process("yes").action, "confirm_booking")
        self.assertEqual(len(self.service.list_bookings("Alex")), 1)

    def test_name_given_after_draft_does_not_confirm_by_itself(self):
        self.start(owner=None)
        self.assertEqual(self.bot.process("yes").action, "name_required")
        self.assertIsNotNone(self.bot.session.frame)
        answer = self.bot.process("my name is Alex")
        self.assertEqual(answer.action, "set_name")
        self.assertEqual(self.service.list_bookings("Alex"), ())
        self.assertIn("Reply 'yes'", answer.response)
        self.assertEqual(self.bot.process("yes").action, "confirm_booking")
        self.assertEqual(len(self.service.list_bookings("Alex")), 1)

    def test_plain_no_asks_about_changes_without_writing(self):
        self.start()
        frame = self.bot.session.frame
        result = self.bot.process("no")
        self.assertEqual(result.action, "reprompt")
        self.assertIs(self.bot.session.frame, frame)
        self.assertIn("change", result.response)
        self.assertEqual(self.service.list_bookings("Alex"), ())
        self.assertEqual(self.bot.process("discard draft").action, "abandon_booking")
        self.assertIsNone(self.bot.session.frame)

    def test_reset_and_exit_cannot_confirm(self):
        for command in ("start over", "exit"):
            with self.subTest(command=command):
                self.setUp()
                self.start()
                self.bot.process(command)
                self.bot.process("yes")
                self.assertEqual(self.service.list_bookings("Alex"), ())

    def test_conditional_yes_edits_draft_instead_of_booking(self):
        self.start()
        turn = self.bot.process("yes but 8pm")
        self.assertNotEqual(turn.action, "confirm_booking")
        self.assertEqual(self.bot.session.frame.slots["start_time"], "20:00")
        self.assertEqual(self.service.list_bookings("Alex"), ())
        self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)
        confirmed = self.bot.process("yes")
        self.assertEqual(confirmed.action, "confirm_booking")
        self.assertEqual(self.service.list_bookings("Alex")[0].start_time, "20:00")

    def test_ambiguous_time_correction_cannot_commit_stale_time(self):
        self.start()
        turn = self.bot.process("at 8")
        # The old time stays in the draft but cannot be confirmed yet.
        self.assertEqual(self.bot.session.frame.slots["start_time"], "18:00")
        self.assertEqual(self.bot.session.required_repair, "start_time")
        self.assertEqual(self.bot.session.phase, DialoguePhase.COLLECTING)
        self.assertEqual(self.service.list_bookings("Alex"), ())
        self.bot.process("yes")
        self.assertEqual(self.service.list_bookings("Alex"), ())

    def test_yes_please_is_explicit_confirmation(self):
        self.start()
        turn = self.bot.process("yes please")
        self.assertEqual(turn.action, "confirm_booking")
        self.assertEqual(len(self.service.list_bookings("Alex")), 1)

    def test_booked_courts_are_rechecked_at_confirmation(self):
        # Another user occupies all courts after the draft is assembled.
        self.start()
        self.service.create_booking(
            "Beth",
            self.bot.session.frame,
        )
        self.service.create_booking(
            "Chris",
            self.bot.session.frame,
        )
        turn = self.bot.process("yes")
        self.assertEqual(turn.action, "booking_unavailable")
        self.assertIn("another time", turn.response)
        self.assertEqual(self.service.list_bookings("Alex"), ())
        self.assertIsNotNone(self.bot.session.frame)
        self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)

        # A revised time can still be explicitly confirmed.
        self.bot.process("make it 8pm")
        result = self.bot.process("yes")
        self.assertEqual(result.action, "confirm_booking")
        self.assertEqual(self.service.list_bookings("Alex")[0].start_time, "20:00")

    def test_existing_owner_booking_blocks_second_overlap(self):
        self.start()
        self.bot.process("yes")
        self.start(sport="tennis")
        failed = self.bot.process("yes")
        self.assertEqual(failed.action, "booking_unavailable")
        self.assertIn("already have", failed.response)
        self.assertEqual(len(self.service.list_bookings("Alex")), 1)
        self.assertIsNotNone(self.bot.session.frame)

    def test_expired_start_time_is_rejected_on_confirmation(self):
        mutable_now = [NOW]
        service = BookingService(clock=lambda: mutable_now[0])
        bot = DialogueManager(
            self.matcher, self.qa,
            clock=lambda: mutable_now[0],
            booking_service=service,
        )
        bot.process("my name is Alex")
        bot.process("Book badminton today at 6pm for an hour")
        self.assertEqual(bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)
        mutable_now[0] = datetime(2026, 11, 16, 18, 10, tzinfo=timezone.utc)
        turn = bot.process("yes")
        self.assertEqual(turn.action, "booking_invalid")
        self.assertIn("already passed", turn.response)
        self.assertIsNone(bot.session.frame.slots["start_time"])
        self.assertEqual(bot.session.pending_question.expected, "start_time")
        self.assertEqual(service.list_bookings("Alex"), ())

    def test_no_confirmation_without_a_ready_draft(self):
        self.bot.process("my name is Alex")
        self.bot.process("Book badminton")
        self.bot.process("yes")
        self.assertEqual(self.service.list_bookings("Alex"), ())

    def test_cancellation_clarification_does_not_book(self):
        self.start()
        switch = self.bot.process("actually I want to cancel my booking")
        self.assertEqual(switch.action, "clarify_task_switch")
        self.bot.process("cancel an existing booking")
        self.assertEqual(self.service.list_bookings("Alex"), ())
        self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)


    def occupy_requested_courts(self):
        """Fill B1 and B2 while leaving other times free."""
        self.start()
        self.service.create_booking("Beth", self.bot.session.frame)
        self.service.create_booking("Chris", self.bot.session.frame)

    def test_unavailable_booking_offers_reachable_choices(self):
        self.occupy_requested_courts()
        turn = self.bot.process("yes")
        self.assertEqual(turn.action, "booking_unavailable")
        self.assertIn("1. 7pm", turn.response)
        self.assertIn("2. 5pm", turn.response)
        self.assertEqual(
            self.bot.session.frame.offered_alternatives,
            ("19:00", "17:00", "20:00"),
        )
        self.assertEqual(self.service.list_bookings("Alex"), ())

    def test_first_alternative_requires_new_confirmation(self):
        self.occupy_requested_courts()
        self.bot.process("yes")
        turn = self.bot.process("first")
        self.assertEqual(turn.action, "select_alternative")
        self.assertEqual(self.bot.session.frame.slots["start_time"], "19:00")
        self.assertEqual(self.bot.session.frame.offered_alternatives, ())
        self.assertIn("Reply 'yes'", turn.response)
        self.assertEqual(self.service.list_bookings("Alex"), ())

        committed = self.bot.process("yes")
        self.assertEqual(committed.action, "confirm_booking")
        self.assertEqual(self.service.list_bookings("Alex")[0].start_time, "19:00")

    def test_second_option_selection_keeps_draft_only(self):
        self.occupy_requested_courts()
        self.bot.process("yes")
        turn = self.bot.process("option 2")
        self.assertEqual(turn.action, "select_alternative")
        self.assertEqual(self.bot.session.frame.slots["start_time"], "17:00")
        self.assertEqual(self.service.list_bookings("Alex"), ())
        self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)

    def test_invalid_alternative_selection_keeps_existing_offer(self):
        self.occupy_requested_courts()
        self.bot.process("yes")
        original = self.bot.session.frame
        turn = self.bot.process("option 9")
        self.assertEqual(turn.action, "reprompt")
        self.assertIn("from 1 to 3", turn.response)
        self.assertIs(self.bot.session.frame, original)
        self.assertEqual(self.bot.session.frame.slots["start_time"], "18:00")
        self.assertEqual(len(self.bot.session.frame.offered_alternatives), 3)
        self.assertEqual(self.service.list_bookings("Alex"), ())

    def test_direct_time_correction_discards_old_alternatives(self):
        self.occupy_requested_courts()
        self.bot.process("yes")
        turn = self.bot.process("make it 8pm")
        self.assertEqual(turn.action, "fill_slot")
        self.assertEqual(self.bot.session.frame.slots["start_time"], "20:00")
        self.assertEqual(self.bot.session.frame.offered_alternatives, ())
        self.assertEqual(self.service.list_bookings("Alex"), ())

    def test_alternative_offer_disappears_after_start_over(self):
        self.occupy_requested_courts()
        self.bot.process("yes")
        self.bot.process("start over")
        self.assertIsNone(self.bot.session.frame)
        self.assertNotEqual(self.bot.process("first").action, "select_alternative")
        self.assertEqual(self.service.list_bookings("Alex"), ())

    def test_no_free_times_prompts_for_new_date(self):
        self.start()
        for hour in range(8, 22, 2):
            for owner in ("Beth", "Chris"):
                self.service.create_booking(
                    f"{owner}{hour}",
                    __import__("engine.session", fromlist=["BookingFrame"]).BookingFrame(
                        slots={
                            "sport": "badminton", "date": "2026-11-17",
                            "start_time": f"{hour:02d}:00", "duration": 120,
                        }
                    ),
                )
        turn = self.bot.process("yes")
        self.assertEqual(turn.action, "booking_unavailable")
        self.assertIn("No other times", turn.response)
        self.assertEqual(self.bot.session.frame.offered_alternatives, ())
        self.assertEqual(self.service.list_bookings("Alex"), ())


if __name__ == "__main__":
    unittest.main()
