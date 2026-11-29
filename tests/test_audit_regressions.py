"""AI-assisted regression tests for natural phrasings found in the 29 Nov audit."""

import unittest
from datetime import datetime, timezone
from pathlib import Path

from engine.booking_service import BookingService
from engine.dialogue_manager import DialogueManager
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


if __name__ == "__main__":
    unittest.main()
