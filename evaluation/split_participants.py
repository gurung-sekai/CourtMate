"""Create reproducible development and held-out sets by participant.

Do not inspect the held-out file to tune the chatbot.
"""

import argparse
import csv
import random
from collections import Counter
from pathlib import Path

FIELDS = ("participant_id", "prompt_id", "utterance", "gold_intent")
LABELS = frozenset({
    "GREETING", "SMALL_TALK", "GOODBYE", "HELP", "GET_NAME",
    "BOOK", "AVAILABILITY", "VIEW_BOOKINGS", "MODIFY_BOOKING",
    "CANCEL_BOOKING", "QA", "OUT_OF_SCOPE",
})


def load_utterances(path: Path) -> list[dict[str, str]]:
    """Read and check the annotated or still-unlabelled long-format CSV."""
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError("CSV columns must be participant_id,prompt_id,utterance,gold_intent.")

        rows = []
        seen = set()
        for row in reader:
            pid = row["participant_id"].strip()
            prompt = row["prompt_id"].strip()
            utterance = row["utterance"].strip()
            label = row["gold_intent"].strip()
            if not pid or not prompt or not utterance:
                raise ValueError("Every response needs a participant ID, prompt ID and text.")
            if label and label not in LABELS:
                raise ValueError(f"Unknown gold label: {label}")
            if (pid, prompt) in seen:
                raise ValueError("Each participant may answer a prompt only once.")
            seen.add((pid, prompt))
            rows.append({
                "participant_id": pid,
                "prompt_id": prompt,
                "utterance": utterance,
                "gold_intent": label,
            })
    return rows


def divide_by_participant(
    rows: list[dict[str, str]], *, seed: int = 3074, dev_fraction: float = 0.33
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Assign a participant and all their answers to exactly one split."""
    if not 0 < dev_fraction < 1:
        raise ValueError("Development fraction must be between zero and one.")

    participants = sorted({row["participant_id"] for row in rows})
    if len(participants) < 3:
        raise ValueError("At least three participants are needed for a meaningful split.")

    shuffled = participants[:]
    random.Random(seed).shuffle(shuffled)
    dev_count = max(1, min(len(participants) - 1, round(len(participants) * dev_fraction)))
    dev_ids = set(shuffled[:dev_count])
    dev = [row for row in rows if row["participant_id"] in dev_ids]
    held_out = [row for row in rows if row["participant_id"] not in dev_ids]
    return dev, held_out


def save_split(
    input_path: Path, output_dir: Path, *, seed: int = 3074,
    dev_fraction: float = 0.33,
) -> tuple[int, int]:
    """Write private files without overwriting an existing frozen split."""
    rows = load_utterances(input_path)
    dev, held_out = divide_by_participant(
        rows, seed=seed, dev_fraction=dev_fraction
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    targets = (
        (output_dir / "development.csv", dev),
        (output_dir / "held_out_test.csv", held_out),
    )
    if any(path.exists() for path, _ in targets):
        raise FileExistsError("Split already exists. Do not overwrite frozen test data.")

    for path, records in targets:
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(records)
    return len(dev), len(held_out)


def label_counts(rows: list[dict[str, str]]) -> dict[str, int]:
    """Count annotated labels, retaining absent labels and unlabelled rows."""
    counts = Counter(row["gold_intent"] for row in rows)
    return {label: counts[label] for label in sorted(LABELS)} | {"UNLABELLED": counts[""]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--seed", type=int, default=3074)
    parser.add_argument("--dev-fraction", type=float, default=0.33)
    args = parser.parse_args()
    dev_count, test_count = save_split(
        args.input, args.output_dir,
        seed=args.seed, dev_fraction=args.dev_fraction,
    )
    print(
        f"Frozen participant-level split: {dev_count} development responses, "
        f"{test_count} held-out responses."
    )
    for filename in ("development.csv", "held_out_test.csv"):
        counts = label_counts(load_utterances(args.output_dir / filename))
        print(filename, counts)
        if counts["UNLABELLED"]:
            print("Label counts are provisional until annotation is complete.")
        else:
            sparse = [label for label in sorted(LABELS) if counts[label] < 5]
            if sparse:
                print("Warning: fewer than five observations for: " + ", ".join(sparse))


if __name__ == "__main__":
    main()
