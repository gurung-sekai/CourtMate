"""Controlled entity and QA diagnostics on the annotated v1 development set.

Run from repository root: python evaluation/evaluate_entities_qa.py
Uses fixed reference dates, the annotated GOLD values and routing_dev_v1.tsv.
No participant data. Exact-source QA retrieval is not a semantic accuracy measure.
"""
import argparse
import csv
import json
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Gold slot values, including expected ambiguity and missing information.
GOLD = {
    "V031": ("badminton", "tomorrow", "18:00", 60),
    "V032": ("tennis", "next_wednesday", "09:00", 120),
    "V033": ("badminton", "2026-12-04", "17:00", 120),
    "V034": ("tennis", "tomorrow", ("08:00", "20:00"), 60),
    "V035": ("tennis", None, None, None),
    "V036": ("badminton", "tomorrow", "10:00", 150),
}
QA_IDS = dict(zip(
    (f"V{i:03d}" for i in range(61, 69)),
    ("Q305", "Q230", "Q241", "Q255", "Q1435", "Q459", "Q988", "Q1429"),
))
SLOTS = ("sport", "date", "start_time", "duration")


def norm(text):
    return " ".join(text.casefold().split())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    sys.path.insert(0, str(root))
    from engine.entity_extractor import extract_entities
    from engine.qa_retriever import QARetriever
    from engine.matcher_factory import build_matcher
    from engine.dialogue_manager import DialogueManager
    cases_path = Path(__file__).with_name("routing_dev_v1.tsv")
    with cases_path.open(encoding="utf-8", newline="") as f:
        cases = {r["case_id"]: r for r in csv.DictReader(f, delimiter="\t")}
    qa = QARetriever(root / "data/COMP3074-CW1-Dataset.csv")
    matcher = build_matcher(root, qa)
    # Repeat entity checks on seven fixed dates to test relative-date interpretation.
    entity_rows = []
    for offset in range(7):
        now = datetime(2026, 11, 23, 14, tzinfo=timezone.utc) + timedelta(days=offset)
        for case_id, expected in GOLD.items():
            actual = extract_entities(cases[case_id]["utterance"], now=now)
            for slot, value in zip(SLOTS, expected):
                if slot == "date" and value == "tomorrow":
                    value = (now.date() + timedelta(days=1)).isoformat()
                elif slot == "date" and value == "next_wednesday":
                    value = (now.date() + timedelta(days=7 - now.weekday() + 2)).isoformat()
                status = (
                    "missing" if value is None
                    else "ambiguous" if isinstance(value, tuple)
                    else "resolved"
                )
                matches = [e for e in actual.entities if e.slot == slot]
                # Match both the expected slot status and its value or candidates.
                if status == "missing":
                    correct = not matches
                elif status == "ambiguous":
                    correct = (
                        bool(matches)
                        and all(e.status == "ambiguous" for e in matches)
                        and {v for e in matches for v in e.candidates} == set(value)
                    )
                else:
                    correct = bool(matches) and all(
                        e.status == "resolved" and e.value == value for e in matches
                    )
                silent = any(
                    e.status == "resolved" and (status != "resolved" or e.value != value)
                    for e in matches
                )
                entity_rows.append(dict(
                    case=case_id,
                    reference=now.date().isoformat(),
                    slot=slot,
                    expected_status=status,
                    expected=value,
                    actual=[
                        dict(status=e.status, value=e.value, candidates=e.candidates, text=e.text)
                        for e in matches
                    ],
                    correct=correct,
                    silent_wrong_resolution=silent,
                ))
    # Compare retrieved question text with the annotated source, not world truth.
    qa_rows = []
    now = datetime(2026, 11, 25, 14, tzinfo=timezone.utc)
    for case_id, source in QA_IDS.items():
        refs = [r for r in qa.records if r["QuestionID"] == source]
        if not refs:
            raise ValueError("Missing reference source: " + source)
        questions = {norm(r["Question"]) for r in refs}
        msg = cases[case_id]["utterance"]
        hit = qa.search(msg)
        direct = (
            "no_retrieval" if hit is None
            else "exact_question" if norm(hit.question) in questions
            else "other_question"
        )
        turn = DialogueManager(matcher, qa, clock=lambda: now).process(msg)
        routed = direct if turn.interpretation.kind == "qa" else "not_routed_to_qa"
        qa_rows.append(dict(
            case=case_id,
            utterance=msg,
            source_id=source,
            reference_questions=sorted(questions),
            retrieved_question=hit.question if hit else None,
            score=hit.score if hit else None,
            direct=direct,
            routed=routed,
            action=turn.action,
        ))
    # Aggregate extraction and routing outcomes separately.
    def stats(rows):
        return dict(
            n=len(rows),
            correct=sum(r["correct"] for r in rows),
            silent_wrong_resolutions=sum(r["silent_wrong_resolution"] for r in rows),
        )
    metrics = {
        "entity": stats(entity_rows),
        "per_slot": {s: stats([r for r in entity_rows if r["slot"] == s]) for s in SLOTS},
        "qa_direct": dict(Counter(r["direct"] for r in qa_rows)),
        "qa_deployed": dict(Counter(r["routed"] for r in qa_rows)),
    }
    print(json.dumps(metrics, indent=2))
    print("Entity errors at first reference date:", json.dumps([
        r for r in entity_rows if not r["correct"] and r["reference"] == "2026-11-23"
    ]))
    print("QA comparisons:", json.dumps(qa_rows))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as f:
            json.dump({"metrics": metrics, "entities": entity_rows, "qa": qa_rows}, f, indent=2)


if __name__ == "__main__":
    main()
