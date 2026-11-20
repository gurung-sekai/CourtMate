"""Represent the meaning identified in a user message."""

from dataclasses import dataclass
from typing import Literal

from engine.intent_matcher import IntentResult

InterpretationKind = Literal[
    "intent",
    "unknown",
    "ambiguous",
    "name",
    "exit",
    "qa"
]


@dataclass(frozen=True)
class Interpretation:
    """Store information extracted from a user message."""

    text: str
    kind: InterpretationKind
    intent: str | None = None
    score: float = 0.0
    alternatives: tuple[str, ...] = ()
    matched_example_index: int | None = None
    response_key: str | None = None
    name: str | None = None
    answer: str | None = None

    @classmethod
    def from_intent_result(
        cls,
        text: str,
        result: IntentResult
    ) -> "Interpretation":
        """Convert an intent prediction, keeping its example metadata."""
        kinds: dict[str, InterpretationKind] = {
            "matched": "intent",
            "ambiguous": "ambiguous",
            "unknown": "unknown"
        }

        return cls(
            text=text,
            kind=kinds.get(result.status, "unknown"),
            intent=result.intent,
            score=result.score,
            alternatives=result.alternatives,
            matched_example_index=result.matched_example_index,
            response_key=result.response_key
        )
