
"""Recognise user intentions using TF-IDF similarity."""

import json

from dataclasses import dataclass
from pathlib import Path

from engine.vectoriser import TfidfVectoriser


@dataclass(frozen=True)
class IntentResult:
    """Store the result of an intent prediction."""

    intent: str | None
    score: float
    status: str
    alternatives: tuple[str, ...] = ()


class IntentMatcher:
    """Match user messages to known intents."""

    def __init__(
        self,
        intents_path: str | Path,
        threshold: float = 0.20,
        margin: float = 0.05
    ) -> None:
        """Load the intent examples and prepare the vectoriser."""

        with open(intents_path, "r", encoding="utf-8") as file:
            data = json.load(file)

        self.examples: list[str] = []
        self.labels: list[str] = []

        # Keep each example and its intent in the same position.
        for intent in data["intents"]:
            for example in intent["examples"]:
                self.examples.append(example)
                self.labels.append(intent["name"])

        if not self.examples:
            raise ValueError("No intent examples were found.")

        self.vectoriser = TfidfVectoriser()
        self.vectoriser.fit(self.examples)

        # These starting values will be evaluated and tuned later.
        self.threshold = threshold
        self.margin = margin

        # Use known single words to estimate query coverage.
        self.known_words = {
            term
            for term in self.vectoriser.idf_
            if " " not in term
        }

    def predict(self, text: str) -> IntentResult:
        """Predict the intent of a user message."""

        if not isinstance(text, str):
            raise TypeError("The user message must be a string.")

        if not text.strip():
            return IntentResult(None, 0.0, "unknown")

        # Measure how much of the input vocabulary we recognise.
        words = {
            term
            for term in self.vectoriser._terms(text)
            if " " not in term
        }

        coverage = (
            len(words & self.known_words) / len(words)
            if words else 0.0
        )

        # Search every example to find the best match per intent.
        matches = self.vectoriser.search(
            text,
            top_k=len(self.examples)
        )

        best_scores: dict[str, float] = {}

        for index, similarity in matches:
            label = self.labels[index]

            # Search results are already sorted by similarity.
            if label not in best_scores:
                best_scores[label] = similarity * coverage

        if not best_scores:
            return IntentResult(None, 0.0, "unknown")

        ranked = sorted(
            best_scores.items(),
            key=lambda item: item[1],
            reverse=True
        )

        best_intent, best_score = ranked[0]

        # Reject messages without a sufficiently strong match.
        if best_score < self.threshold:
            return IntentResult(None, best_score, "unknown")

        # Ask for clarification when two intents are very close.
        if len(ranked) > 1:
            second_intent, second_score = ranked[1]

            if best_score - second_score < self.margin:
                return IntentResult(
                    None,
                    best_score,
                    "ambiguous",
                    (best_intent, second_intent)
                )

        return IntentResult(best_intent, best_score, "matched")
