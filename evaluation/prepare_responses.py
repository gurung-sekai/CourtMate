"""Convert a form CSV export into one row per utterance.

Only the prompt ID (P01-P23) is needed from each question header.
Gold labels stay blank so they can be assigned after reading the response.
"""

import argparse
import csv
import re
from pathlib import Path

PROMPTS = tuple(f"P{i:02d}" for i in range(1, 24))
FIELDS = ("participant_id", "prompt_id", "utterance", "gold_intent")


def prepare(input_path: Path, output_path: Path) -> int:
    """Write consenting participants' text responses in long format."""
    with input_path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        columns = reader.fieldnames or []
        if "participant_id" not in columns:
            raise ValueError("Export must include a participant_id column.")

        # Find P-codes at the start of each form question title.
        prompt_columns = {}
        for title in columns:
            match = re.match(r"^(P\d{2})(?:\b|\s|[-—:])", title.strip())
            if match and match.group(1) in PROMPTS:
                code = match.group(1)
                if code in prompt_columns:
                    raise ValueError(f"Duplicate question column: {code}")
                prompt_columns[code] = title

        missing = set(PROMPTS) - set(prompt_columns)
        if missing:
            raise ValueError(f"Missing form questions: {', '.join(sorted(missing))}")

        rows = []
        participant_ids = set()
        for record in reader:
            participant = (record.get("participant_id") or "").strip()
            if not re.fullmatch(r"[A-Za-z0-9]{6,10}", participant):
                raise ValueError("Use a non-identifying 6-10 character participant code.")
            if participant in participant_ids:
                raise ValueError("Participant code appears in more than one form submission.")
            participant_ids.add(participant)

            # Consent is checked in the approved form before responses export.
            # Do not include form account or timestamp columns in this output.
            for prompt in PROMPTS:
                answer = (record.get(prompt_columns[prompt]) or "").strip()
                if answer:
                    rows.append({
                        "participant_id": participant,
                        "prompt_id": prompt,
                        "utterance": answer,
                        "gold_intent": "",
                    })

    if output_path.exists():
        raise FileExistsError("Output already exists. Keep the original export unchanged.")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    count = prepare(args.input, args.output)
    print(f"Prepared {count} unlabeled utterances. Assign gold labels manually.")


if __name__ == "__main__":
    main()
