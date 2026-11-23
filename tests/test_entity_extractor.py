"""Tests for CourtMate's booking entity extraction."""

import unittest
from datetime import datetime
from datetime import timezone

from engine.entity_extractor import extract_entities


FROZEN_NOW = datetime(
    2026, 11, 16, 14, 0,
    tzinfo=timezone.utc,
)


class TestEntityExtractor(unittest.TestCase):
    """Check entity values, ambiguities, and original text spans."""

    def extract(self, text):
        return extract_entities(text, now=FROZEN_NOW)

    def test_no_silent_wrong_time_from_range_or_until(self):
        for utterance in ("from 6 to 8pm", "until 8pm"):
            with self.subTest(utterance=utterance):
                result = self.extract(utterance)
                self.assertNotIn("start_time", result.values)
                self.assertTrue(any(
                    e.slot == "start_time" and e.status != "resolved"
                    for e in result.entities
                ))

    def test_hour_and_a_half(self):
        result = self.extract("for an hour and a half")
        self.assertEqual(result.values.get("duration"), 90)
        self.assertEqual(len([e for e in result.entities if e.slot == "duration"]), 1)

    def test_repeated_sport_and_negation(self):
        for phrase in ("badminton please, badminton court",
                       "not tennis, badminton"):
            with self.subTest(phrase=phrase):
                self.assertEqual(self.extract(phrase).values.get("sport"), "badminton")

    def test_bare_ordinals_find_next_calendar_month(self):
        cases = {
            "the 5th": "2026-12-05",
            "on the 2nd at 7pm": "2026-12-02",
            "the 31st": "2026-12-31",
            "the 20th": "2026-11-20",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                result = self.extract(text)
                self.assertEqual(result.values.get("date"), expected)
                entity = next(e for e in result.entities if e.slot == "date")
                self.assertEqual(text[slice(*entity.span)], entity.text)

    def test_named_month_with_leading_the_on_multiple_reference_dates(self):
        for day in (1, 16):
            now = datetime(2026, 11, day, 14, tzinfo=timezone.utc)
            for phrase, expected in (
                ("the 20th of December", "2026-12-20"),
                ("the 20th of Dec", "2026-12-20"),
                ("the 3rd of December", "2026-12-03"),
            ):
                with self.subTest(now=now, phrase=phrase):
                    result = extract_entities(phrase, now=now)
                    self.assertEqual(result.values.get("date"), expected)
                    date_matches = [e for e in result.entities if e.slot == "date"]
                    self.assertEqual(len(date_matches), 1)
                    self.assertEqual(date_matches[0].text, phrase)

    def test_shared_unit_duration_alternatives_are_ambiguous(self):
        for phrase in ("1 or 2 hours", "one or two hours"):
            with self.subTest(phrase=phrase):
                result = self.extract(phrase)
                self.assertNotIn("duration", result.values)
                matches = [e for e in result.entities if e.slot == "duration"]
                self.assertEqual(len(matches), 1)
                self.assertEqual(matches[0].status, "ambiguous")
                self.assertEqual(matches[0].text, phrase)
                self.assertEqual(matches[0].span, (0, len(phrase)))

    def test_silent_duration_misreads_are_flagged(self):
        for phrase in ("an hour or two", "1hr 30"):
            with self.subTest(phrase=phrase):
                result = self.extract(phrase)
                self.assertNotIn("duration", result.values)
                matches = [e for e in result.entities if e.slot == "duration"]
                self.assertEqual(len(matches), 1)
                self.assertEqual(matches[0].text, phrase)
                self.assertNotEqual(matches[0].status, "resolved")

    def test_decimal_durations_are_exact_not_ambiguous(self):
        for phrase, minutes in (("1.5 hours", 90), ("2.5 hours", 150), ("1.0 hours", 60)):
            with self.subTest(phrase=phrase):
                self.assertEqual(self.extract(phrase).values.get("duration"), minutes)

    def test_additional_duration_phrasings(self):
        self.assertEqual(self.extract("two and a half hours").values.get("duration"), 150)
        self.assertEqual(self.extract("2h").values.get("duration"), 120)

    def test_dotted_clock_time(self):
        self.assertEqual(self.extract("at 9.30pm").values.get("start_time"), "21:30")
        self.assertNotIn("start_time", self.extract("1.50 hours").values)

    def test_spoken_month_order_and_of(self):
        cases = {
            "3rd of December": "2026-12-03",
            "December 3": "2026-12-03",
            "on 20 November": "2026-11-20",
            "January 2nd": "2027-01-02",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(self.extract(text).values.get("date"), expected)

    def test_hyphenated_range_is_not_silent_start_time(self):
        for text in ("6-8pm", "6 – 8pm", "18:00-20:00pm"):
            with self.subTest(text=text):
                result = self.extract(text)
                self.assertNotIn("start_time", result.values)
                self.assertTrue(any(
                    e.slot == "start_time" and e.status != "resolved"
                    for e in result.entities
                ))

    def test_abbreviated_months(self):
        cases = {"3 Dec": "2026-12-03", "Dec 3": "2026-12-03",
                 "2 Jan": "2027-01-02", "Sep 5": "2027-09-05"}
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(self.extract(text).values.get("date"), expected)

    def test_duration_ranges_are_not_silently_accepted(self):
        for text in ("2-3 hours", "1–2 hours", "1 to 2 hours"):
            with self.subTest(text=text):
                result = self.extract(text)
                self.assertNotIn("duration", result.values)
                self.assertTrue(any(
                    e.slot == "duration" and e.status == "ambiguous"
                    for e in result.entities
                ))

    def test_spoken_weekdays_and_named_dates(self):
        cases = {
            "Friday": "2026-11-20",
            "next Friday": "2026-11-27",
            "the 20th": "2026-11-20",
            "20 November": "2026-11-20",
            "2 January": "2027-01-02",
        }
        for utterance, expected in cases.items():
            with self.subTest(utterance=utterance):
                self.assertEqual(self.extract(utterance).values.get("date"), expected)

    def test_unsupported_table_tennis(self):
        result = self.extract("table tennis")
        self.assertNotIn("sport", result.values)
        unsupported = [
            entity for entity in result.entities
            if entity.slot == "sport" and entity.status == "unsupported"
        ]
        self.assertEqual(len(unsupported), 1)
        self.assertEqual(unsupported[0].text, "table tennis")

    def test_half_six_is_ambiguous(self):
        result = self.extract("half six")
        self.assertNotIn("start_time", result.values)
        matches = [
            entity for entity in result.entities
            if entity.slot == "start_time" and entity.status == "ambiguous"
        ]
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].candidates, ("06:30", "18:30"))

    def test_uk_date_order(self):
        result = self.extract("11/12")
        self.assertEqual(result.values.get("date"), "2026-12-11")
        date_match = next(entity for entity in result.entities if entity.slot == "date")
        self.assertEqual(date_match.span, (0, 5))

    def test_numbers_belong_to_correct_slots(self):
        text = "tomorrow at 2 for 2 hours"
        result = self.extract(text)
        self.assertEqual(result.values.get("date"), "2026-11-17")
        self.assertEqual(result.values.get("duration"), 120)
        self.assertNotIn("start_time", result.values)
        times = [entity for entity in result.entities
                 if entity.slot == "start_time" and entity.status == "ambiguous"]
        self.assertEqual(len(times), 1)
        self.assertEqual(times[0].candidates, ("02:00", "14:00"))
        for index, first in enumerate(result.entities):
            start, end = first.span
            self.assertEqual(text[start:end], first.text)
            for other in result.entities[index + 1:]:
                self.assertTrue(
                    first.span[1] <= other.span[0]
                    or other.span[1] <= first.span[0]
                )

    def test_supported_sports(self):
        for sport in ("badminton", "tennis"):
            with self.subTest(sport=sport):
                self.assertEqual(self.extract(f"Book {sport}").values.get("sport"), sport)

    def test_tomorrow(self):
        self.assertEqual(
            self.extract("Book badminton tomorrow").values.get("date"),
            "2026-11-17",
        )

    def test_year_rollover(self):
        self.assertEqual(self.extract("02/01").values.get("date"), "2027-01-02")

    def test_invalid_date(self):
        result = self.extract("31/02")
        self.assertNotIn("date", result.values)
        matches = [entity for entity in result.entities
                   if entity.slot == "date" and entity.status == "invalid"]
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].text, "31/02")

    def test_explicit_times(self):
        cases = {
            "6pm": "18:00", "6 pm": "18:00", "18:00": "18:00",
            "06:30": "06:30", "6:30pm": "18:30", "12am": "00:00",
            "12pm": "12:00", "noon": "12:00", "midnight": "00:00",
            "12:15": "12:15",
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                self.assertEqual(
                    self.extract(message).values.get("start_time"), expected
                )

    def test_ambiguous_at_hour(self):
        text = "tomorrow at 2 for 2 hours"
        result = self.extract(text)
        times = [entity for entity in result.entities if entity.slot == "start_time"]
        self.assertEqual(len(times), 1)
        self.assertEqual(times[0].status, "ambiguous")
        self.assertEqual(times[0].candidates, ("02:00", "14:00"))
        self.assertEqual(text[slice(*times[0].span)], "at 2")

    def test_multiple_times_ambiguous(self):
        result = self.extract("6pm or 7pm")
        self.assertNotIn("start_time", result.values)
        times = [entity for entity in result.entities if entity.slot == "start_time"]
        self.assertEqual(len(times), 2)
        for entity in times:
            self.assertEqual(entity.status, "ambiguous")
            self.assertEqual(entity.candidates, ("18:00", "19:00"))

    def test_explicit_durations(self):
        cases = {"an hour": 60, "1hr": 60, "2 hrs": 120,
                 "90 minutes": 90, "half an hour": 30}
        for message, expected in cases.items():
            with self.subTest(message=message):
                self.assertEqual(self.extract(message).values.get("duration"), expected)

    def test_conflicting_durations(self):
        result = self.extract("1 hour or 2 hours")
        self.assertNotIn("duration", result.values)
        matches = [entity for entity in result.entities if entity.slot == "duration"]
        self.assertEqual(len(matches), 2)
        for entity in matches:
            self.assertEqual(entity.status, "ambiguous")
            self.assertEqual(entity.candidates, (60, 120))

    def test_24_hour_at_expression(self):
        for expression, expected in (("at 13", "13:00"), ("at 23", "23:00")):
            with self.subTest(expression=expression):
                self.assertEqual(self.extract(expression).values.get("start_time"), expected)
        for expression in ("at 25", "at 0", "13pm"):
            with self.subTest(expression=expression):
                result = self.extract(expression)
                self.assertNotIn("start_time", result.values)
                self.assertTrue(any(
                    entity.slot == "start_time" and entity.status == "invalid"
                    for entity in result.entities
                ))

    def test_compound_durations(self):
        cases = {
            "2 hours 30 minutes": 150,
            "2hrs 30mins": 150,
            "2 hours and 30 minutes": 150,
            "2 hours, 30 minutes": 150,
        }
        for message, expected in cases.items():
            with self.subTest(message=message):
                result = self.extract(message)
                self.assertEqual(result.values.get("duration"), expected)
                matches = [entity for entity in result.entities if entity.slot == "duration"]
                self.assertEqual(len(matches), 1)
                self.assertEqual(matches[0].span, (0, len(message)))

    def test_compound_duration_with_other_slots(self):
        text = "Book badminton tomorrow at 6pm for 2 hours 30 minutes"
        result = self.extract(text)
        self.assertEqual(result.values, {
            "sport": "badminton", "date": "2026-11-17",
            "start_time": "18:00", "duration": 150,
        })
        for index, first in enumerate(result.entities):
            self.assertEqual(text[slice(*first.span)], first.text)
            for second in result.entities[index + 1:]:
                self.assertTrue(
                    first.span[1] <= second.span[0]
                    or second.span[1] <= first.span[0]
                )

    def test_at_colon_time_not_truncated(self):
        """Times preceded by 'at' must keep their minutes."""

        cases = {
            "at 23:30": "23:30",
            "at 18:30": "18:30",
            "at 6:30pm": "18:30",
        }

        for message, expected in cases.items():
            with self.subTest(message=message):
                result = self.extract(message)

                self.assertEqual(
                    result.values.get("start_time"),
                    expected
                )

                matches = [
                    entity for entity in result.entities
                    if entity.slot == "start_time"
                ]

                self.assertEqual(len(matches), 1)


if __name__ == "__main__":
    unittest.main()
