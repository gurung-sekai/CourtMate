"""Recognise intents using TF-IDF similarity."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from engine.vectoriser import TfidfVectoriser


@dataclass(frozen=True)
class IntentResult:
    """Store an intent prediction."""
    intent: str | None
    score: float
    status: str
    alternatives: tuple[str, ...] = ()
    matched_example_index: int | None = None
    response_key: str | None = None


class IntentMatcher:
    """Match messages to known intents."""

    def __init__(
        self,
        intents_path: str | Path,
        threshold: float = 0.20,
        margin: float = 0.05,
        background_questions: Sequence[str] = ()
    ) -> None:
        """Load examples and calculate TF-IDF using optional background questions."""
        with open(intents_path, "r", encoding="utf-8") as file:
            data = json.load(file)

        self.examples: list[str] = []
        self.labels: list[str] = []
        self.response_keys: list[str | None] = []

        for intent in data["intents"]:
            response_keys = intent.get("response_keys", {})

            for example in intent["examples"]:
                self.examples.append(example)
                self.labels.append(intent["name"])
                self.response_keys.append(
                    response_keys.get(example)
                )

        if not self.examples:
            raise ValueError("No intent examples were found.")

        self.vectoriser = TfidfVectoriser()
        self.vectoriser.fit(
            self.examples, background_documents=background_questions
        )

        # Reject scores below 0.20; treat label gaps below 0.05 as ambiguous.
        # These are development heuristics, not probabilities.
        # Use independent test data to assess generalisation.
        self.threshold = threshold
        self.margin = margin

        # Count coverage only from intent-training words.
        self.known_words = {
            term
            for example in self.examples
            for term in self.vectoriser._terms(example)
            if " " not in term
        }

    def predict(self, text: str) -> IntentResult:
        """Predict the user's intent."""
        if not isinstance(text, str):
            raise TypeError("The user message must be a string.")
        if not text.strip():
            return IntentResult(None, 0.0, "unknown")

        words = {
            term
            for term in self.vectoriser._terms(text)
            if " " not in term
        }
        # CourtMate heuristic: weight similarity by known-word coverage.
        # Reduce scores for unrelated questions with a few matching words.
        coverage = (
            len(words & self.known_words) / len(words)
            if words else 0.0
        )

        # COMP3074 Lab 1 and Lecture 6 (Text Classification): similarity-based intent matching.
        matches = self.vectoriser.search(text, top_k=len(self.examples))
        # Compare the best score per intent, not per example.
        # Two examples of the same intent are not ambiguous.
        best_matches: dict[str, tuple[float, int]] = {}

        for index, similarity in matches:
            label = self.labels[index]
            if label not in best_matches:
                best_matches[label] = (
                    similarity * coverage,
                    index
                )

        if not best_matches:
            return IntentResult(None, 0.0, "unknown")

        ranked = sorted(
            best_matches.items(),
            key=lambda item: item[1][0],
            reverse=True
        )
        best_intent, (best_score, best_index) = ranked[0]

        if best_score < self.threshold:
            return IntentResult(None, best_score, "unknown")

        if len(ranked) > 1:
            second_intent, (second_score, _) = ranked[1]
            if best_score - second_score < self.margin:
                return IntentResult(
                    None,
                    best_score,
                    "ambiguous",
                    (best_intent, second_intent)
                )

        return IntentResult(
            best_intent,
            best_score,
            "matched",
            matched_example_index=best_index,
            response_key=self.response_keys[best_index]
        )
