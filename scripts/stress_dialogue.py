"""Reproducible synthetic crash smoke test; not an intent-accuracy evaluation."""

import argparse
import random
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.dialogue_manager import DialogueManager
from engine.matcher_factory import build_matcher
from engine.qa_retriever import QARetriever


def run(per_state: int = 712, seed: int = 3074) -> int:
    """Exercise a fixed number of independent input turns in eight contexts."""
    qa = QARetriever(ROOT / "data" / "COMP3074-CW1-Dataset.csv")
    matcher = build_matcher(ROOT, qa)
    clocks = (
        datetime(2026, 11, 16, 14, tzinfo=timezone.utc),
        datetime(2026, 11, 16, 21, 59, tzinfo=timezone.utc),
        datetime(2026, 3, 29, 0, 59, tzinfo=timezone.utc),
        datetime(2026, 10, 25, 1, 1, tzinfo=timezone.utc),
        datetime(2026, 12, 31, 23, 59, tzinfo=timezone.utc),
    )
    flows = (
        (),
        ("hello",),
        ("book a court",),
        ("book tennis",),
        ("book tennis tomorrow",),
        ("book tennis tomorrow at 6pm",),
        ("my name is Alex", "book tennis tomorrow at 6pm for an hour"),
        ("book tennis tomorrow", "cancel my booking"),
    )
    edge = (
        "", "😀", "?", "yes?", "no", "exit", "start over", "discard draft",
        "I'm done", "actually my name is Sam", "no, call me Sam",
        "day after tomorrow", "Friday week", "a week tomorrow", "31/02/2026",
        "99:99", "1800", "half 6", "18.00", "at 1800", "tomorrow evening",
        "9" * 5000 + " days ago", "9" * 5000 + " hours",
        "x" * 5000, "31/12/9999", "badmington", "book squash",
        "What are stocks and bonds?", "is tennis free tomorrow at 7pm?",
        "view my bookings", "book tennis tomorrow at 6pm for an hour",
    )
    rng = random.Random(seed)
    tokens = ("tennis", "badminton", "friday", "?", "tomorrow", "9pm", "yes",
              "1 hour", "morning", "no", "book", "cancel", "hello", "xyz", "😀")
    count = 0
    for now in clocks:
        for flow in flows:
            bot = DialogueManager(matcher, qa, clock=lambda: now)
            for message in flow:
                bot.process(message)
            snapshot = deepcopy(bot.session)
            for index in range(per_state):
                bot.session = deepcopy(snapshot)
                # Do not let a previous synthetic turn affect inventory in later cases.
                bot.booking_service._bookings.clear()
                bot.booking_service._next_id = 1
                message = edge[index] if index < len(edge) else " ".join(
                    rng.choices(tokens, k=rng.randint(1, 8))
                )
                try:
                    bot.process(message)
                except Exception as exc:
                    raise RuntimeError(f"Crash at {now.isoformat()}, flow={flow}, input={message[:120]!r}") from exc
                count += 1
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--per-state", type=int, default=712)
    parser.add_argument("--seed", type=int, default=3074)
    args = parser.parse_args()
    if args.per_state < 1:
        parser.error("--per-state must be positive")
    print(f"Stress test: {run(args.per_state, args.seed)} turns, 0 crashes.")
