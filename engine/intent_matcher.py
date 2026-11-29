"""Recognise user intentions using TF-IDF similarity."""

import json
from collections.abc import Sequence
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
    matched_example_index: int | None = None
    response_key: str | None = None


class IntentMatcher:
    """Match user messages to known intents."""

    def __init__(
        self,
        intents_path: str | Path,
        threshold: float = 0.20,
        margin: float = 0.05,
        background_questions: Sequence[str] = ()
    ) -> None:
        """Load examples and learn TF-IDF with optional background questions."""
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

        # 0.20 rejects weak coverage-weighted similarities; 0.05 identifies
        # near-ties between different intent labels. These are initial heuristic
        # settings, not calibrated probabilities. Evaluate tuning on development
        # data; an independent test set is needed to establish generalisation.
        self.threshold = threshold
        self.margin = margin

        # Coverage must count only words learned from actual intent examples.
        self.known_words = {
            term
            for example in self.examples
            for term in self.vectoriser._terms(example)
            if " " not in term
        }

    def predict(self, text: str) -> IntentResult:
        """Predict the intent of a user message."""
        if not isinstance(text, str):
            raise TypeError("The user message must be a string.")
        if not text.strip():
            return IntentResult(None, 0.0, "unknown")

        words = {
            term
            for term in self.vectoriser._terms(text)
            if " " not in term
        }
        # CourtMate-specific heuristic: weight similarity by known-token coverage.
        # Penalise a tiny overlap with known intent vocabulary: a long unrelated
        # QA question containing "book" should not be a confident booking intent.
        coverage = (
            len(words & self.known_words) / len(words)
            if words else 0.0
        )

        # COMP3074 Lab 1 and Lecture 6 (Text Classification): similarity-based intent matching.
        matches = self.vectoriser.search(text, top_k=len(self.examples))
        # Compare the best example per label, not the top two examples overall;
        # two paraphrases of the same intent should not create a false ambiguity.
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
