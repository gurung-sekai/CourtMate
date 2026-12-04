"""Regression tests for draft corrections, cancellation, conflicts and recall."""

import unittest
from datetime import datetime, timezone
from pathlib import Path

from engine.booking_service import BookingService
from engine.dialogue_manager import DialogueManager
from engine.matcher_factory import build_matcher
from engine.qa_retriever import QARetriever
from engine.session import BookingFrame, DialoguePhase

# Monday 16 Nov 2026, so "tomorrow" is 2026-11-17.
NOW = datetime(2026, 11, 16, 14, 0, tzinfo=timezone.utc)
TOMORROW = "2026-11-17"


class DraftTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.qa = QARetriever(root / "data" / "COMP3074-CW1-Dataset.csv")
        cls.matcher = build_matcher(root, cls.qa)

    def setUp(self):
        self.service = BookingService(clock=lambda: NOW)
        self.bot = DialogueManager(
            self.matcher, self.qa, clock=lambda: NOW, booking_service=self.service,
        )
        self.bot.process("my name is Alex")

    def draft(self, text="Book tennis tomorrow at 6pm for 1 hour"):
        turn = self.bot.process(text)
        self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)
        return turn

    def bookings(self):
        return self.service.list_bookings("Alex")

    def slots(self):
        return self.bot.session.frame.slots


class CorrectionKeepsValidDetailsTests(DraftTestCase):
    """An invalid or unclear change must not delete a valid detail."""

    def test_invalid_date_change_keeps_old_date(self):
        self.draft()
        turn = self.bot.process("change the date to the 20th of December")
        self.assertIn("14 days", turn.response)
        self.assertIn("kept the date", turn.response)
        self.assertEqual(self.slots()["date"], TOMORROW)
        self.assertEqual(self.bot.session.required_repair, "date")

    def test_yes_cannot_confirm_an_unresolved_change(self):
        self.draft()
        self.bot.process("change the date to the 20th of December")
        turn = self.bot.process("yes")
        self.assertIn("haven't booked", turn.response)
        self.assertEqual(self.bookings(), ())

    def test_keep_it_returns_to_confirmation(self):
        self.draft()
        self.bot.process("change the date to the 20th of December")
        turn = self.bot.process("keep it")
        self.assertIn("Reply 'yes' to book", turn.response)
        self.assertEqual(self.bot.process("yes").action, "confirm_booking")
        self.assertEqual(self.bookings()[0].date, TOMORROW)

    def test_ambiguous_time_change_keeps_old_time_until_answered(self):
        self.draft()
        turn = self.bot.process("make it 8")
        self.assertIn("8am", turn.response)
        self.assertIn("8pm", turn.response)
        self.assertEqual(self.slots()["start_time"], "18:00")
        self.bot.process("yes")
        self.assertEqual(self.bookings(), ())
        self.bot.process("8pm")
        self.assertEqual(self.bot.process("yes").action, "confirm_booking")
        self.assertEqual(self.bookings()[0].start_time, "20:00")

    def test_valid_part_of_a_mixed_change_is_applied(self):
        self.draft()
        self.bot.process("make it badminton on the 20th of December")
        self.assertEqual(self.slots()["sport"], "badminton")
        self.assertEqual(self.slots()["date"], TOMORROW)
        self.assertEqual(self.bot.session.required_repair, "date")

    def test_old_value_is_not_restored_if_it_breaks_the_draft(self):
        # A 9pm start cannot last 2 hours; keep the valid 6pm + 2 hours draft.
        self.draft("Book tennis tomorrow at 6pm for 2 hours")
        self.bot.process("change it to 9pm")
        self.assertEqual(self.slots()["start_time"], "18:00")
        self.assertEqual(self.slots()["duration"], 120)
        self.assertEqual(self.bot.session.required_repair, "start_time")

    def test_invalid_change_while_collecting_keeps_old_date(self):
        self.bot.process("Book tennis tomorrow")
        self.bot.process("actually the 20th of December")
        self.assertEqual(self.slots()["date"], TOMORROW)
        self.assertEqual(self.bot.session.required_repair, "date")


class DraftCancellationTests(DraftTestCase):
    """Plain stop words end a draft but never a confirmed booking."""

    def test_stop_words_discard_an_unfinished_draft(self):
        for word in ("cancel", "stop", "forget it", "Cancel."):
            with self.subTest(word=word):
                self.bot.process("Book tennis tomorrow")
                turn = self.bot.process(word)
                self.assertEqual(turn.action, "abandon_booking")
                self.assertIsNone(self.bot.session.frame)
                self.assertEqual(self.bot.session.phase, DialoguePhase.IDLE)

    def test_finished_draft_asks_before_discarding(self):
        self.draft()
        turn = self.bot.process("cancel")
        self.assertEqual(turn.action, "clarify_discard")
        self.assertIsNotNone(self.bot.session.frame)
        turn = self.bot.process("yes")
        self.assertEqual(turn.action, "abandon_booking")
        self.assertIsNone(self.bot.session.frame)
        self.assertEqual(self.bookings(), ())

    def test_no_keeps_the_draft_and_its_confirmation(self):
        self.draft()
        self.bot.process("stop")
        turn = self.bot.process("no")
        self.assertEqual(turn.action, "keep_draft")
        self.assertIn("Reply 'yes' to book", turn.response)
        self.assertEqual(self.bot.process("yes").action, "confirm_booking")

    def test_unclear_reply_to_discard_question_changes_nothing(self):
        self.draft()
        self.bot.process("cancel")
        turn = self.bot.process("hmm")
        self.assertEqual(turn.action, "reprompt")
        self.assertIsNotNone(self.bot.session.frame)
        self.assertEqual(self.bookings(), ())

    def test_cancel_never_removes_a_confirmed_booking(self):
        self.draft()
        self.bot.process("yes")
        turn = self.bot.process("cancel")
        self.assertIn("confirmed bookings are unchanged", turn.response)
        self.assertEqual(len(self.bookings()), 1)

    def test_cancel_my_booking_still_asks_which_task(self):
        self.draft()
        turn = self.bot.process("cancel my booking")
        self.assertEqual(turn.action, "clarify_task_switch")


class EarlyConflictTests(DraftTestCase):
    """Conflicts are found before 'yes', and checked again on 'yes'."""

    def occupy_all_tennis_courts(self):
        frame = BookingFrame(slots={
            "sport": "tennis", "date": TOMORROW, "start_time": "18:00", "duration": 60,
        })
        for owner in ("Beth", "Chris"):
            self.assertTrue(self.service.create_booking(owner, frame).success)

    def test_own_overlap_is_reported_before_confirmation(self):
        self.draft()
        self.bot.process("yes")
        turn = self.bot.process("Book tennis tomorrow at 6pm for 1 hour")
        self.assertEqual(turn.action, "booking_unavailable")
        self.assertIn("overlaps", turn.response)
        self.assertIn("1. 7pm", turn.response)

    def test_full_courts_are_reported_before_confirmation(self):
        self.occupy_all_tennis_courts()
        turn = self.bot.process("Book tennis tomorrow at 6pm for 1 hour")
        self.assertEqual(turn.action, "booking_unavailable")
        self.assertIn("All courts", turn.response)

    def test_yes_after_warning_still_books_nothing(self):
        self.occupy_all_tennis_courts()
        self.bot.process("Book tennis tomorrow at 6pm for 1 hour")
        turn = self.bot.process("yes")
        self.assertEqual(turn.action, "booking_unavailable")
        self.assertEqual(self.bookings(), ())

    def test_offered_time_can_be_chosen_and_confirmed(self):
        self.occupy_all_tennis_courts()
        self.bot.process("Book tennis tomorrow at 6pm for 1 hour")
        self.bot.process("first")
        self.assertEqual(self.bot.process("yes").action, "confirm_booking")
        self.assertEqual(self.bookings()[0].start_time, "19:00")

    def test_correction_into_a_full_slot_is_reported(self):
        self.occupy_all_tennis_courts()
        self.draft("Book tennis tomorrow at 5pm for 1 hour")
        turn = self.bot.process("make it 6pm")
        self.assertIn("All courts", turn.response)

    def test_free_draft_is_unchanged(self):
        turn = self.draft()
        self.assertIn("Reply 'yes' to book", turn.response)


class DraftStatusTests(DraftTestCase):
    """Users can ask what the draft holds without changing it."""

    def test_partial_draft_lists_missing_details(self):
        self.bot.process("Book tennis tomorrow")
        turn = self.bot.process("What have I got so far?")
        self.assertEqual(turn.action, "draft_status")
        self.assertIn("tennis", turn.response)
        self.assertIn("start time and duration", turn.response)
        self.assertEqual(self.bot.session.pending_question.expected, "start_time")

    def test_finished_draft_can_still_be_confirmed(self):
        self.draft()
        turn = self.bot.process("what's my draft")
        self.assertIn("tennis on", turn.response)
        self.assertIn("No booking has been made", turn.response)
        self.assertEqual(self.bot.process("yes").action, "confirm_booking")

    def test_pending_change_is_mentioned(self):
        self.draft()
        self.bot.process("make it 8")
        turn = self.bot.process("what did I ask for")
        self.assertIn("change the start time", turn.response)
        self.assertIn("keep it", turn.response)

    def test_no_draft(self):
        turn = self.bot.process("what have I got so far")
        self.assertIn("don't have a booking draft", turn.response)

    def test_view_bookings_is_not_captured(self):
        self.draft()
        self.bot.process("yes")
        turn = self.bot.process("show my bookings")
        self.assertIn("CM0001", turn.response)


if __name__ == "__main__":
    unittest.main()
