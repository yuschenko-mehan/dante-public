"""Tests for release version bump (pure logic). / Тести підняття версії релізу."""
import unittest

from dante.release import bump_version


class ReleaseBump(unittest.TestCase):
    def test_patch_bump(self):
        self.assertEqual(bump_version("0.4.4"), "0.4.5")
        self.assertEqual(bump_version("1.0.9"), "1.0.10")
        self.assertEqual(bump_version(" 2.3.0 "), "2.3.1")

    def test_unknown_format_unchanged(self):
        self.assertEqual(bump_version("abc"), "abc")
        self.assertEqual(bump_version(""), "")


if __name__ == "__main__":
    unittest.main()
