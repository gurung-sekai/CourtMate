"""Compare three intent classifiers on the labelled development set.

Run from the project root. Scikit-learn is an evaluation-only dependency.
Recovered original method, with AI-assisted formatting and TSV input adaptation.
No training data or chatbot configuration is changed.
"""

import argparse
import csv
import hashlib
import json
import platform
import sys
from collections import Counter
from pathlib import Path

import sklearn
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
from sklearn.preprocessing import normalize


def sha(path):
    """Identify the exact input file used for reproducibility."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--cases", type=Path, default=Path("evaluation/routing_dev_v1.tsv")
    )
    parser.add_argument(
        "--out", type=Path, default=Path("evaluation/results/intent_dev_v1")
    )
    args = parser.parse_args()
    root = args.root.resolve()
    sys.path.insert(0, str(root))

    from engine.matcher_factory import build_matcher
    from engine.qa_retriever import QARetriever
    from engine.vectoriser import TfidfVectoriser

    cases = root / args.cases
    out = root / args.out
    intents = root / "domain/intents.json"
    corpus = root / "data/COMP3074-CW1-Dataset.csv"

    # Protect previous results and check the labelled cases before evaluating.
    if out.exists():
        raise FileExistsError(f"{out} already exists; preserve previous results.")
    delimiter = "\t" if cases.suffix.lower() == ".tsv" else ","
    with cases.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file, delimiter=delimiter))
    if len({row["case_id"] for row in rows}) != len(rows):
        raise ValueError("Duplicate case IDs")

    qa = QARetriever(corpus)
    matcher = build_matcher(root, qa)
    labels = sorted(set(matcher.labels))
    unexpected = {row["gold_intent"] for row in rows} - set(labels) - {
        "QA", "OUT_OF_SCOPE"
    }
    if unexpected:
        raise ValueError(f"Unexpected labels: {unexpected}")
    selected = [row for row in rows if row["gold_intent"] in labels]
    support = Counter(row["gold_intent"] for row in selected)
    if set(support) != set(labels):
        raise ValueError("All ten trained labels must have test examples.")

    training_keys = {
        tuple(matcher.vectoriser._terms(text)) for text in matcher.examples
    }
    if any(
        tuple(matcher.vectoriser._terms(row["utterance"])) in training_keys
        for row in selected
    ):
        raise ValueError("Exact normalised training/test overlap.")

    utterances = [row["utterance"] for row in selected]
    gold = [row["gold_intent"] for row in selected]
    counts = Counter(matcher.labels)
    majority = sorted(counts, key=lambda label: (-counts[label], label))[0]

    # Original experiment: use identical TF-IDF features, L2-normalised
    # to mirror cosine similarity. Fit only on labelled intent examples.
    vectoriser = TfidfVectoriser().fit(
        matcher.examples,
        background_documents=[row["Question"] for row in qa.records],
    )
    dictionary = DictVectorizer(sparse=True)
    train = normalize(dictionary.fit_transform(vectoriser.transform(matcher.examples)))
    test = normalize(dictionary.transform(vectoriser.transform(utterances)))
    logistic = LogisticRegression(
        C=1.0, solver="lbfgs", max_iter=2000, random_state=3074
    )
    logistic.fit(train, matcher.labels)

    raw = [matcher.predict(text) for text in utterances]
    predictions = {
        "majority": [majority] * len(gold),
        "logistic_regression": logistic.predict(test).tolist(),
        "courtmate": [
            result.intent if result.status == "matched" and result.intent
            else result.status.upper()
            for result in raw
        ],
    }

    report = {
        "scope": "controlled development set; ten trained intent labels only",
        "n": len(gold),
        "support": dict(support),
        "training_n": len(matcher.examples),
        "majority_label": majority,
        "threshold": matcher.threshold,
        "margin": matcher.margin,
        "python": platform.python_version(),
        "scikit_learn": sklearn.__version__,
        "logistic_regression": {
            "C": 1.0, "solver": "lbfgs", "max_iter": 2000, "seed": 3074,
            "features": "CourtMate TF-IDF with QA background; L2 normalised; training vocabulary only",
        },
        "sha256": {
            "cases": sha(cases), "intents": sha(intents),
            "qa_corpus": sha(corpus), "script": sha(Path(__file__)),
        },
        "metrics": {},
    }

    # Score the ten known labels; rejected predictions count as errors.
    out.mkdir(parents=True, exist_ok=False)
    for name, predicted in predictions.items():
        matrix_labels = labels + sorted(set(predicted) - set(labels))
        report["metrics"][name] = {
            "accuracy": float(accuracy_score(gold, predicted)),
            "macro_f1": float(f1_score(
                gold, predicted, labels=labels, average="macro", zero_division=0
            )),
            "correct": sum(a == b for a, b in zip(gold, predicted)),
            "rejected_or_ambiguous": sum(p not in labels for p in predicted),
        }
        matrix = confusion_matrix(gold, predicted, labels=matrix_labels)
        with (out / f"confusion_{name}.csv").open(
            "w", encoding="utf-8", newline=""
        ) as file:
            writer = csv.writer(file)
            writer.writerow(["gold/predicted", *matrix_labels])
            writer.writerows(
                [[label, *row] for label, row in zip(matrix_labels, matrix)]
            )

    # Export predictions so each reported score can be checked independently.
    with (out / "predictions.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow([
            "case_id", "utterance", "gold_intent", "majority",
            "logistic_regression", "courtmate", "matcher_status", "matcher_score",
        ])
        for index, row in enumerate(selected):
            writer.writerow([
                row["case_id"], utterances[index], gold[index],
                *(p[index] for p in predictions.values()),
                raw[index].status, raw[index].score,
            ])

    # Measure rejection on the separate out-of-scope cases.
    outside = [row["utterance"] for row in rows if row["gold_intent"] == "OUT_OF_SCOPE"]
    report["out_of_scope"] = {
        "n": len(outside),
        "majority_rejected": 0,
        "logistic_regression_rejected": 0,
        "courtmate_rejected": sum(
            matcher.predict(text).status != "matched" for text in outside
        ),
    }
    (out / "metrics.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report["metrics"], indent=2))
    print(json.dumps(report["out_of_scope"], indent=2))
    print(f"Results saved to {out}")


if __name__ == "__main__":
    main()
