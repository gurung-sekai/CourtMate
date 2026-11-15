"""Tests for CourtMate's question-answering system."""

import unittest
from pathlib import Path

from engine.qa_retriever import QARetriever


class TestQARetriever(unittest.TestCase):
    """Check that the QA dataset returns relevant answers."""

    @classmethod
    def setUpClass(cls):
        """Load the dataset once for all tests."""
        project_root = Path(__file__).resolve().parents[1]
        dataset = project_root / "data" / "COMP3074-CW1-Dataset.csv"
        cls.retriever = QARetriever(dataset)

    def test_checkpoint_question(self):
        """Find the answer to the lecturer's example question."""
        result = self.retriever.search("What are stocks and bonds?")

        self.assertIsNotNone(result)
        self.assertIn("stocks and bonds", result.question.lower())
        self.assertTrue(result.answer.strip())

    def test_paraphrased_question(self):
        """Recognise a different phrasing of a stored question."""
        result = self.retriever.search("Could you explain stocks and bonds?")

        self.assertIsNotNone(result)


if __name__ == "__main__":
    unittest.main()
