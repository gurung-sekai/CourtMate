
"""Find answers in the coursework QA dataset."""

import csv
from dataclasses import dataclass
from pathlib import Path

from engine.vectoriser import TfidfVectoriser


@dataclass(frozen=True)
class QAResult:
    """Store a question, answer and similarity score."""

    question: str
    answer: str
    score: float


class QARetriever:
    """Find answers using TF-IDF."""

    def __init__(
        self,
        dataset_path: str | Path,
        threshold: float = 0.55
    ) -> None:
        """Load questions and prepare them for searching."""

        with open(dataset_path, newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)

            if not {"Question", "Answer"}.issubset(reader.fieldnames or []):
                raise ValueError("Missing Question or Answer column.")

            self.records = [
                row for row in reader
                if row["Question"].strip() and row["Answer"].strip()
            ]

        if not self.records:
            raise ValueError("No valid questions were found.")

        # The 0.55 threshold is a development heuristic.
        # Tune on development data before independent testing.
        self.threshold = threshold

        # Build a TF-IDF index of the questions.
        questions = [row["Question"] for row in self.records]

        self.vectoriser = TfidfVectoriser()
        self.vectoriser.fit(questions)

        # Reuse cached question vectors.
        self.question_vectors = self.vectoriser.transform(questions)

    def search(self, query: str) -> QAResult | None:
        """Return the closest answer if its score is high enough."""

        if not isinstance(query, str):
            raise TypeError("The query must be a string.")

        if not query.strip():
            return None

        query_vector = self.vectoriser.transform([query])[0]

        best_index = None
        best_score = 0.0

        # COMP3074 Lab 1, Task 8: question answering via similarity retrieval.
        # Compare the input with all dataset questions.
        for index, vector in enumerate(self.question_vectors):
            score = self.vectoriser.cosine_similarity(
                query_vector, vector
            )

            if score > best_score:
                best_index = index
                best_score = score

            elif score == best_score and best_index is not None:
                # Prefer the longer answer for duplicate questions.
                current_answer = self.records[index]["Answer"]
                previous_answer = self.records[best_index]["Answer"]

                if len(current_answer) > len(previous_answer):
                    best_index = index

        # Reject weak matches.
        if best_index is None or best_score < self.threshold:
            return None

        record = self.records[best_index]

        return QAResult(
            question=record["Question"],
            answer=record["Answer"],
            score=best_score
        )
