"""Check how intent thresholds and stop words affect the development set."""

import csv
import sys
from pathlib import Path

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
from sklearn.metrics import f1_score


def main():
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))

    from engine.matcher_factory import build_matcher
    from engine.qa_retriever import QARetriever

    qa = QARetriever(root / "data/COMP3074-CW1-Dataset.csv")
    matcher = build_matcher(root, qa)
    with (root / "evaluation/routing_dev_v1.tsv").open(
        encoding="utf-8-sig", newline=""
    ) as file:
        cases = list(csv.DictReader(file, delimiter="\t"))

    labels = sorted(set(matcher.labels))
    in_scope = [row for row in cases if row["gold_intent"] in labels]
    out_of_scope = [row for row in cases if row["gold_intent"] == "OUT_OF_SCOPE"]

    # Check individual words before forming word pairs.
    empty = [
        text for text in matcher.examples
        if not any(
            word not in ENGLISH_STOP_WORDS
            for word in matcher.vectoriser._terms(text) if " " not in word
        )
    ]
    print(
        f"Stop-word removal: {len(empty)}/{len(matcher.examples)} examples empty",
        file=sys.stderr,
    )
    for text in empty:
        print(text, file=sys.stderr)

    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow([
        "threshold", "margin", "in_scope_n", "correct", "accuracy", "macro_f1",
        "in_scope_rejected_or_ambiguous", "out_of_scope_n", "out_of_scope_rejected",
        "qa_questions_misrouted",
    ])
    gold = [row["gold_intent"] for row in in_scope]
    qa_questions = {row["Question"] for row in qa.records}
    for threshold in (0.10, 0.15, 0.20, 0.25, 0.30, 0.35):
        # Change the test matcher only, leaving the saved settings unchanged.
        matcher.threshold = threshold
        results = [matcher.predict(row["utterance"]) for row in in_scope]
        predicted = [
            result.intent if result.status == "matched" else result.status.upper()
            for result in results
        ]
        correct = sum(a == b for a, b in zip(gold, predicted))
        rejected = sum(
            matcher.predict(row["utterance"]).status != "matched"
            for row in out_of_scope
        )
        # Count unique QA questions matched or sent for intent clarification.
        hijacked = sum(
            matcher.predict(question).status != "unknown"
            for question in qa_questions
        )
        macro_f1 = f1_score(
            gold, predicted, labels=labels, average="macro", zero_division=0
        )
        writer.writerow([
            f"{threshold:.2f}", matcher.margin, len(in_scope), correct,
            f"{correct / len(in_scope):.6f}", f"{macro_f1:.6f}",
            sum(result.status != "matched" for result in results),
            len(out_of_scope), rejected, hijacked,
        ])


if __name__ == "__main__":
    main()
