
"""Tests for CourtMate's TF-IDF vectoriser."""

import math
import unittest

from engine.vectoriser import TfidfVectoriser


class TestTfidfVectoriser(unittest.TestCase):
    """Check that the vectoriser produces correct results."""

    def setUp(self) -> None:
        """Create sample documents for each test."""
        self.documents = [
            "book badminton court",
            "cancel my booking",
            "check tennis availability"
        ]

        self.vectoriser = TfidfVectoriser()
        self.vectoriser.fit(self.documents)

    def test_tokenisation(self):
        """Check lowercase text and n-gram generation."""
        terms = self.vectoriser._terms("Book TENNIS!")

        self.assertEqual(
            terms,
            ["book", "tennis", "book tennis"]
        )

    def test_term_frequency(self):
        """Check that repeated terms are counted correctly."""
        counts = self.vectoriser._term_frequencies(
            "book tennis book tennis"
        )

        self.assertEqual(counts["book"], 2)
        self.assertEqual(counts["tennis"], 2)
        self.assertEqual(counts["book tennis"], 2)

    def test_idf(self):
        """Check IDF using the formula from Lab 1."""
        vectoriser = TfidfVectoriser().fit([
            "book tennis",
            "book badminton",
            "cancel booking"
        ])

        self.assertAlmostEqual(
            vectoriser.idf_["tennis"],
            math.log(3 / 1)
        )

        self.assertAlmostEqual(
            vectoriser.idf_["book"],
            math.log(3 / 2)
        )

    def test_tfidf_weight(self):
        """Check that TF and IDF are multiplied correctly."""
        vectoriser = TfidfVectoriser().fit([
            "book tennis",
            "book badminton",
            "cancel booking"
        ])

        vector = vectoriser.transform(["book tennis"])[0]

        expected = math.log(2) * math.log(3)

        self.assertAlmostEqual(vector["tennis"], expected)

    def test_cosine_identical_direction(self):
        """Parallel vectors should have similarity 1."""
        score = self.vectoriser.cosine_similarity(
            {"a": 1, "b": 2},
            {"a": 6, "b": 12}
        )

        self.assertAlmostEqual(score, 1.0)

    def test_cosine_no_overlap(self):
        """Vectors with no shared terms should score 0."""
        score = self.vectoriser.cosine_similarity(
            {"tennis": 1.0},
            {"badminton": 1.0}
        )

        self.assertEqual(score, 0.0)

    def test_cosine_symmetry(self):
        """Changing vector order should not change similarity."""
        a = {"book": 0.5, "tennis": 0.8}
        b = {"book": 0.7, "cancel": 0.4}

        similarity_ab = self.vectoriser.cosine_similarity(a, b)
        similarity_ba = self.vectoriser.cosine_similarity(b, a)

        self.assertAlmostEqual(similarity_ab, similarity_ba)

    def test_empty_vector(self):
        """An empty vector should return similarity 0."""
        score = self.vectoriser.cosine_similarity(
            {},
            {"book": 1.0}
        )

        self.assertEqual(score, 0.0)

    def test_search_ranking(self):
        """The most relevant document should rank first."""
        results = self.vectoriser.search("book badminton")

        self.assertEqual(results[0][0], 0)
        self.assertGreater(results[0][1], 0)

    def test_unknown_query(self):
        """Unknown words should not produce a match."""
        results = self.vectoriser.search(
            "pineapple spaceship"
        )

        self.assertEqual(results, [])

    def test_reject_string_input(self):
        """Reject a string instead of a collection of documents."""
        with self.assertRaises(TypeError):
            self.vectoriser.fit("book tennis")

        with self.assertRaises(TypeError):
            self.vectoriser.transform("book tennis")

    def test_empty_corpus(self):
        """Reject an empty training collection."""
        with self.assertRaises(ValueError):
            TfidfVectoriser().fit([])

    def test_single_document(self):
        """One document gives zero IDF with the Lab 1 formula."""
        vectoriser = TfidfVectoriser().fit(["book tennis"])

        self.assertEqual(
            vectoriser.search("book tennis"),
            []
        )

    def test_search_before_fit(self):
        """Searching before training should raise an error."""
        vectoriser = TfidfVectoriser()

        with self.assertRaises(RuntimeError):
            vectoriser.search("book tennis")


if __name__ == "__main__":
    unittest.main()
