"""Tests for the railway (quota-aware track selection, no network). / Тести залізниці."""
import tempfile
import unittest
from pathlib import Path

from dante.railway import is_open, mark_exhausted, open_tracks


class Railway(unittest.TestCase):
    def test_cooldown_then_reopens(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "r.json"
            self.assertTrue(is_open("groq", now=1000, path=p))
            mark_exhausted("groq", now=1000, cooldown_s=60, path=p)
            self.assertFalse(is_open("groq", now=1030, path=p))  # still cooling
            self.assertTrue(is_open("groq", now=1100, path=p))   # cooldown passed

    def test_open_tracks_skips_cooled_and_caps_k(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "r.json"
            mark_exhausted("gemini", now=1000, cooldown_s=3600, path=p)
            tracks = open_tracks(["gemini", "groq", "nemotron", "glm"], k=2, now=1000, path=p)
            self.assertEqual(tracks, ["groq", "nemotron"])  # gemini skipped, capped at 2

    def test_all_open_when_no_state(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "r.json"
            self.assertEqual(open_tracks(["a", "b"], k=5, now=1, path=p), ["a", "b"])


if __name__ == "__main__":
    unittest.main()
