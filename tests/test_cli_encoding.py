"""Exercise the real CLI with a legacy Windows output encoding."""

import os
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]


class TestCLIEncoding(unittest.TestCase):
    """Unicode knowledge answers must not crash redirected stdout."""

    def test_legacy_stdout_encoding(self):
        env = dict(os.environ, PYTHONIOENCODING="cp1252:strict")
        result = subprocess.run(
            [sys.executable, str(ROOT / "main.py")],
            input="Bell\nwhere does the word baptism come from\nexit\n",
            encoding="cp1252",
            env=env,
            capture_output=True,
            cwd=ROOT,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("UnicodeEncodeError", result.stderr)
        self.assertIn("baptism", result.stdout.casefold())
        self.assertIn("Goodbye", result.stdout)


if __name__ == "__main__":
    unittest.main()
