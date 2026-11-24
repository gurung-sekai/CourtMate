"""Acceptance regressions for booking safety and conversational design."""

import unittest
from datetime import datetime, timezone
from pathlib import Path

from engine.dialogue_manager import DialogueManager
from engine.entity_extractor import extract_entities
from engine.matcher_factory import build_matcher
from engine.qa_retriever import QARetriever
from engine.session import DialoguePhase

NOW = datetime(2026, 11, 16, 14, tzinfo=timezone.utc)


class TestConversationFixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.qa = QARetriever(root / "data" / "COMP3074-CW1-Dataset.csv")
        cls.matcher = build_matcher(root, cls.qa)

    def setUp(self):
        self.bot = DialogueManager(self.matcher, self.qa, clock=lambda: NOW)

    def test_past_dates_are_invalid_not_future(self):
        examples = {
            "yesterday": "2026-11-15",
            "last friday": "2026-11-13",
            "3 days ago": "2026-11-13",
            "2 weeks ago": "2026-11-02",
        }
        for phrase, expected in examples.items():
            with self.subTest(phrase=phrase):
                result = extract_entities(phrase, now=NOW)
                dates = [e for e in result.entities if e.slot == "date"]
                self.assertEqual(len(dates), 1)
                self.assertEqual(dates[0].status, "invalid")
                self.assertEqual(dates[0].value, expected)
                self.assertIn("past", dates[0].reason)
                self.assertNotIn("date", result.values)

    def test_past_date_correction_preserves_old_date_and_requires_repair(self):
        self.bot.process("book tennis tomorrow at 6pm for an hour")
        old_date = self.bot.session.frame.slots["date"]
        turn = self.bot.process("change it to last friday")
        self.assertIn("past", turn.response.lower())
        self.assertEqual(self.bot.session.frame.slots["date"], old_date)
        self.assertEqual(self.bot.session.phase, DialoguePhase.COLLECTING)
        self.assertEqual(self.bot.session.pending_question.expected, "date")
        self.assertNotEqual(self.bot.process("yes").action, "confirm_booking")
        self.assertEqual(self.bot.booking_service.list_bookings("Alex"), ())
        self.bot.process("Friday")
        self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)

    def test_yesterday_initial_booking_asks_for_date(self):
        turn = self.bot.process("book tennis yesterday at 6pm")
        self.assertIn("past", turn.response.lower())
        self.assertEqual(self.bot.session.pending_question.expected, "date")
        self.assertIsNone(self.bot.session.frame.slots["date"])

    def test_discard_in_every_booking_phase(self):
        flows = (
            ("book a court",),
            ("book a court", "tennis"),
            ("book a court", "tennis", "tomorrow"),
            ("book tennis tomorrow at 6pm for an hour",),
        )
        for flow in flows:
            with self.subTest(flow=flow):
                self.setUp()
                self.bot.process("my name is Alex")
                for utterance in flow:
                    self.bot.process(utterance)
                turn = self.bot.process("discard draft")
                self.assertEqual(turn.action, "abandon_booking")
                self.assertIn("No booking has been made", turn.response)
                self.assertIsNone(self.bot.session.frame)
                self.assertIsNone(self.bot.session.pending_question)
                self.assertEqual(self.bot.session.phase, DialoguePhase.IDLE)
                self.assertEqual(self.bot.booking_service.list_bookings("Alex"), ())

    def test_vague_periods_are_ambiguous(self):
        for phrase in ("morning", "afternoon", "evening", "tonight"):
            with self.subTest(phrase=phrase):
                extraction = extract_entities(phrase, now=NOW)
                times = [e for e in extraction.entities if e.slot == "start_time"]
                self.assertEqual(times[0].status, "ambiguous")
                self.assertNotIn("start_time", extraction.values)

    def test_evening_booking_prompts_without_guessing(self):
        turn = self.bot.process("book tennis tomorrow evening")
        self.assertEqual(self.bot.session.frame.slots["sport"], "tennis")
        self.assertEqual(self.bot.session.frame.slots["date"], "2026-11-17")
        self.assertIsNone(self.bot.session.frame.slots["start_time"])
        self.assertEqual(self.bot.session.pending_question.expected, "start_time")
        self.assertIn("Evening", turn.response)
        self.assertIn("6pm or 7pm", turn.response)

    def test_one_question_for_past_date_and_vague_time(self):
        turn = self.bot.process("book tennis yesterday at 6pm")
        self.assertEqual(turn.response.count("?"), 1)
        self.bot.process("discard draft")
        turn = self.bot.process("book tennis tomorrow evening")
        self.assertEqual(turn.response.count("?"), 1)
        self.assertIn("tennis", turn.response.lower())
        self.assertIn("17 Nov", turn.response)

    def test_period_constrains_follow_up_hour(self):
        self.bot.process("book tennis tomorrow evening for an hour")
        self.bot.process("7")
        self.assertEqual(self.bot.session.frame.slots["start_time"], "19:00")
        self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)
        self.assertIsNone(self.bot.session.frame.time_period)

    def test_period_constrains_inline_hour(self):
        for phrase, expected in (
            ("tomorrow morning at 9", "09:00"),
            ("tomorrow afternoon at 2", "14:00"),
            ("tomorrow evening at 7", "19:00"),
        ):
            with self.subTest(phrase=phrase):
                result = extract_entities(phrase, now=NOW)
                self.assertEqual(result.values["start_time"], expected)

    def test_conflicting_period_does_not_guess(self):
        self.bot.process("book tennis tomorrow morning")
        turn = self.bot.process("7")
        self.assertIsNone(self.bot.session.frame.slots["start_time"])
        self.assertIn("centre is open", turn.response.lower())
        self.assertEqual(self.bot.session.frame.time_period, "morning")

    def test_evening_incompatible_hour_has_reason(self):
        self.bot.process("book tennis tomorrow evening")
        turn = self.bot.process("2")
        self.assertIsNone(self.bot.session.frame.slots["start_time"])
        self.assertIn("does not match", turn.response)

    def test_period_survives_date_question_and_help(self):
        self.bot.process("book tennis evening")
        self.bot.process("tomorrow")
        turn = self.bot.process("help")
        self.assertIn("6pm or 7pm", turn.response)
        self.bot.process("7")
        self.assertEqual(self.bot.session.frame.slots["start_time"], "19:00")

    def test_tonight_is_today_without_guessing_hour(self):
        turn = self.bot.process("book tennis tonight")
        self.assertEqual(self.bot.session.frame.slots["date"], "2026-11-16")
        self.assertIsNone(self.bot.session.frame.slots["start_time"])
        self.assertIn("Tonight", turn.response)
        self.bot.process("7")
        self.assertEqual(self.bot.session.frame.slots["start_time"], "19:00")

    def test_last_week_is_past_without_arbitrary_date(self):
        result = extract_entities("last week", now=NOW)
        self.assertEqual(result.entities[0].status, "invalid")
        self.assertIsNone(result.entities[0].value)
        self.assertIn("past", result.entities[0].reason)
        turn = self.bot.process("book tennis last week")
        self.assertIn("past", turn.response.lower())
        self.assertEqual(self.bot.session.pending_question.expected, "date")

    def test_stale_confirmation_is_not_a_new_booking(self):
        for reply in ("yes", "no", "confirm"):
            with self.subTest(reply=reply):
                turn = self.bot.process(reply)
                self.assertIn("nothing waiting for confirmation", turn.response.lower())
                self.assertIsNone(self.bot.session.frame)

    def test_social_ambiguity_does_not_cost_an_extra_turn(self):
        turn = self.bot.process("hello there thanks")
        self.assertEqual(turn.action, "intent_response")
        self.assertIsNone(self.bot.session.pending_question)

    def test_move_existing_booking_is_not_cancellation(self):
        turn = self.bot.process("I need to move my tennis booking")
        self.assertEqual(turn.interpretation.intent, "MODIFY_BOOKING")
        self.assertIn("can't modify", turn.response)

    def test_repeat_booking_reuses_only_confirmed_preferences(self):
        self.bot.process("my name is Bell")
        self.bot.process("book tennis tomorrow at 6pm for an hour")
        self.assertEqual(self.bot.process("yes").action, "confirm_booking")
        turn = self.bot.process("book another one")
        self.assertIn("Another tennis court for 1 hour, Bell", turn.response)
        self.assertEqual(self.bot.session.frame.slots["sport"], "tennis")
        self.assertEqual(self.bot.session.frame.slots["duration"], 60)
        self.assertIsNone(self.bot.session.frame.slots["date"])
        self.assertIsNone(self.bot.session.frame.slots["start_time"])
        self.assertEqual(len(self.bot.booking_service.list_bookings("Bell")), 1)
        self.bot.process("Friday")
        self.bot.process("7pm")
        self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)
        self.assertEqual(len(self.bot.booking_service.list_bookings("Bell")), 1)
        self.assertEqual(self.bot.process("yes").action, "confirm_booking")
        self.assertEqual(len(self.bot.booking_service.list_bookings("Bell")), 2)

    def test_same_again_without_confirmed_history_does_not_assume_details(self):
        self.bot.process("book tennis tomorrow at 6pm for an hour")
        self.bot.process("discard draft")
        self.bot.process("same again")
        self.assertIsNone(self.bot.session.last_confirmed_sport)
        self.assertIsNone(self.bot.session.frame)

    def test_user_facing_alternatives_and_opening_hours(self):
        from engine.booking_validator import DEFAULT_BOOKING_POLICY, validate_start_time
        issues = validate_start_time(
            "23:00", booking_date=NOW.date(), now=NOW,
            policy=DEFAULT_BOOKING_POLICY,
        )
        self.assertIn("8am–10pm", issues[0].message)
        self.assertNotIn("08:00", issues[0].message)

    def test_implicit_self_description_never_overwrites_name(self):
        self.bot.process("my name is Bell")
        self.bot.process("book tennis tomorrow at 6pm for an hour")
        for message in ("I'm done", "I'm new", "I'm lost", "I'm finished", "I'm in", "hi, I'm Laura"):
            with self.subTest(message=message):
                self.bot.process(message)
                self.assertEqual(self.bot.session.name, "Bell")
        self.assertEqual(self.bot.process("yes").action, "confirm_booking")
        self.assertEqual(len(self.bot.booking_service.list_bookings("Bell")), 1)
        self.assertEqual(self.bot.booking_service.list_bookings("Done"), ())

    def test_explicit_name_corrections_and_contextual_intro(self):
        self.assertNotEqual(self.bot.process("I'm Laura").action, "set_name")
        self.bot.process("hello")
        self.assertEqual(self.bot.process("I'm Laura").action, "set_name")
        for message in ("actually my name is Sam", "no, call me Sam",
                        "sorry, call me Sam", "oh, my name is Sam"):
            self.assertEqual(self.bot.process(message).action, "set_name")
            self.assertEqual(self.bot.session.name, "Sam")

    def test_name_required_at_confirmation_accepts_introduction(self):
        self.bot.process("book tennis tomorrow at 6pm for an hour")
        self.assertEqual(self.bot.process("yes").action, "name_required")
        self.assertEqual(self.bot.process("I'm Laura").action, "set_name")
        self.assertEqual(self.bot.booking_service.list_bookings("Laura"), ())
        self.assertEqual(self.bot.process("yes").action, "confirm_booking")

    def test_relative_date_idioms_use_full_span(self):
        for message, expected in (
            ("the day after tomorrow", "2026-11-18"),
            ("day after tomorrow", "2026-11-18"),
            ("a week tomorrow", "2026-11-24"),
            ("a week today", "2026-11-23"),
            ("Friday week", "2026-11-27"),
            ("tomorrow week", "2026-11-24"),
            ("a week on Friday", "2026-11-27"),
        ):
            with self.subTest(message=message):
                dates = [e for e in extract_entities(message, now=NOW).entities if e.slot == "date"]
                self.assertEqual(len(dates), 1)
                self.assertEqual(dates[0].text, message)
                self.assertEqual(dates[0].value, expected)
                self.assertEqual(dates[0].status, "resolved")

    def test_ambiguous_dates_display_readable_values(self):
        turn = self.bot.process("book tennis Friday or 13 December at 6pm")
        self.assertIn("Fri 20 Nov 2026", turn.response)
        self.assertIn("Sun 13 Dec 2026", turn.response)
        self.assertNotIn("2026-11-20", turn.response)
        self.assertIsNone(self.bot.session.frame.slots["date"])

    def test_knowledge_question_during_confirmation_preserves_draft(self):
        self.bot.process("my name is Bell")
        self.bot.process("book tennis tomorrow at 6pm for an hour")
        frame = self.bot.session.frame
        before = dict(frame.slots)
        turn = self.bot.process("What are stocks and bonds?")
        self.assertEqual(turn.action, "qa_answer")
        self.assertIn("Reply 'yes'", turn.response)
        self.assertIs(self.bot.session.frame, frame)
        self.assertEqual(frame.slots, before)
        self.assertEqual(self.bot.booking_service.list_bookings("Bell"), ())

    def test_additional_24_hour_formats(self):
        for message in ("18.00", "1800"):
            with self.subTest(message=message):
                self.setUp()
                self.bot.process("book tennis tomorrow for an hour")
                self.bot.process(message)
                self.assertEqual(self.bot.session.frame.slots["start_time"], "18:00")
        self.assertEqual(extract_entities("at 1800", now=NOW).values["start_time"], "18:00")

    def test_numeric_half_hour_rejected_with_reason(self):
        self.bot.process("book tennis tomorrow")
        turn = self.bot.process("half 6")
        self.assertIn("on the hour", turn.response)
        self.assertIsNone(self.bot.session.frame.slots["start_time"])

    def test_unsupported_sport_and_typo_clarified(self):
        turn = self.bot.process("book squash")
        self.assertIn("only have badminton and tennis", turn.response)
        self.bot.process("discard draft")
        turn = self.bot.process("book badmington")
        self.assertIn("Did you mean badminton", turn.response)
        self.assertIsNone(self.bot.session.frame.slots["sport"])

    def test_read_only_availability_then_confirmation(self):
        self.bot.process("my name is Bell")
        turn = self.bot.process("is a tennis court free tomorrow at 7pm?")
        self.assertEqual(turn.interpretation.intent, "AVAILABILITY")
        self.assertIn("1 or 2 hours", turn.response)
        self.assertIn("tennis", turn.response)
        self.assertIn("Tue 17 Nov", turn.response)
        self.assertEqual(self.bot.booking_service.list_bookings("Bell"), ())
        self.assertEqual(self.bot.session.pending_question.expected, "duration")
        turn = self.bot.process("1 hour")
        self.assertIn("a court is available", turn.response)
        self.assertEqual(self.bot.booking_service.list_bookings("Bell"), ())
        self.assertEqual(self.bot.process("yes").action, "confirm_booking")

    def test_unavailable_check_does_not_create_or_confirm(self):
        from engine.session import BookingFrame
        frame = BookingFrame(slots={"sport": "tennis", "date": "2026-11-17",
                                   "start_time": "19:00", "duration": 60})
        for owner in ("Alex", "Chris"):
            self.assertTrue(self.bot.booking_service.create_booking(owner, frame).success)
        self.bot.process("my name is Bell")
        turn = self.bot.process("is tennis available tomorrow at 7pm for 1 hour?")
        self.assertIn("not available", turn.response)
        self.assertIn("Other available times", turn.response)
        self.assertEqual(self.bot.session.phase, DialoguePhase.COLLECTING)
        self.assertEqual(self.bot.booking_service.list_bookings("Bell"), ())
        self.assertNotEqual(self.bot.process("yes").action, "confirm_booking")

    def test_view_is_session_only_and_read_only(self):
        self.bot.process("my name is Bell")
        self.bot.process("book tennis tomorrow at 6pm for an hour")
        self.bot.process("yes")
        turn = self.bot.process("view my bookings")
        self.assertEqual(turn.interpretation.intent, "VIEW_BOOKINGS")
        self.assertIn("CM0001", turn.response)
        self.assertIn("6pm", turn.response)
        second = DialogueManager(self.matcher, self.qa, clock=lambda: NOW,
                                 booking_service=self.bot.booking_service)
        second.process("my name is Bell")
        self.assertNotIn("CM0001", second.process("view my bookings").response)
        self.bot.process("call me Sam")
        self.assertIn("CM0001", self.bot.process("view my bookings").response)
        self.assertEqual(len(self.bot.booking_service.list_bookings("Bell")), 1)

    def test_bare_name_after_opening_prompt(self):
        for name in ("Bell", "Bell Gurung"):
            self.setUp()
            self.bot.session.awaiting_name = True
            self.assertEqual(self.bot.process(name).action, "set_name")
            self.assertEqual(self.bot.session.name, name)
        self.setUp()
        self.bot.session.awaiting_name = True
        self.bot.process("I'm done")
        self.assertIsNone(self.bot.session.name)
        self.setUp()
        self.bot.session.awaiting_name = True
        self.assertNotEqual(self.bot.process("book tennis").action, "set_name")

    def test_sport_typo_yes_and_no(self):
        for typo, sport in (("badmington", "badminton"), ("tenis", "tennis")):
            self.setUp()
            turn = self.bot.process("book " + typo)
            self.assertEqual(turn.response.count("?"), 1)
            self.assertIn("Did you mean " + sport, turn.response)
            self.bot.process("yes")
            self.assertEqual(self.bot.session.frame.slots["sport"], sport)
            self.assertEqual(self.bot.booking_service.list_bookings("Bell"), ())
            self.setUp()
            self.bot.process("book " + typo)
            self.bot.process("no")
            self.assertIsNone(self.bot.session.frame.slots["sport"])
            self.bot.process("tennis")
            self.assertEqual(self.bot.session.frame.slots["sport"], "tennis")

    def test_availability_no_duration_alternatives_and_choice(self):
        from engine.session import BookingFrame
        occupied = BookingFrame(slots={"sport": "tennis", "date": "2026-11-17",
                                       "start_time": "19:00", "duration": 60})
        for owner in ("Alex", "Chris"):
            self.assertTrue(self.bot.booking_service.create_booking(owner, occupied).success)
        self.bot.process("my name is Bell")
        turn = self.bot.process("is tennis available tomorrow at 7pm?")
        self.assertIn("1.", turn.response)
        options = self.bot.session.frame.offered_alternatives
        self.assertTrue(options)
        turn = self.bot.process("first")
        self.assertEqual(turn.action, "select_alternative")
        self.assertEqual(self.bot.session.frame.slots["start_time"], options[0])
        self.assertIsNone(self.bot.session.frame.slots["duration"])
        turn = self.bot.process("yes")
        self.assertIn("choose a duration", turn.response)
        self.assertIsNone(self.bot.session.frame.slots["duration"])
        self.assertEqual(self.bot.booking_service.list_bookings("Bell"), ())
        self.bot.process("1 hour")
        self.assertEqual(self.bot.process("yes").action, "confirm_booking")

    def test_availability_duration_known_alternative_selection(self):
        from engine.session import BookingFrame
        occupied = BookingFrame(slots={"sport": "tennis", "date": "2026-11-17",
                                       "start_time": "19:00", "duration": 60})
        for owner in ("Alex", "Chris"):
            self.bot.booking_service.create_booking(owner, occupied)
        self.bot.process("my name is Bell")
        turn = self.bot.process("is tennis available tomorrow at 7pm for 1 hour?")
        self.assertIn("1.", turn.response)
        self.assertEqual(self.bot.process("first").action, "select_alternative")
        self.assertEqual(self.bot.booking_service.list_bookings("Bell"), ())
        self.assertEqual(self.bot.process("yes").action, "confirm_booking")

    def test_name_prompt_rejects_ordinary_reply_words(self):
        for message in ("what", "idk", "nope", "sure", "stocks"):
            with self.subTest(message=message):
                self.setUp()
                self.bot.session.awaiting_name = True
                self.assertNotEqual(self.bot.process(message).action, "set_name")
                self.assertIsNone(self.bot.session.name)

    def test_single_available_duration_acceptance_requires_booking_confirmation(self):
        self.bot.process("my name is Bell")
        turn = self.bot.process("is tennis available tomorrow at 9pm?")
        self.assertIn("1 hour", turn.response)
        self.assertIn("Reply yes or no", turn.response)
        self.assertIsNone(self.bot.session.frame.slots["duration"])
        turn = self.bot.process("yes")
        self.assertEqual(self.bot.session.frame.slots["duration"], 60)
        self.assertIn("Reply 'yes'", turn.response)
        self.assertEqual(self.bot.booking_service.list_bookings("Bell"), ())
        self.assertEqual(self.bot.process("yes").action, "confirm_booking")

    def test_single_available_duration_can_be_declined(self):
        self.bot.process("my name is Bell")
        self.bot.process("is tennis available tomorrow at 9pm?")
        turn = self.bot.process("no")
        self.assertIn("other time", turn.response)
        self.assertIsNone(self.bot.session.frame.slots["duration"])
        self.assertIsNone(self.bot.session.frame.slots["start_time"])
        self.assertEqual(self.bot.booking_service.list_bookings("Bell"), ())

    def test_nothing_is_not_a_name(self):
        self.bot.session.awaiting_name = True
        self.assertNotEqual(self.bot.process("nothing").action, "set_name")
        self.assertIsNone(self.bot.session.name)

    def test_shared_pm_suffix_and_policy_safe_options(self):
        for phrase in ("6 or 7pm", "at 6 or 7pm"):
            with self.subTest(phrase=phrase):
                self.setUp()
                self.bot.process("book tennis tomorrow")
                turn = self.bot.process(phrase)
                self.assertIn("6pm", turn.response)
                self.assertIn("7pm", turn.response)
                self.assertNotIn("6am", turn.response)
                self.assertIsNone(self.bot.session.frame.slots["start_time"])
        self.setUp()
        self.bot.process("book tennis tomorrow")
        turn = self.bot.process("6am or 7pm")
        self.assertIn("7pm", turn.response)
        self.assertNotIn("6am", turn.response)

    def test_decimal_duration_gets_policy_reason(self):
        self.bot.process("book tennis tomorrow at 6pm")
        turn = self.bot.process("2.5 hours")
        self.assertIn("1 or 2 hours", turn.response)
        self.assertNotIn("more than one duration", turn.response)
        self.assertIsNone(self.bot.session.frame.slots["duration"])

    def test_multiple_courts_not_silently_reduced(self):
        self.bot.process("my name is Bell")
        for phrase in ("2 courts", "book 2 tennis courts tomorrow at 6pm for an hour",
                       "reserve two badminton courts"):
            with self.subTest(phrase=phrase):
                turn = self.bot.process(phrase)
                self.assertIn("one court at a time", turn.response)
                self.assertIsNone(self.bot.session.frame)
                self.assertNotEqual(self.bot.process("yes").action, "confirm_booking")
        self.bot.process("book tennis tomorrow at 6pm for an hour")
        frame = self.bot.session.frame
        turn = self.bot.process("actually 2 courts")
        self.assertIn("one court at a time", turn.response)
        self.assertIn("previous single-court draft is unchanged", turn.response)
        self.assertIs(self.bot.session.frame, frame)
        self.assertEqual(self.bot.booking_service.list_bookings("Bell"), ())

    def test_midday_alias(self):
        self.assertEqual(extract_entities("midday", now=NOW).values["start_time"], "12:00")
        self.bot.process("book tennis tomorrow at midday for an hour")
        self.assertEqual(self.bot.session.frame.slots["start_time"], "12:00")
        self.assertEqual(self.bot.session.phase, DialoguePhase.AWAITING_CONFIRMATION)

    def test_abandon_choice_clears_required_repair(self):
        self.bot.process("book tennis tomorrow at 6pm for an hour")
        self.bot.process("actually yesterday")
        self.assertEqual(self.bot.session.required_repair, "date")
        self.bot.process("cancel my booking")
        turn = self.bot.process("first")
        self.assertEqual(turn.action, "abandon_booking")
        self.assertIsNone(self.bot.session.required_repair)
        self.assertIsNone(self.bot.session.frame)
        self.assertIsNone(self.bot.session.pending_question)
        self.assertIsNone(self.bot.session.suspended_question)
        self.assertEqual(self.bot.session.phase, DialoguePhase.IDLE)

    def test_unbuilt_intents_explain_limit_and_next_step(self):
        from engine.nlg import respond
        for intent, word in (
            ("MODIFY_BOOKING", "modify"),
            ("CANCEL_BOOKING", "cancel"),
        ):
            with self.subTest(intent=intent):
                reply = respond(intent, "", "Alex")
                self.assertIn("can't " + word, reply.lower())
                self.assertIn("make a new booking", reply.lower())
                self.assertIn("answer a question", reply.lower())


if __name__ == "__main__":
    unittest.main()
