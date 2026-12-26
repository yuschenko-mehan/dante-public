"""Spec (Claude, 26.12.2026): the laptop updater (knyaz_update4.py) keeps the laptop's own files and refreshes
the scripts the guard runs from C:\\DANTE. Importing it does nothing (no download, no file writes).
Специфікація: оновлювач ноутбука лишає власні файли ноутбука і оновлює скрипти сторожа в C:\\DANTE."""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


def load():
    spec = importlib.util.spec_from_file_location("knyaz_update4_under_test", ROOT / "knyaz_update4.py")
    mod = importlib.util.module_from_spec(spec)
    with mock.patch("urllib.request.urlopen", side_effect=AssertionError("import must not download")):
        spec.loader.exec_module(mod)
    return mod


class KnyazUpdate(unittest.TestCase):
    def setUp(self):
        self.K = load()
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_import_does_nothing(self):
        self.assertEqual(self.K.L, [])

    def test_secrets_never_copied(self):
        for rel in ["keys.txt", "instance.txt", "sub/keys.txt"]:
            self.assertFalse(self.K.should_copy(rel, self.d / rel), rel)

    def test_local_state_kept_when_present_written_when_missing(self):
        for name in ["lessons.json", "idle.json", "ui.json", "hw.json", "contest-usage.json", "train.last"]:
            dst = self.d / name
            self.assertTrue(self.K.should_copy(name, dst), name + " missing -> write")
            dst.write_text("mine", encoding="utf-8")
            self.assertFalse(self.K.should_copy(name, dst), name + " present -> keep")

    def test_code_and_junk(self):
        (self.d / "dante").mkdir()
        (self.d / "dante" / "llm.py").write_text("old", encoding="utf-8")
        self.assertTrue(self.K.should_copy("dante/llm.py", self.d / "dante" / "llm.py"))
        for junk in ["", "dante/", ".git/config", "dante/__pycache__/x.pyc"]:
            self.assertFalse(self.K.should_copy(junk, self.d / "x"), junk)

    def test_refresh_base_scripts(self):
        pkg, base = self.d / "dante", self.d
        pkg.mkdir()
        (pkg / "knyaz_update4.py").write_text("new updater", encoding="utf-8")
        (pkg / "knyaz_guard.py").write_text("new guard", encoding="utf-8")
        (base / "knyaz_guard.py").write_text("old guard", encoding="utf-8")
        self.assertEqual(self.K.refresh_base_scripts(pkg, base), ["knyaz_update4.py", "knyaz_guard.py"])
        self.assertEqual((base / "knyaz_update4.py").read_text(encoding="utf-8"), "new updater")
        self.assertEqual((base / "knyaz_guard.py").read_text(encoding="utf-8"), "new guard")

    def test_keep_list_matches_main_updater(self):
        sys.path.insert(0, str(ROOT))
        from dante import updater as U
        missing = (U.KEEP - {"keys.txt"}) - self.K.KEEP_IF_PRESENT - self.K.KEEP
        self.assertEqual(missing, set(), "laptop updater must keep what dante/updater.py keeps")

    def test_installer_puts_updater_next_to_guard(self):
        ps1 = (ROOT / "install_knyaz.ps1").read_text(encoding="utf-8-sig")
        self.assertIn('Copy-Item (Join-Path $PKG "knyaz_update4.py") (Join-Path $BASE "knyaz_update4.py")', ps1)


if __name__ == "__main__":
    unittest.main()
