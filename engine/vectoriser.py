
"""Text processing and TF-IDF calculations for CourtMate."""

import re
import math

from collections.abc import Sequence


# Find words in text while keeping contractions such as "don't".
WORD_PATTERN = re.compile(r"\b\w+(?:'\w+)?\b", flags=re.UNICODE)


class TfidfVectoriser:
    """Convert text into numbers so we can compare sentences."""

    def __init__(self, ngram_range: tuple[int, int] = (1, 2)) -> None:
        """Set the range of n-grams to use."""
        minimum, maximum = ngram_range

        if minimum < 1 or maximum < minimum:
            raise ValueError("Invalid n-gram range.")

        self.ngram_range = ngram_range

        # Store the information learned from training documents.
        self.idf_: dict[str, float] = {}
        self.documents_: list[str] = []
        self._fitted = False

    def _terms(self, text: str) -> list[str]:
        """Turn text into individual words and word pairs."""
        tokens = WORD_PATTERN.findall(text.casefold())
        terms = []

        # Create n-grams using the selected range.
        for n in range(self.ngram_range[0], self.ngram_range[1] + 1):
            for start in range(len(tokens) - n + 1):
                ngram = " ".join(tokens[start:start + n])
                terms.append(ngram)

        return terms

    def _term_frequencies(self, text: str) -> dict[str, int]:
        """Count how often each term appears in the text."""
        frequencies: dict[str, int] = {}

        for term in self._terms(text):
            frequencies[term] = frequencies.get(term, 0) + 1

        return frequencies

    def fit(self, documents: Sequence[str]) -> "TfidfVectoriser":
        """Learn how common each term is across the documents."""
        if isinstance(documents, str):
            raise TypeError("Pass a collection of documents, not a single string.")

        if not documents:
            raise ValueError("At least one document is required.")

        if not all(isinstance(doc, str) for doc in documents):
            raise TypeError("All documents must be strings.")

        self.documents_ = list(documents)

        document_frequencies: dict[str, int] = {}

        # Count the number of documents containing each term.
        for document in self.documents_:
            unique_terms = set(self._terms(document))

            for term in unique_terms:
                document_frequencies[term] = (
                    document_frequencies.get(term, 0) + 1
                )

        if not document_frequencies:
            raise ValueError("No usable terms found.")

        total_documents = len(self.documents_)

        # Calculate IDF using the formula from Lab 1.
        self.idf_ = {
            term: math.log(total_documents / frequency)
            for term, frequency in document_frequencies.items()
        }

        self._fitted = True
        return self
    
    def transform(self, texts: Sequence[str]) -> list[dict[str, float]]:
        """Convert text into TF-IDF weights using learned IDF values."""
        if isinstance(texts, str):
            raise TypeError("Pass a collection of texts, not a single string.")

        if not self._fitted:
            raise RuntimeError("Fit the vectoriser before transforming text.")

        if not all(isinstance(text, str) for text in texts):
            raise TypeError("All inputs must be strings.")

        vectors = []

        for text in texts:
            frequencies = self._term_frequencies(text)
            weights: dict[str, float] = {}

            for term, frequency in frequencies.items():
                # Ignore terms that were not in the training documents.
                idf = self.idf_.get(term)

                if idf is not None and idf > 0:
                    # Apply the TF-IDF formula from Lab 1.
                    tf = math.log(1 + frequency)
                    weights[term] = tf * idf

            vectors.append(weights)

        return vectors

    
    @staticmethod
    def cosine_similarity(
        vector_a: dict[str, float],
        vector_b: dict[str, float]
    ) -> float:
        """Calculate how similar two TF-IDF vectors are."""

        # Multiply matching term weights and add the results.
        dot_product = sum(
            weight * vector_b.get(term, 0.0)
            for term, weight in vector_a.items()
        )

        # Calculate the length of each vector.
        magnitude_a = math.sqrt(
            sum(weight ** 2 for weight in vector_a.values())
        )

        magnitude_b = math.sqrt(
            sum(weight ** 2 for weight in vector_b.values())
        )

        # Empty or zero weight vectors cannot be compared.
        if magnitude_a == 0 or magnitude_b == 0:
            return 0.0

        # Apply the cosine similarity formula from Lab 1.
        return dot_product / (magnitude_a * magnitude_b)

    def search(self, query: str, top_k: int = 3) -> list[tuple[int, float]]:
        """Find the indices and scores of the closest documents."""
        if not self._fitted:
            raise RuntimeError("Fit the vectoriser before searching.")

        if not isinstance(query, str):
            raise TypeError("The query must be a string.")

        if top_k < 1:
            raise ValueError("top_k must be at least 1.")

        # Convert the query and training documents into TF-IDF vectors.
        query_vector = self.transform([query])[0]
        document_vectors = self.transform(self.documents_)

        results = []

        # Keep document positions so the caller can look up intent labels.
        for index, vector in enumerate(document_vectors):
            score = self.cosine_similarity(query_vector, vector)

            if score > 0:
                results.append((index, score))

        # Show the strongest matches first.
        results.sort(key=lambda result: result[1], reverse=True)

        return results[:top_k]


    
