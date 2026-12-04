"""Test conversational recovery."""

import unittest
from datetime import datetime, timezone
from pathlib import Path

from engine.booking_service import BookingService
from engine.dialogue_manager import DialogueManager
from engine.entity_extractor import extract_times, extract_durations
from engine.identity import extract_name, bare_name
from engine.matcher_factory import build_matcher
from engine.qa_retriever import QARetriever

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 11, 30, 14, tzinfo=timezone.utc)
QA = QARetriever(ROOT / "data" / "COMP3074-CW1-Dataset.csv")
MATCHER = build_matcher(ROOT, QA)
DRAFT = ["my name is Sam", "book tennis tomorrow at 5pm for 1 hour"]


def converse(turns, service=None):
    def clock():
        return NOW

    bot = DialogueManager(
        MATCHER, QA, clock=clock,
        booking_service=service or BookingService(clock=clock),
    )
    for text in turns:
        turn = bot.process(text)
    return bot, turn


class DurationCorrectionTests(unittest.TestCase):
    def test_make_it_two_hours_changes_only_the_duration(self):
        bot, _ = converse(DRAFT + ["make it 2 hours"])
        self.assertEqual(bot.session.frame.slots["start_time"], "17:00")
        self.assertEqual(bot.session.frame.slots["duration"], 120)


class QuestionShapedCorrectionTests(unittest.TestCase):
    def test_corrections_phrased_as_questions_update_the_draft(self):
        for text in (
            "how about 7pm?", "could we make it 7pm instead?",
            "can I change it to 7pm?", "do 7pm instead",
        ):
            with self.subTest(text=text):
                bot, turn = converse(DRAFT + [text])
                self.assertEqual(bot.session.frame.slots["start_time"], "19:00")
                self.assertEqual(turn.action, "fill_slot")

    def test_knowledge_question_still_preserves_the_draft(self):
        bot, turn = converse(DRAFT + ["what are stocks and bonds?"])
        self.assertEqual(bot.session.frame.slots["start_time"], "17:00")
        self.assertIn("Reply 'yes' to book", turn.response)
        # A time mentioned in a question is not necessarily a correction.
        bot, _ = converse(DRAFT + ["why did you change the time to 7pm?"])
        self.assertEqual(bot.session.frame.slots["start_time"], "17:00")

    def test_unchanged_details_are_not_reported_as_an_update(self):
        _, turn = converse(DRAFT + ["an hour later please"])
        self.assertNotIn("I've updated the draft", turn.response)


class GreetingPrefixTests(unittest.TestCase):
    def test_greeting_before_a_booking_request_starts_the_booking(self):
        for text in (
            "Hey, can you book me tennis tomorrow at 6pm for an hour?",
            "Good morning, could I book badminton tomorrow at 10am for an hour?",
        ):
            with self.subTest(text=text):
                bot, turn = converse(["my name is Sam", text])
                self.assertIsNotNone(bot.session.frame)
                self.assertEqual(turn.action, "start_booking")


class OfferedOptionTests(unittest.TestCase):
    def full_service(self):
        def clock():
            return NOW

        service = BookingService(clock=clock)
        for name in ("Ann", "Ben"):
            converse(
                [f"my name is {name}", "book tennis tomorrow at 6pm for 1 hour", "yes"],
                service=service,
            )
        return service

    def test_natural_ordinals_choose_an_offered_time(self):
        for path in (
            ["book tennis tomorrow at 6pm for 1 hour", "yes"],
            ["is tennis free tomorrow at 6pm?"],
        ):
            for reply, expected in (("the first one", "19:00"), ("the last one", "20:00")):
                with self.subTest(path=path[0], reply=reply):
                    bot, turn = converse(
                        ["my name is Cat", *path, reply], service=self.full_service(),
                    )
                    self.assertEqual(turn.action, "select_alternative")
                    self.assertEqual(bot.session.frame.slots["start_time"], expected)


class ContextualHelpAndDetourTests(unittest.TestCase):
    def test_what_can_i_do_next_gives_step_specific_help(self):
        _, turn = converse(["my name is Sam", "book tennis", "what can I do next"])
        self.assertIn("finish this step", turn.response)

    def test_contracted_name_question_is_answered_mid_booking(self):
        _, turn = converse(
            ["my name is Sam", "book tennis tomorrow", "what's my name"]
        )
        self.assertIn("Your name is Sam", turn.response)


class CombinedIdentityTests(unittest.TestCase):
    def test_name_given_with_a_booking_request_is_remembered(self):
        for text, name in (
            ("my name is Sam and I want to book tennis tomorrow at 6pm for an hour", "Sam"),
            ("Hi, I'm Priya and I'd like to book tennis tomorrow at 6pm for an hour", "Priya"),
        ):
            with self.subTest(text=text):
                bot, turn = converse([text])
                self.assertEqual(bot.session.name, name)
                self.assertIn(f"Nice to meet you, {name}!", turn.response)

    def test_status_words_are_not_names_even_when_capitalised(self):
        for text in ("I'm Done", "I'm Finished", "I'm Leaving"):
            with self.subTest(text=text):
                def clock():
                    return NOW

                bot = DialogueManager(
                    MATCHER, QA, clock=clock, booking_service=BookingService(clock=clock)
                )
                bot.session.awaiting_name = True
                bot.process(text)
                self.assertIsNone(bot.session.name)


class PeriodTimeTests(unittest.TestCase):
    def test_five_in_the_afternoon_is_5pm(self):
        bot, _ = converse(
            ["my name is Sam", "book tennis tomorrow at 5 in the afternoon for an hour"]
        )
        self.assertEqual(bot.session.frame.slots["start_time"], "17:00")


class ModalAndRangeTests(unittest.TestCase):
    """Test corrections and time ranges."""

    def test_modal_time_corrections(self):
        for message, expected in (
            ("can I start at 6 instead", "18:00"),
            ("would 7pm work?", "19:00"),
            ("could it be at 7pm?", "19:00"),
        ):
            with self.subTest(message=message):
                bot, turn = converse(DRAFT + [message])
                self.assertEqual(bot.session.frame.slots["start_time"], expected)
                self.assertEqual(turn.action, "fill_slot")
                self.assertFalse(bot.booking_service.list_bookings("Sam"))

    def test_modal_date_correction(self):
        bot, _ = converse(DRAFT + ["can we do friday instead"])
        self.assertEqual(bot.session.frame.slots["date"], "2026-12-04")
        self.assertEqual(bot.session.frame.slots["start_time"], "17:00")
        self.assertFalse(bot.booking_service.list_bookings("Sam"))

    def test_modal_duration_correction(self):
        bot, _ = converse(DRAFT + ["can it be 2 hours?"])
        self.assertEqual(bot.session.frame.slots["duration"], 120)
        self.assertEqual(bot.session.frame.slots["start_time"], "17:00")
        self.assertFalse(bot.booking_service.list_bookings("Sam"))

    def test_clock_ranges_and_bounds_are_ambiguous(self):
        for message in (
            "6 to 7pm", "between 6 and 7pm", "before 7pm",
            "after 7pm", "6pm to 7pm", "between 18:00 and 19:00",
            "from 6 to 8pm", "6-7pm",
        ):
            with self.subTest(message=message):
                matches = extract_times(message)
                self.assertEqual(len(matches), 1)
                self.assertEqual(matches[0].status, "ambiguous")
                self.assertIsNone(matches[0].value)

    def test_duration_range_is_not_a_clock_range(self):
        self.assertFalse(extract_times("1 to 2 hours"))
        self.assertTrue(extract_durations("1 to 2 hours"))

    def test_range_correction_requires_new_start_time(self):
        for message in ("between 6 and 7pm", "before 7pm", "could it be at 6 to 7pm?"):
            with self.subTest(message=message):
                bot, _ = converse(DRAFT + [message])
                # The old valid time is kept, but must be resolved before booking.
                self.assertEqual(bot.session.frame.slots["start_time"], "17:00")
                self.assertEqual(bot.session.required_repair, "start_time")
                self.assertEqual(bot.session.pending_question.expected, "start_time")
                bot.process("yes")
                self.assertFalse(bot.booking_service.list_bookings("Sam"))

    def test_range_during_initial_booking_requires_exact_time(self):
        bot, _ = converse([
            "my name is Sam", "book tennis tomorrow between 6 and 7pm for an hour",
        ])
        self.assertIsNone(bot.session.frame.slots["start_time"])
        self.assertEqual(bot.session.pending_question.expected, "start_time")
        bot.process("6pm")
        self.assertFalse(bot.booking_service.list_bookings("Sam"))
        bot.process("yes")
        self.assertEqual(bot.booking_service.list_bookings("Sam")[0].start_time, "18:00")


class FinalIdentityAndRecoveryTests(unittest.TestCase):
    """Test names and booking requests."""

    def test_name_prompt_accepts_natural_introductions(self):
        for message in (
            "it's sam", "My name's Sam", "This is Sam",
            "I'm called Sam", "you can call me Sam",
        ):
            with self.subTest(message=message):
                self.assertEqual(extract_name(message, awaiting_name=True), "Sam")

    def test_names_preserve_user_capitalisation(self):
        for name in ("McDonald", "DeShawn", "MacKenzie-Smith", "O'Neill"):
            with self.subTest(name=name):
                self.assertEqual(extract_name("my name is " + name), name)
                self.assertEqual(bare_name(name), name)

    def test_contextual_name_replies_do_not_capture_status_or_overwrite(self):
        for message in ("it's fine", "this is good", "it's me"):
            with self.subTest(message=message):
                self.assertIsNone(extract_name(message, awaiting_name=True))
                self.assertIsNone(bare_name(message))
        self.assertIsNone(extract_name("this is Sam", known_name="Alex"))

    def test_modal_fallback_preserves_draft_and_offers_repair(self):
        for message in (
            "could we do it at 7pm?", "is 7pm possible instead?",
            "would 7pm be better?", "can I book it for 7pm?",
            "can I get 2 hours instead?", "could I have it at 7pm?",
        ):
            with self.subTest(message=message):
                bot, turn = converse(DRAFT + [message])
                self.assertEqual(bot.session.frame.slots["start_time"], "17:00")
                self.assertEqual(bot.session.frame.slots["duration"], 60)
                self.assertEqual(turn.action, "reprompt")
                self.assertIn("Did you want to change your booking?", turn.response)
                self.assertFalse(bot.booking_service.list_bookings("Sam"))

    def test_sport_first_and_desire_requests_open_drafts(self):
        for message in (
            "Tennis tomorrow at 6pm for an hour",
            "Tennis please, tomorrow, 5pm, one hour",
            "I fancy a game of tennis tomorrow at 6pm for an hour",
            "I'd love to play badminton next Tuesday at 7pm",
            "yo can i get badminton tmrw at 6",
        ):
            with self.subTest(message=message):
                bot, _ = converse(["my name is Sam", message])
                self.assertIsNotNone(bot.session.frame)
                self.assertFalse(bot.booking_service.list_bookings("Sam"))

    def test_implicit_booking_guard_rejects_unrelated_or_existing_requests(self):
        for message in (
            "Shift my confirmed tennis session to tomorrow.",
            "Tennis tomorrow at 6pm on TV?",
            "Tennis tournament tomorrow at 6pm",
            "I want to watch tennis tomorrow at 6pm",
            "Not tennis tomorrow at 6pm",
        ):
            with self.subTest(message=message):
                bot, _ = converse(["my name is Sam"])
                self.assertFalse(bot._implicit_booking_request(message))


if __name__ == "__main__":
    unittest.main()
