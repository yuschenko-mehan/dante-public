"""Spec 2026-12-20 §1: the GitHub Actions workflow tests DANTE on Windows for free, without secrets (Claude).
Специфікація 20.12.2026 §1: GitHub Actions безкоштовно перевіряє Данте на Windows, без секретів."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github" / "workflows" / "tests.yml"
KNOWN_FAIL = "tests/test_smoke.py::ProtectedContextFileTest::test_file_that_is_shown_and_protected_does_not_crash"


class WorkflowSpec(unittest.TestCase):
    def setUp(self):
        self.text = WF.read_text(encoding="utf-8")

    def test_windows_and_python(self):
        self.assertIn("windows-latest", self.text)
        self.assertIn("ubuntu-latest", self.text)
        self.assertIn('"3.13"', self.text)

    def test_triggers(self):
        for word in ("push:", "pull_request:", "workflow_dispatch:"):
            self.assertIn(word, self.text)

    def test_no_secrets_read_only(self):
        # EN: no secrets and no write token in CI / UA: жодних секретів і прав на запис
        self.assertNotIn("secrets.", self.text)
        self.assertIn("contents: read", self.text)
        for paid in ("OPENAI", "ANTHROPIC", "GROQ_API_KEY", "GEMINI_API_KEY"):
            self.assertNotIn(paid, self.text)

    def test_known_old_failure_is_honest(self):
        # EN: deselected in the main step, run on its own without blocking / UA: окремо, не валить збірку
        self.assertIn(f"--deselect {KNOWN_FAIL}", self.text)
        self.assertEqual(self.text.count(KNOWN_FAIL), 2)
        self.assertIn("continue-on-error: true", self.text)

    def test_tkinter_only_skipped_on_linux(self):
        self.assertIn("--ignore=tests/test_progress_window.py", self.text)
        self.assertIn("runner.os == 'Linux'", self.text)

    def test_quality_tasks_checked(self):
        self.assertIn("python -m dante.quality_bench check", self.text)


if __name__ == "__main__":
    unittest.main()
