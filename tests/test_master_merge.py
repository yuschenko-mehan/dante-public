"""Tests for Master's ensemble merge (pure logic, no network). / Тести зводу ансамблю Майстра."""
import unittest

from dante.master import merge_diagnoses


class MasterMerge(unittest.TestCase):
    def test_empty_needs_claude(self):
        self.assertIn("Claude", merge_diagnoses([]))
        self.assertIn("Claude", merge_diagnoses(["", "   "]))

    def test_single_passthrough(self):
        self.assertEqual(merge_diagnoses(["one opinion"]), "one opinion")

    def test_multiple_picks_longest_and_notes_count(self):
        out = merge_diagnoses(["short", "a much longer and more detailed opinion"])
        self.assertIn("ансамбль 2", out)
        self.assertIn("longer and more detailed", out)


if __name__ == "__main__":
    unittest.main()
