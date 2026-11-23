"""Select distinct dataset questions reproducibly by interrogative type."""

import csv
from collections import Counter
from pathlib import Path

SEED = 3074
QUOTAS = {"what": 2, "how": 2, "who": 2, "where": 1, "when": 1}


def normalise(text: str) -> str:
    return " ".join(text.casefold().split())


def rank(question_id: str, seed: int) -> int:
    # Portable 32-bit FNV-1a seeded ordering; independent of Python hash randomisation.
    value = 2166136261
    for byte in f"{seed}:{question_id}".encode():
        value = ((value ^ byte) * 16777619) & 0xffffffff
    return value


def sample(path: Path, seed: int = SEED) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    counts = Counter(normalise(row["Question"]) for row in rows)
    selected = []
    for kind, quota in QUOTAS.items():
        candidates = [
            row for row in rows
            if normalise(row["Question"]).startswith(kind + " ")
            and counts[normalise(row["Question"])] == 1
        ]
        if len(candidates) < quota:
            raise ValueError(f"Insufficient unique questions of type {kind}")
        selected.extend(sorted(candidates, key=lambda r: (rank(r["QuestionID"], seed), r["QuestionID"]))[:quota])
    return selected


if __name__ == "__main__":
    dataset = Path(__file__).resolve().parents[1] / "data" / "COMP3074-CW1-Dataset.csv"
    for row in sample(dataset):
        print(row["QuestionID"], row["Question"])
