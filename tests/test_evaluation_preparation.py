"""Small synthetic tests for evaluation CSV conversion and splitting."""

import csv
import tempfile
import unittest
from pathlib import Path

from evaluation.prepare_responses import PROMPTS, prepare
from evaluation.split_participants import (
    divide_by_participant,
    load_utterances,
    save_split, label_counts,
)
from evaluation.sample_qa_questions import sample


class TestEvaluationPreparation(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)

    def make_form_csv(self):
        path = self.root / "form.csv"
        fields = ["participant_id"] + [f"{p} — scenario" for p in PROMPTS]
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            for pid in ("AB1234", "CD5678", "EF9012", "GH3456", "IJ7890", "KL1234"):
                row = {"participant_id": pid}
                for p in PROMPTS:
                    row[f"{p} — scenario"] = f"synthetic utterance {p}"
                writer.writerow(row)
        return path

    def test_conversion_has_no_automatic_gold_labels(self):
        output = self.root / "private" / "unlabelled.csv"
        count = prepare(self.make_form_csv(), output)
        self.assertEqual(count, 6 * len(PROMPTS))
        rows = load_utterances(output)
        self.assertEqual(len(rows), count)
        self.assertEqual(set(row["gold_intent"] for row in rows), {""})
        self.assertEqual(set(row["prompt_id"] for row in rows), set(PROMPTS))

    def test_participants_are_not_shared_between_splits(self):
        output = self.root / "private" / "unlabelled.csv"
        prepare(self.make_form_csv(), output)
        rows = load_utterances(output)
        dev, held_out = divide_by_participant(rows)
        dev_ids = {row["participant_id"] for row in dev}
        held_ids = {row["participant_id"] for row in held_out}
        self.assertFalse(dev_ids & held_ids)
        self.assertEqual(dev_ids | held_ids, {r["participant_id"] for r in rows})

        # Assignment is independent of CSV row order.
        dev_reordered, _ = divide_by_participant(list(reversed(rows)))
        self.assertEqual(dev_ids, {r["participant_id"] for r in dev_reordered})

    def test_frozen_split_is_not_overwritten(self):
        unlabelled = self.root / "unlabelled.csv"
        prepare(self.make_form_csv(), unlabelled)
        target = self.root / "private" / "split"
        dev, held_out = save_split(unlabelled, target)
        self.assertEqual(dev + held_out, 6 * len(PROMPTS))
        self.assertTrue((target / "held_out_test.csv").exists())
        with self.assertRaises(FileExistsError):
            save_split(unlabelled, target)

    def test_unknown_label_rejected(self):
        path = self.root / "bad.csv"
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(("participant_id", "prompt_id", "utterance", "gold_intent"))
            writer.writerow(("AB1234", "P01", "hello", "MAGIC"))
        with self.assertRaises(ValueError):
            load_utterances(path)

    def test_label_counts_include_absent_and_unlabelled(self):
        counts = label_counts([{"gold_intent": "BOOK"}, {"gold_intent": ""}])
        self.assertEqual(counts["BOOK"], 1)
        self.assertEqual(counts["QA"], 0)
        self.assertEqual(counts["UNLABELLED"], 1)

    def test_stratified_qa_sample_matches_prompt_key(self):
        root = Path(__file__).resolve().parents[1]
        dataset = root / "data" / "COMP3074-CW1-Dataset.csv"
        first = sample(dataset)
        self.assertEqual(first, sample(dataset))
        self.assertEqual(len(first), 8)
        with (root / "evaluation" / "prompt_key.csv").open(newline="", encoding="utf-8") as handle:
            key = list(csv.DictReader(handle))
        self.assertEqual(len(key), len(PROMPTS))
        self.assertEqual({r["source_question_id"] for r in key if r["provisional_label"] == "QA"},
                         {r["QuestionID"] for r in first})

    def test_too_few_participants_rejected(self):
        rows = [{"participant_id": "AB1234", "prompt_id": "P01",
                 "utterance": "hello", "gold_intent": ""}]
        with self.assertRaises(ValueError):
            divide_by_participant(rows)


if __name__ == "__main__":
    unittest.main()
