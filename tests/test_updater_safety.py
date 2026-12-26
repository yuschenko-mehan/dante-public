"""Spec (Claude, 26.12.2026): the self-updater never loses the original files.
- a repeated or failed install keeps the first backup (the true original), it does not overwrite it;
- an install that breaks halfway puts the old files back and reports "install-failed";
- `update rollback` picks the newest backup by version number (2026.12.17.10 after 2026.12.17.9), not by text.
Специфікація: самооновлення ніколи не губить старі файли; відкат бере найновішу копію за номером версії."""
import hashlib
import io
import os
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dante import updater as U  # noqa: E402

VER = "2099.1.1.1"


def make_zip(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, body in files.items():
            z.writestr(name, body)
    return buf.getvalue()


ZIP = make_zip({"dante/a.py": "new a", "dante/b.py": "new b"})
SHA = hashlib.sha256(ZIP).hexdigest().encode()


def fj(url):
    base = U.TRUSTED + f"v{VER}/"
    return {"tag_name": f"v{VER}", "assets": [
        {"name": f"dante-{VER}.zip", "browser_download_url": base + f"dante-{VER}.zip"},
        {"name": f"dante-{VER}.zip.sha256", "browser_download_url": base + f"dante-{VER}.zip.sha256"}]}


def fb(url):
    return SHA if url.endswith(".sha256") else ZIP


class UpdaterSafety(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = Path(self.tmp.name)
        (self.app / "dante").mkdir()
        for n in ("a", "b"):
            (self.app / "dante" / f"{n}.py").write_text(f"old {n}", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, n):
        return (self.app / "dante" / f"{n}.py").read_text(encoding="utf-8")

    def test_repeated_install_keeps_the_original_backup(self):
        bak = self.app / "update-backup" / "1.0"
        U.install(ZIP, self.app, bak)
        U.install(ZIP, self.app, bak)  # second run: files on disk are already new / на диску вже нові
        self.assertEqual((bak / "dante" / "a.py").read_text(encoding="utf-8"), "old a")
        U.rollback(self.app, bak)
        self.assertEqual((self.read("a"), self.read("b")), ("old a", "old b"))

    def test_half_written_install_is_rolled_back(self):
        real_write = Path.write_bytes
        calls = {"n": 0}

        def flaky(path, data):
            if path.name == "b.py" and "update-backup" not in path.parts and calls["n"] == 0:
                calls["n"] += 1
                raise OSError("disk full")  # only the first write of b.py fails / падає лише перший запис b.py
            return real_write(path, data)

        with mock.patch.object(Path, "write_bytes", flaky):
            res = U.run_update(self.app, "1.0", install_now=True, fetch_json=fj, fetch_bytes=fb)
        self.assertEqual(res, "install-failed")
        self.assertEqual(calls["n"], 1)
        self.assertEqual((self.read("a"), self.read("b")), ("old a", "old b"))

    def test_latest_backup_compares_versions_as_numbers(self):
        root = self.app / "update-backup"
        self.assertIsNone(U.latest_backup(root))
        for i, name in enumerate(["2026.12.17.10", "2026.12.17.9", "2026.12.2.1"]):
            d = root / name
            d.mkdir(parents=True)
            t = time.time() - 1000 + i  # mtime alone would pick the wrong one / за часом обралась би не та
            os.utime(d, (t, t))
        self.assertEqual(U.latest_backup(root).name, "2026.12.17.10")

    def test_cli_rollback_uses_the_newest_version(self):
        from dante import cli
        root = self.app / "update-backup"
        for name, body in (("2026.12.17.9", "from 9"), ("2026.12.17.10", "from 10")):
            (root / name / "dante").mkdir(parents=True)
            (root / name / "dante" / "a.py").write_text(body, encoding="utf-8")
        with mock.patch("sys.stdout", new=io.StringIO()):
            code = cli.main(["update", "rollback", "--app-dir", str(self.app)])
        self.assertEqual(code, 0)
        self.assertEqual(self.read("a"), "from 10")



class KeepLocalState(unittest.TestCase):
    """An update must not replace what this PC wrote for itself (its hardware, window place, contest counter,
    lessons). Оновлення не замінює місцевий стан цього ПК."""

    def test_local_state_files_survive_an_update(self):
        names = ["lessons.json", "idle.json", "contest.json", "contest-usage.json", "critic.json", "ui.json",
                 "progress-pos.json", "hw.json", "train.last"]
        with tempfile.TemporaryDirectory() as d:
            app = Path(d)
            for n in names:
                (app / n).write_text("mine", encoding="utf-8")
            z = make_zip({**{n: "author's" for n in names}, "dante/a.py": "new"})
            written = U.install(z, app, app / "update-backup" / "1.0")
            self.assertEqual(written, ["dante/a.py"])
            for n in names:
                self.assertEqual((app / n).read_text(encoding="utf-8"), "mine", n)


if __name__ == "__main__":
    unittest.main()
