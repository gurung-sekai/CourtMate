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

    def test_unbuilt_intents_explain_limit_and_next_step(self):
        from engine.nlg import respond
        for intent, word in (
            ("VIEW_BOOKINGS", "view"),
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
