"""Spec (Claude, 26.12.2026): protected paths hold the way Windows names files.
On NTFS ".GIT", ".git." and ".git" are one folder, so a model must not slip past protection by changing case or
adding a trailing dot; "--protect tests\\x.py" typed on Windows protects tests/x.py; a colon (drive or hidden
NTFS stream) is refused anywhere in a path; a link inside the project cannot lead into a protected folder.
Специфікація: захищені шляхи тримаються так, як імена файлів порівнює Windows."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dante.workspace import UnsafePathError, Workspace  # noqa: E402


class ProtectLikeWindows(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.ws = Workspace(self.root, (".env", ".git", "keys.txt", "tests"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_case_and_trailing_dots_do_not_bypass(self):
        for bad in [".GIT/hooks/pre-commit", ".Git/config", ".git./config", ".git /config", "KEYS.TXT",
                    "keys.txt.", "Tests/test_a.py", "./tests/test_a.py", ".ENV"]:
            with self.assertRaises(UnsafePathError, msg=bad):
                self.ws.resolve(bad)

    def test_ordinary_names_still_allowed(self):
        for ok in ["app.py", "src/tests_helper.py", "gitignore.txt", "my.env.example", "docs/keys.txt.md"]:
            self.ws.resolve(ok)

    def test_windows_style_protect_argument(self):
        ws = Workspace(self.root, ("tests\\test_a.py", "lib\\"))
        for bad in ["tests/test_a.py", "tests\\test_a.py", "lib/x.py"]:
            with self.assertRaises(UnsafePathError, msg=bad):
                ws.resolve(bad)
        ws.resolve("tests/test_b.py")

    def test_colon_anywhere_is_refused(self):
        for bad in ["app.py:hidden", "src/app.py:$DATA", "src/C:x.py"]:
            with self.assertRaises(UnsafePathError, msg=bad):
                self.ws.resolve(bad)

    @unittest.skipUnless(hasattr(os, "symlink"), "no symlinks")
    def test_link_into_protected_folder_is_refused(self):
        (self.root / ".git").mkdir()
        try:
            (self.root / "innocent").symlink_to(self.root / ".git", target_is_directory=True)
        except OSError:
            self.skipTest("symlinks not permitted here / посилання тут заборонені")
        with self.assertRaises(UnsafePathError):
            self.ws.resolve("innocent/config")


if __name__ == "__main__":
    unittest.main()
