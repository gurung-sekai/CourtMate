"""Text processing and TF-IDF calculations for CourtMate."""

import re
import math
from collections.abc import Sequence

WORD_PATTERN = re.compile(r"\b\w+(?:'\w+)?\b", flags=re.UNICODE)

class TfidfVectoriser:
    """Convert text into numerical weights for comparing sentences."""

    def __init__(self, ngram_range: tuple[int, int] = (1, 2)) -> None:
        minimum, maximum = ngram_range
        if minimum < 1 or maximum < minimum:
            raise ValueError("Invalid n-gram range.")
        self.ngram_range = ngram_range
        self.idf_: dict[str, float] = {}
        self.documents_: list[str] = []
        self._fitted = False

    def _terms(self, text: str) -> list[str]:
        """Turn text into individual words and word pairs."""
        # Casefold removes casing differences; bigrams keep local word order
        # (e.g. "book court") without building a full language model.
        tokens = WORD_PATTERN.findall(text.casefold())
        terms = []
        for n in range(self.ngram_range[0], self.ngram_range[1] + 1):
            for start in range(len(tokens) - n + 1):
                terms.append(" ".join(tokens[start:start + n]))
        return terms

    def _term_frequencies(self, text: str) -> dict[str, int]:
        """Count how often each term appears."""
        frequencies: dict[str, int] = {}
        for term in self._terms(text):
            frequencies[term] = frequencies.get(term, 0) + 1
        return frequencies

    def fit(
        self,
        documents: Sequence[str],
        background_documents: Sequence[str] = ()
    ) -> "TfidfVectoriser":
        """Learn IDF from documents plus optional background texts."""
        if isinstance(documents, str) or isinstance(background_documents, str):
            raise TypeError("Pass a collection of strings, not a single string.")

        training = list(documents)
        background = list(background_documents)
        if not training:
            raise ValueError("At least one document is required.")
        if not all(isinstance(d, str) for d in training + background):
            raise TypeError("All documents must be strings.")

        # QA questions expand the IDF reference corpus so common conversational
        # words are not overvalued in the small intent-training corpus. Only
        # intent examples remain searchable; QA is routed separately.
        corpus = training + background
        document_frequencies: dict[str, int] = {}
        for document in corpus:
            # Document frequency counts presence, not repetitions in one text.
            for term in set(self._terms(document)):
                document_frequencies[term] = (
                    document_frequencies.get(term, 0) + 1
                )
        if not document_frequencies:
            raise ValueError("No usable terms found.")

        total_documents = len(corpus)
        # Lecture 4 (L4): IDF(t) = log(N / df(t)); ubiquitous words have zero weight.
        # Both TF and IDF use natural logs rather than base 10. A consistent
        # change of base scales all weights equally and leaves cosine unchanged.
        new_idf = {
            term: math.log(total_documents / frequency)
            for term, frequency in document_frequencies.items()
        }
        self.documents_ = training
        self.idf_ = new_idf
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
                idf = self.idf_.get(term)
                # TF(t,d) = ln(1 + count(t,d)); multiplying by IDF dampens
                # repetition and emphasises distinctive terms. Ignore unseen terms.
                if idf is not None and idf > 0:
                    weights[term] = math.log(1 + frequency) * idf
            vectors.append(weights)
        return vectors

    @staticmethod
    def cosine_similarity(
        vector_a: dict[str, float],
        vector_b: dict[str, float]
    ) -> float:
        """Calculate cosine similarity between sparse vectors."""
        # COMP3074 Lab 1 (Representation and Similarity Search): cosine similarity.
        # Cosine = dot(a,b) / (||a|| ||b||), reducing length dependence.
        # Sparse dictionaries avoid constructing dense vectors for every word.
        dot_product = sum(
            weight * vector_b.get(term, 0.0)
            for term, weight in vector_a.items()
        )
        magnitude_a = math.sqrt(sum(w ** 2 for w in vector_a.values()))
        magnitude_b = math.sqrt(sum(w ** 2 for w in vector_b.values()))
        if magnitude_a == 0 or magnitude_b == 0:
            return 0.0
        return dot_product / (magnitude_a * magnitude_b)

    def search(self, query: str, top_k: int = 3) -> list[tuple[int, float]]:
        """Find the indices and scores of the closest documents."""
        if not self._fitted:
            raise RuntimeError("Fit the vectoriser before searching.")
        if not isinstance(query, str):
            raise TypeError("The query must be a string.")
        if top_k < 1:
            raise ValueError("top_k must be at least 1.")

        query_vector = self.transform([query])[0]
        document_vectors = self.transform(self.documents_)
        results = []
        for index, vector in enumerate(document_vectors):
            score = self.cosine_similarity(query_vector, vector)
            if score > 0:
                results.append((index, score))
        results.sort(key=lambda result: result[1], reverse=True)
        return results[:top_k]
