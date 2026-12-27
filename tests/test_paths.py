"""Spec (Claude, 26.12.2026): Dante's root folder is not tied to drive C:.
DANTE_ROOT wins; otherwise the root is found from where the repo sits, so C:\\DANTE moved to
E:\\DANTE (a new disk) keeps working without code changes.
Специфікація: корінь Данте не прив'язаний до диска C:. Спершу DANTE_ROOT, інакше корінь
визначається за місцем репозиторію, тож перенесення C:\\DANTE на E:\\DANTE не потребує правок коду."""
import importlib.util
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dante import paths as P

REPO = Path(__file__).resolve().parents[1]


def load_script(name):
    spec = importlib.util.spec_from_file_location(name.replace(".py", "") + "_under_test", REPO / name)
    mod = importlib.util.module_from_spec(spec)
    with mock.patch("urllib.request.urlopen", side_effect=AssertionError("import must not download")):
        spec.loader.exec_module(mod)
    return mod


class FindRoot(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        # EN: resolve() turns a Windows short name (C:\Users\RUNNER~1, KAB212~1) into the long one, as
        #     root_for_script does, so both sides of a comparison name the folder the same way.
        # UA: resolve() перетворює коротке ім'я Windows (RUNNER~1, KAB212~1) на довге, як root_for_script,
        #     тож обидві сторони порівняння називають теку однаково.
        self.d = Path(self.tmp.name).resolve()

    def tearDown(self):
        self.tmp.cleanup()

    def make_layout(self, root: Path) -> Path:
        repo = root / "dante"
        (repo / "dante").mkdir(parents=True)
        (repo / "dante" / "__init__.py").write_text("", encoding="utf-8")
        (root / "outbox").mkdir()
        return repo

    def test_env_wins(self):
        self.assertEqual(P.find_root(self.d, {"DANTE_ROOT": r"E:\DANTE"}), Path(r"E:\DANTE"))

    def test_env_quotes_and_spaces_trimmed(self):
        self.assertEqual(P.find_root(self.d, {"DANTE_ROOT": ' "E:\\DANTE" '}), Path("E:\\DANTE"))

    def test_empty_env_ignored(self):
        repo = self.make_layout(self.d / "NEW")
        self.assertEqual(P.find_root(repo, {"DANTE_ROOT": "  "}), self.d / "NEW")

    def test_root_follows_the_repo_to_a_new_disk(self):
        repo = self.make_layout(self.d / "E" / "DANTE")
        self.assertEqual(P.find_root(repo, {}), self.d / "E" / "DANTE")

    def test_worktree_under_wt_finds_the_real_root(self):
        root = self.d / "DANTE"
        self.make_layout(root)
        wt = root / "_wt" / "fix-1"
        wt.mkdir(parents=True)
        self.assertEqual(P.find_root(wt, {}), root)

    def test_no_markers_falls_back_to_the_folder_above_the_repo(self):
        repo = self.d / "x" / "dante"
        repo.mkdir(parents=True)
        self.assertEqual(P.find_root(repo, {}), self.d / "x")

    def test_script_copied_into_root(self):
        root = self.d / "DANTE"
        self.make_layout(root)
        self.assertEqual(P.root_for_script(root / "knyaz_guard.py", {}), root)

    def test_script_inside_repo(self):
        root = self.d / "DANTE"
        repo = self.make_layout(root)
        self.assertEqual(P.root_for_script(repo / "knyaz_guard.py", {}), root)

    def test_script_env_wins(self):
        self.assertEqual(P.root_for_script(self.d / "a.py", {"DANTE_ROOT": "D:\\X"}), Path("D:\\X"))

    def test_module_root_matches_find_root(self):
        self.assertEqual(P.ROOT, P.find_root())


class ModulesUseTheRoot(unittest.TestCase):
    """EN: no code line names the drive; docs and comments may still say C:\\DANTE as an example.
    UA: жоден рядок коду не називає диск; документація й коментарі можуть згадувати C:\\DANTE як приклад."""

    CODE = re.compile(r'''(Path\(\s*r?["']C:\\+DANTE|r?["'][^"'\n]*C:\\+DANTE[^"'\n]*["']\s*(\)|$|,|\+|/))''', re.I)

    def offenders(self, files):
        bad = []
        for f in files:
            in_doc = False
            for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                s = line.strip()
                if s.count('"""') == 1:
                    in_doc = not in_doc
                    continue
                if in_doc or s.startswith("#") or '"""' in s:
                    continue
                code = s.split("  #", 1)[0]
                if "add_argument" in code or "help=" in code:
                    continue                    # help text only / лише текст довідки
                if self.CODE.search(code):
                    bad.append(f"{f.name}:{n}: {s[:100]}")
        return bad

    def test_package(self):
        files = [f for f in (REPO / "dante").glob("*.py") if not f.name.startswith("test_") and f.name != "train.py"]
        self.assertEqual(self.offenders(files), [])

    def test_root_scripts(self):
        names = ["knyaz_guard.py", "knyaz_update4.py", "restart_pult.py", "capacity_run.py", "diag_git.py",
                 "diag_update.py", "model_watch_run.py", "github_update.py", "scan_all.py"]
        self.assertEqual(self.offenders([REPO / n for n in names]), [])

    def test_batch_files_use_dante_root(self):
        bad = []
        for f in list(REPO.glob("*.cmd")) + list(REPO.glob("*.ps1")):
            for n, line in enumerate(f.read_text(encoding="utf-8-sig").splitlines(), 1):
                s = line.strip()
                if s.lower().startswith(("rem ", "#")) or 'set "DANTE_ROOT=C:\\DANTE"' in s or '"C:\\DANTE" }' in s:
                    continue
                if re.search(r"C:\\DANTE", s, re.I):
                    bad.append(f"{f.name}:{n}: {s[:100]}")
        self.assertEqual(bad, [])


class RootScriptsFollowTheRoot(unittest.TestCase):
    def test_guard_and_updater_use_env_root(self):
        with mock.patch.dict("os.environ", {"DANTE_ROOT": r"E:\DANTE"}):
            g = load_script("knyaz_guard.py")
            u = load_script("knyaz_update4.py")
        self.assertEqual(Path(g.PKG), Path(r"E:\DANTE") / "dante")
        self.assertEqual(Path(g.OUT), Path(r"E:\DANTE") / "outbox")
        self.assertEqual(u.BASE, Path(r"E:\DANTE"))
        self.assertEqual(u.PKG, Path(r"E:\DANTE") / "dante")

    def test_without_env_the_root_is_above_the_repo(self):
        with mock.patch.dict("os.environ", {"DANTE_ROOT": ""}):
            u = load_script("knyaz_update4.py")
        self.assertEqual(u.BASE, REPO.parent)


if __name__ == "__main__":
    unittest.main()
