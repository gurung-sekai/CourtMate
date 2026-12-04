"""Test booking drafts without reserving courts."""

import unittest
from datetime import datetime
from pathlib import Path
from datetime import timezone

from engine.dialogue_manager import DialogueManager
from engine.matcher_factory import build_matcher
from engine.qa_retriever import QARetriever
from engine.session import DialoguePhase

NOW = datetime(2026, 11, 16, 14, 0, tzinfo=timezone.utc)


class TestBookingCollection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.qa = QARetriever(root / "data" / "COMP3074-CW1-Dataset.csv")
        cls.matcher = build_matcher(root, cls.qa)

    def setUp(self):
        self.bot = DialogueManager(self.matcher, self.qa, clock=lambda: NOW)

    def test_past_start_time_never_becomes_ready_draft(self):
        turn = self.bot.process("Book tennis today at 9am for an hour")
        self.assertEqual(self.bot.session.phase, DialoguePhase.COLLECTING)
        self.assertIsNone(self.bot.session.frame.slots["start_time"])
        self.assertEqual(self.bot.session.pending_question.expected, "start_time")
        self.assertIn("already passed", turn.response)

    def test_outside_opening_hours_never_becomes_ready_draft(self):
        turn = self.bot.process("Book tennis tomorrow at 11pm for an hour")
        self.assertEqual(self.bot.session.phase, DialoguePhase.COLLECTING)
        self.assertIsNone(self.bot.session.frame.slots["start_time"])
        self.assertIn("Bookings must finish by closing time", turn.response)

    def test_date_outside_booking_window_reprompts(self):
        turn = self.bot.process("Book tennis 01/12 at 6pm for an hour")
        self.assertEqual(self.bot.session.phase, DialoguePhase.COLLECTING)
        self.assertEqual(self.bot.session.pending_question.expected, "date")
        self.assertIn("14 days", turn.response)

    def test_weekday_request_fills_date(self):
        turn = self.bot.process("Book badminton on Friday at 7pm for an hour")
        self.assertEqual(self.bot.session.frame.slots["date"], "2026-11-20")
        self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)

    def test_hyphen_range_does_not_fill_wrong_start(self):
        turn = self.bot.process("Book tennis tomorrow 6-8pm")
        self.assertIsNone(self.bot.session.frame.slots["start_time"])
        self.assertEqual(self.bot.session.pending_question.expected, "start_time")

    def test_ordinal_month_rollover_integrates_with_dialogue(self):
        turn = self.bot.process("Book tennis on the 2nd at 7pm for an hour")
        # The extractor understands 2 December, but the 14-day policy
        # correctly rejects it rather than retaining an invalid draft.
        self.assertIsNone(self.bot.session.frame.slots["date"])
        self.assertEqual(self.bot.session.pending_question.expected, "date")
        self.assertIn("14 days", turn.response)

    def test_time_range_does_not_fill_wrong_start(self):
        turn = self.bot.process("Book tennis tomorrow from 6 to 8pm")
        self.assertIsNone(self.bot.session.frame.slots["start_time"])
        self.assertEqual(self.bot.session.pending_question.expected, "start_time")

    def test_multiturn_collects_correct_slots(self):
        self.assertEqual(self.bot.process("Book badminton").action, "start_booking")
        self.assertEqual(self.bot.session.pending_question.expected, "date")
        self.assertEqual(self.bot.process("tomorrow").action, "fill_slot")
        self.assertEqual(self.bot.session.frame.slots["date"], "2026-11-17")
        self.assertEqual(self.bot.process("6pm").action, "fill_slot")
        self.assertEqual(self.bot.session.frame.slots["start_time"], "18:00")
        self.assertEqual(self.bot.session.pending_question.expected, "duration")

    def test_complete_request_is_draft_only(self):
        turn = self.bot.process("Book badminton tomorrow at 6pm for an hour")
        self.assertEqual(turn.action, "start_booking")
        self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)
        self.assertEqual(self.bot.session.frame.slots, {
            "sport": "badminton", "date": "2026-11-17",
            "start_time": "18:00", "duration": 60,
        })
        self.assertIn("No reservation has been made", turn.response)

    def test_off_hour_ambiguous_time_is_not_accepted(self):
        self.bot.process("Book badminton")
        self.bot.process("tomorrow")
        turn = self.bot.process("half six")
        self.assertEqual(turn.action, "reprompt")
        self.assertIsNone(self.bot.session.frame.slots["start_time"])
        self.assertEqual(self.bot.session.pending_question.expected, "start_time")
        self.assertIn("on the hour", turn.response)

    def test_sport_correction(self):
        self.bot.process("Book badminton")
        self.bot.process("tomorrow")
        turn = self.bot.process("Actually, tennis instead")
        self.assertEqual(turn.action, "fill_slot")
        self.assertEqual(self.bot.session.frame.slots["sport"], "tennis")

    def test_unsupported_sport_is_not_filled(self):
        self.bot.process("Book a court")
        turn = self.bot.process("table tennis")
        self.assertEqual(turn.action, "reprompt")
        self.assertIsNone(self.bot.session.frame.slots["sport"])

    def test_qa_detour_preserves_pending_slot(self):
        self.bot.process("Book badminton")
        question = self.bot.session.pending_question
        turn = self.bot.process("What are stocks and bonds?")
        self.assertEqual(turn.action, "qa_answer")
        self.assertIs(self.bot.session.pending_question, question)
        self.assertEqual(self.bot.process("tomorrow").action, "fill_slot")

    def test_help_does_not_clear_slot(self):
        self.bot.process("Book badminton")
        self.assertEqual(self.bot.process("help").action, "intent_response")
        self.assertEqual(self.bot.session.pending_question.expected, "date")

    def test_abandonment_preserves_name(self):
        self.bot.process("my name is James")
        self.bot.process("Book badminton")
        turn = self.bot.process("start over")
        self.assertEqual(turn.action, "abandon_booking")
        self.assertIsNone(self.bot.session.frame)
        self.assertIsNone(self.bot.session.pending_question)
        self.assertEqual(self.bot.session.phase, DialoguePhase.IDLE)
        self.assertEqual(self.bot.session.name, "James")

    def test_yes_requires_name_before_confirming_booking(self):
        self.bot.process("Book badminton tomorrow at 6pm for an hour")
        turn = self.bot.process("yes")
        self.assertEqual(turn.action, "name_required")
        self.assertEqual(self.bot.booking_service.list_bookings("Alex"), ())
        self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)
        self.assertIsNotNone(self.bot.session.frame)
        self.assertIn("my name is Alex", turn.response)

    def test_yes_after_name_commits_only_once(self):
        self.bot.process("my name is Alex")
        self.bot.process("Book badminton tomorrow at 6pm for an hour")
        turn = self.bot.process("yes")
        self.assertEqual(turn.action, "confirm_booking")
        self.assertIn("CM0001", turn.response)
        self.assertIsNone(self.bot.session.frame)
        self.assertIsNone(self.bot.session.pending_question)
        self.assertEqual(self.bot.session.phase, DialoguePhase.IDLE)
        self.assertEqual(len(self.bot.booking_service.list_bookings("Alex")), 1)
        self.assertNotEqual(self.bot.process("yes").action, "confirm_booking")
        self.assertEqual(len(self.bot.booking_service.list_bookings("Alex")), 1)

    def test_yes_but_new_time_is_a_correction(self):
        self.bot.process("Book badminton tomorrow at 6pm for an hour")
        turn = self.bot.process("yes but 8pm")
        self.assertEqual(turn.action, "fill_slot")
        self.assertEqual(self.bot.session.frame.slots["start_time"], "20:00")
        self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)
        self.assertIn("No reservation has been made", turn.response)

    def test_at_7_resolves_to_evening(self):
        turn = self.bot.process("Book tennis tomorrow at 7 for an hour")
        self.assertEqual(self.bot.session.frame.slots["start_time"], "19:00")
        self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)

    def test_both_valid_time_readings_request_clarification(self):
        turn = self.bot.process("Book tennis tomorrow at 8 for an hour")
        self.assertIsNone(self.bot.session.frame.slots["start_time"])
        self.assertEqual(self.bot.session.pending_question.expected, "start_time")
        self.assertIn("8pm", turn.response)

    def test_duration_rejected_during_collection(self):
        turn = self.bot.process("Book tennis tomorrow at 6pm for 90 minutes")
        self.assertEqual(self.bot.session.pending_question.expected, "duration")
        self.assertIsNone(self.bot.session.frame.slots["duration"])
        self.assertIn("1 or 2 hours", turn.response)

    def test_booking_must_start_on_the_hour(self):
        for phrase in ("9:30pm", "9.30pm"):
            with self.subTest(phrase=phrase):
                self.bot = DialogueManager(self.matcher, self.qa, clock=lambda: NOW)
                turn = self.bot.process(f"Book tennis tomorrow at {phrase} for an hour")
                self.assertEqual(self.bot.session.pending_question.expected, "start_time")
                self.assertIsNone(self.bot.session.frame.slots["start_time"])
                self.assertIn("on the hour", turn.response)

    def test_booking_must_finish_by_closing(self):
        turn = self.bot.process("Book tennis tomorrow at 9pm for 2 hours")
        self.assertEqual(self.bot.session.pending_question.expected, "start_time")
        self.assertIsNone(self.bot.session.frame.slots["start_time"])
        self.assertIn("8pm", turn.response)

    def test_end_at_closing_is_acceptable(self):
        self.bot.process("Book tennis tomorrow at 9pm for an hour")
        self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)

    def test_shared_unit_duration_choices_cannot_complete_draft(self):
        for phrase in ("1 or 2 hours", "one or two hours"):
            with self.subTest(phrase=phrase):
                self.setUp()
                turn = self.bot.process(
                    f"Book tennis tomorrow at 6pm for {phrase}"
                )
                self.assertEqual(self.bot.session.phase, DialoguePhase.COLLECTING)
                self.assertIsNone(self.bot.session.frame.slots["duration"])
                self.assertEqual(self.bot.session.pending_question.expected, "duration")
                self.assertIn("1 or 2 hours", turn.response)
                self.assertNotIn("I've recorded the following draft", turn.response)

    def test_duration_range_reprompts_not_wrong_value(self):
        turn = self.bot.process("Book tennis tomorrow at 6pm for 2-3 hours")
        self.assertIsNone(self.bot.session.frame.slots["duration"])
        self.assertEqual(self.bot.session.pending_question.expected, "duration")

    def test_explicit_named_month_correction_must_not_use_bare_ordinal(self):
        self.bot.process("Book tennis tomorrow at 6pm for an hour")
        turn = self.bot.process("make it the 20th of December")
        self.assertEqual(self.bot.session.frame.slots["date"], "2026-11-17")
        self.assertEqual(self.bot.session.required_repair, "date")
        self.assertEqual(self.bot.session.pending_question.expected, "date")
        self.assertIn("14 days", turn.response)

    def test_ambiguous_draft_time_correction_clears_stale_time(self):
        self.bot.process("Book tennis tomorrow at 6pm for an hour")
        turn = self.bot.process("make it 8")
        self.assertEqual(self.bot.session.phase, DialoguePhase.COLLECTING)
        self.assertEqual(self.bot.session.frame.slots["start_time"], "18:00")
        self.assertEqual(self.bot.session.required_repair, "start_time")
        self.assertEqual(self.bot.session.pending_question.expected, "start_time")
        self.assertIn("8am", turn.response)
        self.assertIn("8pm", turn.response)

    def test_invalid_draft_duration_correction_clears_stale_duration(self):
        self.bot.process("Book tennis tomorrow at 6pm for an hour")
        turn = self.bot.process("make it an hour or two")
        self.assertEqual(self.bot.session.phase, DialoguePhase.COLLECTING)
        self.assertEqual(self.bot.session.frame.slots["duration"], 60)
        self.assertEqual(self.bot.session.required_repair, "duration")
        self.assertEqual(self.bot.session.pending_question.expected, "duration")
        self.assertIn("1 or 2 hours", turn.response)

    def test_decline_offers_repair_before_discard(self):
        self.bot.process("Book badminton tomorrow at 6pm for an hour")
        frame = self.bot.session.frame
        self.assertEqual(self.bot.process("no").action, "reprompt")
        self.assertIs(self.bot.session.frame, frame)
        self.assertEqual(self.bot.process("discard draft").action, "abandon_booking")
        self.assertIsNone(self.bot.session.frame)

    def test_cancel_request_during_draft_requires_clarification(self):
        # Start an unfinished booking.
        self.bot.process("Book badminton")

        original_draft = self.bot.session.frame

        # The user asks to switch tasks.
        turn = self.bot.process(
            "actually I want to cancel my booking"
        )

        # CourtMate must recognise the task switch.
        self.assertEqual(
            turn.action,
            "clarify_task_switch"
        )

        # It must not silently discard the current draft.
        self.assertIs(
            self.bot.session.frame,
            original_draft
        )

        # The response must distinguish the two possible intentions.
        self.assertIn("cancel", turn.response.lower())
        self.assertIn("draft", turn.response.lower())

    def test_abandon_draft_after_clarification(self):
        self.bot.process("Book badminton")

        self.bot.process(
            "actually I want to cancel my booking"
        )

        turn = self.bot.process("abandon my draft")

        self.assertEqual(turn.action, "abandon_booking")
        self.assertIsNone(self.bot.session.frame)
        self.assertIsNone(self.bot.session.pending_question)
        self.assertEqual(
            self.bot.session.phase,
            DialoguePhase.IDLE
        )


    def test_existing_booking_cancellation_preserves_draft(self):
        self.bot.process("Book badminton")

        original_draft = self.bot.session.frame

        self.bot.process(
            "actually I want to cancel my booking"
        )

        turn = self.bot.process(
            "cancel an existing booking"
        )

        self.assertIs(
            self.bot.session.frame,
            original_draft
        )

        self.assertNotEqual(
            turn.action,
            "clarify_task_switch"
        )

        self.assertIn(
            "not available",
            turn.response.lower()
        )


    def test_ambiguous_time_proposal_clears_old_draft_time(self):
        self.bot.process("Book tennis tomorrow at 6pm for an hour")
        original = self.bot.session.frame.slots["start_time"]
        self.assertEqual(original, "18:00")

        turn = self.bot.process("at 8")

        self.assertEqual(self.bot.session.phase, DialoguePhase.COLLECTING)
        self.assertEqual(self.bot.session.frame.slots["start_time"], original)
        self.assertEqual(self.bot.session.required_repair, "start_time")
        self.assertEqual(self.bot.session.pending_question.expected, "start_time")
        self.assertIn("8am", turn.response)
        self.assertIn("8pm", turn.response)

    def test_cancellation_question_is_not_task_switch(self):
        for draft in (
            "Book badminton",
            "Book badminton tomorrow at 6pm for an hour",
        ):
            with self.subTest(draft=draft):
                self.setUp()
                self.bot.process(draft)
                previous_question = self.bot.session.pending_question
                previous_frame = self.bot.session.frame
                previous_slots = dict(previous_frame.slots)
                turn = self.bot.process("Can I cancel my booking?")

                self.assertEqual(turn.action, "qa_answer")
                self.assertIs(self.bot.session.pending_question, previous_question)
                self.assertIs(self.bot.session.frame, previous_frame)
                self.assertEqual(self.bot.session.frame.slots, previous_slots)
                self.assertIsNone(self.bot.session.suspended_question)
                self.assertIn("not available", turn.response)

    def test_why_cancel_question_without_question_mark(self):
        self.bot.process("Book badminton")
        question = self.bot.session.pending_question
        turn = self.bot.process("How do I cancel my booking")
        self.assertEqual(turn.action, "qa_answer")
        self.assertIs(self.bot.session.pending_question, question)

    def test_negated_cancellation_request_does_not_switch_tasks(self):
        self.bot.process("Book badminton")
        question = self.bot.session.pending_question
        turn = self.bot.process("I don't want to cancel my booking")
        self.assertNotEqual(turn.action, "clarify_task_switch")
        self.assertIs(self.bot.session.pending_question, question)
        self.assertIsNotNone(self.bot.session.frame)

    def test_duration_short_number_only_in_duration_context(self):
        for answer, minutes in (("1", 60), ("2", 120), ("one", 60), ("two", 120)):
            with self.subTest(answer=answer):
                self.setUp()
                self.bot.process("Book tennis tomorrow at 6pm")
                self.assertEqual(self.bot.session.pending_question.expected, "duration")
                self.bot.process(answer)
                self.assertEqual(self.bot.session.frame.slots["duration"], minutes)
                self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)

    def test_first_date_reply_after_cancellation_detour_is_accepted(self):
        self.bot.process("Book badminton")
        self.bot.process("Actually I want to cancel my booking")
        self.bot.process("cancel an existing booking")
        turn = self.bot.process("tomorrow")
        self.assertEqual(turn.action, "fill_slot")
        self.assertEqual(self.bot.session.frame.slots["date"], "2026-11-17")
        self.assertEqual(self.bot.session.pending_question.expected, "start_time")

    def test_implicit_name_intro_preserves_explicit_name_validation(self):
        turn = self.bot.process("Hello I'm Laura")
        self.assertEqual(turn.action, "set_name")
        self.assertEqual(self.bot.session.name, "Laura")

        self.setUp()
        turn = self.bot.process("I'm tired")
        self.assertNotEqual(turn.action, "set_name")
        self.assertIsNone(self.bot.session.name)


if __name__ == "__main__":
    unittest.main()
