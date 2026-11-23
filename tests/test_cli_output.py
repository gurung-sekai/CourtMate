"""Regression for Unicode QA answers on legacy redirected output."""

import os
import subprocess
import sys
import unittest
from pathlib import Path

from engine.qa_retriever import QARetriever


ROOT = Path(__file__).resolve().parents[1]


class TestCLIOutput(unittest.TestCase):
    def test_redirected_cp1252_stdout_does_not_crash_on_unicode_answer(self):
        question = "where does the word baptism come from"
        qa = QARetriever(ROOT / "data" / "COMP3074-CW1-Dataset.csv")
        answer = qa.search(question).answer
        with self.assertRaises(UnicodeEncodeError):
            answer.encode("cp1252", errors="strict")

        result = subprocess.run(
            [sys.executable, str(ROOT / "main.py")],
            input=f"my name is Alex\n{question}\nexit\n".encode("ascii"),
            capture_output=True,
            env={**os.environ, "PYTHONIOENCODING": "cp1252:strict"},
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr.decode("cp1252", errors="replace"))
        self.assertIn(answer.encode("cp1252", errors="replace"), result.stdout)
        self.assertIn(b"Goodbye", result.stdout)
        self.assertNotIn(b"UnicodeEncodeError", result.stderr)


if __name__ == "__main__":
    unittest.main()
