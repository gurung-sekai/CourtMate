"""Compare the same 76 controlled development utterances on any checkout.
Case IDs, gold labels and utterances are stored in routing_dev_v1.tsv.
This checks routing, not QA answer correctness or entity extraction.
"""
import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    sys.path.insert(0, str(root))
    from engine.matcher_factory import build_matcher
    from engine.qa_retriever import QARetriever
    from engine.dialogue_manager import DialogueManager
    # Use the selected checkout's own QA index and intent configuration.
    qa = QARetriever(root / "data/COMP3074-CW1-Dataset.csv")
    matcher = build_matcher(root, qa)
    labels = sorted(set(matcher.labels))
    clock = lambda: datetime(2026, 11, 25, 14, tzinfo=timezone.utc)
    with Path(__file__).with_name("routing_dev_v1.tsv").open(encoding="utf-8", newline="") as f:
        cases = list(csv.DictReader(f, delimiter="\t"))
    # Record the raw classifier and the dialogue manager's final routing.
    rows = []
    for case in cases:
        msg = case["utterance"]
        raw = matcher.predict(msg)
        turn = DialogueManager(matcher, qa, clock=clock).process(msg)
        it = turn.interpretation
        if it.kind == "exit":
            route = "GOODBYE"
        elif it.kind == "qa":
            route = "QA"
        elif it.kind == "intent" and it.intent in labels:
            route = it.intent
        elif it.kind == "unknown" and turn.action == "fallback":
            route = "OUT_OF_SCOPE"
        else:
            route = it.kind.upper()
        rows.append(dict(
            case,
            isolated=raw.intent if raw.status == "matched" else raw.status.upper(),
            deployed=route,
            action=turn.action,
        ))

    def score(group, col, targets):
        # Compute macro-F1 across the supplied label set, including zero scores.
        correct = sum(r["gold_intent"] == r[col] for r in group)
        f1 = []
        for label in targets:
            tp = sum(r["gold_intent"] == r[col] == label for r in group)
            fp = sum(r["gold_intent"] != label and r[col] == label for r in group)
            fn = sum(r["gold_intent"] == label and r[col] != label for r in group)
            f1.append(2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0)
        return {
            "n": len(group),
            "correct": correct,
            "accuracy": correct / len(group),
            "macro_f1": sum(f1) / len(f1),
        }

    # Separate known intents from requests beyond the supported domain.
    inside = [r for r in rows if r["gold_intent"] in labels]
    oos = [r for r in rows if r["gold_intent"] == "OUT_OF_SCOPE"]
    metrics = {
        "isolated_10": score(inside, "isolated", labels),
        "deployed_10": score(inside, "deployed", labels),
        "deployed_12": score(rows, "deployed", labels + ["QA", "OUT_OF_SCOPE"]),
        "oos_correct": sum(r["deployed"] == "OUT_OF_SCOPE" for r in oos),
        "oos_false_accept": sum(r["deployed"] in labels + ["QA"] for r in oos),
    }
    print(json.dumps(metrics, indent=2))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as f:
            json.dump({"metrics": metrics, "rows": rows}, f, indent=2)

if __name__ == "__main__":
    main()
