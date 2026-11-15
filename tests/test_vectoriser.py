"""Deterministic tests for the Lab 1 TF-IDF implementation."""

import math
import unittest

from engine.vectoriser import TfidfVectoriser, cosine_similarity


class CosineSimilarityTests(unittest.TestCase):
    def test_lab_one_parallel_vectors_have_similarity_one(self):
        # Lab 1 task 1: q=[1,2,0,...] and d1=[6,12,0,...].
        query = {"t1": 1, "t2": 2}
        document = {"t1": 6, "t2": 12}
        self.assertAlmostEqual(cosine_similarity(query, document), 1.0)

    def test_lab_one_nonoverlapping_vectors_have_similarity_zero(self):
        self.assertEqual(cosine_similarity({"t1": 1, "t2": 2}, {"t3": 1}), 0.0)

    def test_zero_vector_is_safe(self):
        self.assertEqual(cosine_similarity({}, {"book": 1}), 0.0)


class VectoriserTests(unittest.TestCase):
    def setUp(self):
        self.docs = [
            "book a badminton court",
            "cancel my booking",
            "book a tennis court",
        ]
        self.vectoriser = TfidfVectoriser().fit(self.docs)

    def test_idf_matches_lab_one_unsmoothed_formula(self):
        # 'badminton' occurs in 1 of 3 documents.
        self.assertAlmostEqual(self.vectoriser.idf_["badminton"], math.log(3 / 1))
        # 'book' occurs in 2 of 3 documents.
        self.assertAlmostEqual(self.vectoriser.idf_["book"], math.log(3 / 2))

    def test_repeated_term_uses_log_one_plus_frequency(self):
        model = TfidfVectoriser((1, 1)).fit(["alpha alpha beta", "beta gamma"])
        # beta is present in both documents, so its IDF is zero.
        self.assertEqual(model.idf_["beta"], 0.0)
        self.assertAlmostEqual(math.log1p(2) * model.idf_["alpha"],
                               math.log(3) * math.log(2))
        # With beta having zero weight, the first document is only 'alpha'.
        self.assertEqual(model.transform("alpha alpha beta"), {"alpha": 1.0})

    def test_vectors_have_unit_length(self):
        vector = self.vectoriser.transform("book badminton court")
        self.assertAlmostEqual(sum(value ** 2 for value in vector.values()), 1.0)

    def test_best_match_is_badminton(self):
        matches = self.vectoriser.search("book badminton", top_k=3)
        self.assertEqual(matches[0][0], 0)
        self.assertGreater(matches[0][1], matches[1][1])

    def test_negation_is_kept(self):
        model = TfidfVectoriser().fit(["not tennis", "tennis available"])
        self.assertIn("not", model.idf_)
        self.assertIn("not tennis", model.idf_)
        self.assertEqual(model.search("not tennis")[0][0], 0)

    def test_unknown_and_empty_queries_return_no_match(self):
        self.assertEqual(self.vectoriser.search("elephant constellation"), [])
        self.assertEqual(self.vectoriser.search(""), [])
        self.assertEqual(self.vectoriser.similarities(""), [0.0] * len(self.docs))

    def test_fit_required(self):
        with self.assertRaises(RuntimeError):
            TfidfVectoriser().transform("hello")

    def test_empty_corpus_rejected(self):
        with self.assertRaises(ValueError):
            TfidfVectoriser().fit([])
        with self.assertRaises(ValueError):
            TfidfVectoriser().fit(["", "   "])

    def test_refit_replaces_old_vocabulary(self):
        model = TfidfVectoriser((1, 1)).fit(["badminton", "tennis"])
        model.fit(["football", "volleyball"])
        self.assertNotIn("badminton", model.idf_)
        self.assertIn("football", model.idf_)


if __name__ == "__main__":
    unittest.main()
