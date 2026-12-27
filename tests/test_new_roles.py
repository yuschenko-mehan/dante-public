"""Tests for the four new roles and the model profiles (27.12.2026): Librarian, Mentor, Documentarian,
Language editor. No network, no Ollama, no models: embeddings and LLMs are fakes.
Тести чотирьох нових ролей і профілів моделей: без мережі, Ollama й моделей."""
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from dante import docs_check, library, mentor, model_profiles, uk_editor
from dante.edits import FileEdit
from dante.llm import LLMResponse
from dante.workspace import Workspace

REPO = Path(__file__).resolve().parents[1]


def fake_embedder(texts):
    """2-d 'meaning': does the text speak about tests or about the web form?"""
    out = []
    for t in texts:
        low = t.lower()
        out.append([1.0 if ("тест" in low or "test" in low) else 0.0,
                    1.0 if ("форм" in low or "form" in low) else 0.0])
    return out


class LibrarianTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        (self.d / "src").mkdir()
        (self.d / "src" / "a.md").write_text("Веб-форма показує кнопку STOP.\n\nФорма працює на 127.0.0.1.",
                                             encoding="utf-8")
        (self.d / "src" / "b.py").write_text("def run_tests():\n    '''run the unit tests'''\n", encoding="utf-8")
        (self.d / "src" / "keys.txt").write_text("GEMINI_API_KEY=AIzaSECRETSECRETSECRETSECRETSECRET12", encoding="utf-8")
        (self.d / "src" / "c.md").write_text("token = ghp_abcdefghijklmnopqrstuvwxyz123456", encoding="utf-8")
        les = {"lessons": [{"id": "L001", "date": "2026-12-01", "source": "self", "tags": ["tests", "unittest"],
                            "mistake": "deleted asserts", "rule": "never weaken tests to pass", "seen": 2}]}
        (self.d / "lessons.json").write_text(json.dumps(les), encoding="utf-8")
        self.idx = self.d / "lib" / "index.json"

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, embedder=None):
        lib = library.Library(self.idx, embedder)
        stats = lib.build([self.d / "src"], lessons_path=self.d / "lessons.json", base=self.d)
        lib.save()
        return lib, stats

    def test_secrets_never_indexed(self):
        lib, _ = self.build()
        blob = json.dumps([c.text for c in lib.chunks], ensure_ascii=False)
        self.assertNotIn("AIzaSECRET", blob)
        self.assertNotIn("ghp_abcdef", blob)
        self.assertNotIn("keys.txt", " ".join(c.source for c in lib.chunks))

    def test_word_search_without_embeddings(self):
        lib, stats = self.build()
        self.assertEqual(stats["embedded"], 0)
        hits = lib.search("кнопка STOP веб-форма", k=3)
        self.assertTrue(hits)
        self.assertEqual(hits[0][1].source, "src/a.md")

    def test_lessons_are_searchable(self):
        lib, _ = self.build()
        hits = lib.search("weaken tests", k=2)
        self.assertEqual(hits[0][1].kind, "lesson")
        self.assertIn("L001", hits[0][1].id)

    def test_meaning_search_with_embeddings(self):
        lib, stats = self.build(fake_embedder)
        self.assertGreater(stats["embedded"], 0)
        hits = lib.search("форма", k=1)
        self.assertEqual(hits[0][1].source, "src/a.md")

    def test_incremental_and_removal(self):
        self.build()
        lib = library.Library(self.idx)
        stats = lib.build([self.d / "src"], base=self.d)
        self.assertEqual(stats["files_changed"], 0)
        (self.d / "src" / "b.py").unlink()
        stats = lib.build([self.d / "src"], base=self.d)
        self.assertGreater(stats["removed"], 0)
        self.assertFalse(any(c.source == "src/b.py" for c in lib.chunks))

    def test_other_sources_survive_partial_build(self):
        lib, _ = self.build()
        (self.d / "other").mkdir()
        (self.d / "other" / "x.md").write_text("інший документ", encoding="utf-8")
        lib.build([self.d / "other"], base=self.d)
        self.assertTrue(any(c.source == "src/a.md" for c in lib.chunks))

    def test_embedder_failure_falls_back(self):
        def broken(_):
            raise OSError("ollama down")
        lib, stats = self.build(broken)
        self.assertEqual(stats["embedded"], 0)
        self.assertTrue(lib.search("форма"))

    def test_context_block(self):
        lib, _ = self.build()
        self.assertIn("ПАМ'ЯТІ ДАНТЕ", lib.context("веб-форма STOP"))
        self.assertEqual(lib.context("zzzz qqqq"), "")

    def test_split_text_limits(self):
        parts = library.split_text("а" * 3000, size=1000, overlap=100)
        self.assertTrue(all(len(p) <= 1000 for p in parts))
        self.assertGreaterEqual(len(parts), 3)


class MentorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "proj").mkdir()
        self.env = mock.patch.dict(os.environ, {"DANTE_ROOT": str(self.root), "DANTE_MENTOR_CAPTURE": "1",
                                                    "DANTE_MENTOR_TEMP": "1"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_capture_off_by_default(self):
        with mock.patch.dict(os.environ, {"DANTE_MENTOR_CAPTURE": ""}):
            self.assertFalse(mentor.capture_enabled(self.root))
            (self.root / "mentor").mkdir()
            (self.root / "mentor" / "capture.on").write_text("", encoding="utf-8")
            self.assertTrue(mentor.capture_enabled(self.root))

    def test_workspace_records_rejected_then_accepted(self):
        ws = Workspace(self.root / "proj")
        ws.apply([FileEdit("m.py", "def f():\n    return 1\n")])
        ws.apply([FileEdit("m.py", "def f():\n    return 2  # key sk-abcdefghijklmnopqrstuvwx\n")])
        ws.commit_point()
        sessions = mentor.load_sessions(self.root)
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0]["outcome"], "accepted")
        self.assertEqual(len(sessions[0]["drafts"]), 2)
        self.assertNotIn("sk-abcdef", json.dumps(sessions, ensure_ascii=False))

    def test_temp_workspaces_are_not_data(self):
        with mock.patch.dict(os.environ, {"DANTE_MENTOR_TEMP": ""}):
            ws = Workspace(self.root / "proj")
            ws.apply([FileEdit("m.py", "x = 1\n")])
            ws.commit_point()
        self.assertEqual(mentor.load_sessions(self.root), [])

    def test_workspace_unchanged_when_capture_off(self):
        with mock.patch.dict(os.environ, {"DANTE_MENTOR_CAPTURE": "0"}):
            ws = Workspace(self.root / "proj")
            ws.apply([FileEdit("m.py", "x = 1\n")])
            ws.commit_point()
            self.assertEqual((self.root / "proj" / "m.py").read_text(encoding="utf-8"), "x = 1\n")
        self.assertEqual(mentor.load_sessions(self.root), [])

    def _audit(self, t_success, score):
        a = self.root / "audit"
        a.mkdir(exist_ok=True)
        t0 = t_success - timedelta(seconds=30)
        ev = [
            {"ts": t0.isoformat(), "event": "task_start", "task": "make f return 2", "test_command": "pytest"},
            {"ts": t0.isoformat(), "event": "files_written", "attempt": 1, "files": ["m.py"]},
            {"ts": t0.isoformat(), "event": "test_run", "attempt": 1, "exit_code": 1, "output_tail": "assert 1 == 2"},
            {"ts": t0.isoformat(), "event": "files_written", "attempt": 2, "files": ["m.py"]},
            {"ts": t_success.isoformat(), "event": "test_run", "attempt": 2, "exit_code": 0, "output_tail": "ok"},
            {"ts": (t_success + timedelta(seconds=1)).isoformat(), "event": "task_success", "attempts": 2},
            {"ts": (t_success + timedelta(seconds=5)).isoformat(), "event": "critic", "score": score, "issues": []},
        ]
        (a / "run1.jsonl").write_text("\n".join(json.dumps(e) for e in ev) + "\n", encoding="utf-8")
        return a

    def _session(self, ts):
        return {"ts": ts.isoformat(), "project": "proj", "outcome": "accepted",
                "drafts": [{"ts": ts.isoformat(), "files": {"m.py": "return 1"}},
                           {"ts": ts.isoformat(), "files": {"m.py": "return 2"}}]}

    def test_build_pairs_only_above_critic_threshold(self):
        t = datetime.now(timezone.utc)
        runs = mentor.load_runs(self._audit(t, 9))
        ex = mentor.build_examples([self._session(t)], runs, min_score=8)
        self.assertEqual(len(ex["sft"]), 1)
        self.assertEqual(len(ex["dpo"]), 1)
        self.assertIn("assert 1 == 2", ex["dpo"][0]["rejected_test_output"])
        self.assertIn("=== FILE: m.py ===", ex["sft"][0]["messages"][-1]["content"])
        runs = mentor.load_runs(self._audit(t, 6))
        ex = mentor.build_examples([self._session(t)], runs, min_score=8)
        self.assertEqual(ex["sft"], [])
        self.assertEqual(len(ex["critic"]), 1)
        self.assertFalse(ex["critic"][0]["accepted"])

    def test_no_match_far_in_time(self):
        t = datetime.now(timezone.utc)
        runs = mentor.load_runs(self._audit(t, 9))
        ex = mentor.build_examples([self._session(t - timedelta(hours=1))], runs)
        self.assertEqual(ex["sft"], [])

    def test_write_dataset_and_readiness(self):
        counts = mentor.write_dataset({"sft": [{"a": 1}], "dpo": [], "critic": []}, self.root / "ds")
        self.assertEqual(counts["sft"], 1)
        self.assertTrue((self.root / "ds" / "sft.jsonl").is_file())
        self.assertIn("рано", mentor.readiness(counts))
        self.assertIn("Готово", mentor.readiness({"sft": 400}))

    def test_gate(self):
        base = {"model": "old", "passed": 10, "total": 25, "critic_median": 8}
        self.assertTrue(mentor.gate(base, {"model": "new", "passed": 12, "total": 25, "critic_median": 9})["accept"])
        self.assertFalse(mentor.gate(base, {"passed": 10, "total": 25, "critic_median": 8})["accept"])
        self.assertTrue(mentor.gate(base, {"passed": 10, "total": 25, "critic_median": 9})["accept"])
        self.assertFalse(mentor.gate(base, {"passed": 20, "total": 25, "critic_median": 7})["accept"])
        self.assertFalse(mentor.gate(base, {"passed": 20, "total": 30, "critic_median": 9})["accept"])
        self.assertFalse(mentor.gate({}, {"passed": 1})["accept"])

    def test_proposal_never_touches_config(self):
        p = mentor.write_proposal({"accept": True, "reasons": ["x"]}, self.root / "outbox")
        data = json.loads(p.read_text(encoding="utf-8"))
        self.assertIn("не замінено", data["note"])
        self.assertFalse((self.root / "dante.toml").exists())

    def test_modelfile(self):
        mf = mentor.modelfile("out/dante-4b.Q4_K_M.gguf")
        self.assertTrue(mf.startswith("FROM ./dante-4b.Q4_K_M.gguf"))

    def test_kaggle_script_helpers(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("mtk", REPO / "tools" / "mentor_train_kaggle.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        f = self.root / "sft.jsonl"
        rows = [{"messages": [{"role": "user", "content": "q"}, {"role": "assistant", "content": f"a{i}"}]}
                for i in range(20)]
        f.write_text("\n".join(json.dumps(r) for r in rows) + "\nnot json\n", encoding="utf-8")
        got = mod.load_rows(str(f))
        self.assertEqual(len(got), 20)
        train, ev = mod.split(got)
        self.assertEqual(len(train) + len(ev), 20)
        self.assertEqual(len(ev), 2)


class DocumentarianTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.r = Path(self.tmp.name) / "dante"
        (self.r / "dante").mkdir(parents=True)
        (self.r / "dante" / "cli.py").write_text(
            "import os\nsub.add_parser('run')\nsub.add_parser('web')\nos.environ.get('GEMINI_API_KEY')\n",
            encoding="utf-8")
        (self.r / "dante" / "critic.py").write_text("# critic\n", encoding="utf-8")
        (self.r / "dante" / "library.py").write_text("# lib\n", encoding="utf-8")
        (self.r / "start.bat").write_text("@echo off\n", encoding="utf-8")
        (self.r / "README.md").write_text(
            "Run `start.bat` or `gone.bat`. Use `dante run` and `dante fly`. Also `python -m dante.nothing`.\n"
            "Keys: GEMINI_API_KEY and OLD_API_KEY. The Critic checks. Runtime: outbox/x.json\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_finds_drift(self):
        rep = docs_check.check(self.r, root=self.r.parent)
        self.assertEqual([f for _, f in rep.missing_files], ["gone.bat"])
        self.assertEqual([c for _, c in rep.unknown_commands], ["fly"])
        self.assertEqual([m for _, m in rep.unknown_modules], ["nothing"])
        self.assertEqual([e for _, e in rep.unused_env], ["OLD_API_KEY"])
        self.assertEqual(rep.undocumented, ["library"])      # critic is described as "Critic"
        md = rep.markdown()
        self.assertIn("gone.bat", md)
        self.assertIn("не змінено", md)

    def test_real_repo_runs(self):
        rep = docs_check.check(REPO)
        self.assertTrue(rep.docs_read)
        self.assertNotIn("library", rep.undocumented)          # the new SPEC describes the new roles
        self.assertNotIn("mentor", rep.undocumented)


class LanguageEditorTest(unittest.TestCase):
    def test_rules(self):
        text = ("Даний модуль являється частиною проекту.\nТут лiтера , і повтор повтор.\n"
                "```\nкод являється\n```\nЭто слово.\nhttps://example.com/являється `являється`\n")
        kinds = [(f.line, f.kind) for f in uk_editor.check_text(text)]
        self.assertIn((1, "калька"), kinds)
        self.assertIn((2, "латинська літера в слові"), kinds)
        self.assertIn((2, "повтор слова"), kinds)
        self.assertIn((2, "пробіл перед знаком"), kinds)
        self.assertIn((6, "російська літера"), kinds)
        self.assertFalse([k for k in kinds if k[0] in (4, 7)])     # code and links are skipped

    def test_clean_text(self):
        self.assertEqual(uk_editor.check_text("Це чистий український текст, без помилок."), [])
        self.assertEqual(uk_editor.check_text("English only text, with words."), [])

    def test_night_window(self):
        self.assertTrue(uk_editor.in_night(datetime(2026, 12, 27, 2), 1, 6))
        self.assertFalse(uk_editor.in_night(datetime(2026, 12, 27, 14), 1, 6))
        self.assertTrue(uk_editor.in_night(datetime(2026, 12, 27, 23), 23, 5))
        self.assertTrue(uk_editor.in_night(datetime(2026, 12, 27, 4), 23, 5))

    def test_model_suggestions_keep_only_edits(self):
        class Fake:
            def __init__(self):
                self.n = 0

            def complete(self, system, user):
                self.n += 1
                if self.n == 1:
                    return LLMResponse(user.replace("являється", "є"), "fake")
                if self.n == 2:
                    return LLMResponse("зовсім інший дуже довгий текст " * 20, "fake")
                return LLMResponse(user, "fake")
        text = "Модуль являється основним.\n\nДругий абзац тут.\n\nТретій абзац."
        fixes = uk_editor.model_suggestions(text, Fake())
        self.assertEqual(fixes, [("Модуль являється основним.", "Модуль є основним.")])

    def test_main_day_skips_model_and_writes_report(self):
        with tempfile.TemporaryDirectory() as t:
            src = Path(t) / "a.md"
            src.write_text("На протязі дня.", encoding="utf-8")
            out = Path(t) / "out"
            uk_editor.main(["night", str(src), "--out", str(out)], now=datetime(2026, 12, 27, 14))
            self.assertFalse(out.exists())                        # day: nothing ran
            uk_editor.main(["check", str(src), "--out", str(out)])
            self.assertIn("протягом", (out / "a.md").read_text(encoding="utf-8"))
            self.assertEqual(src.read_text(encoding="utf-8"), "На протязі дня.")   # original untouched


class ModelProfilesTest(unittest.TestCase):
    def test_pick(self):
        self.assertEqual(model_profiles.pick(4, 16).name, "laptop16")
        self.assertEqual(model_profiles.pick(2, 16).name, "pc2gb")
        self.assertEqual(model_profiles.pick(4, 8).name, "pc2gb")

    def test_missing_from_ollama_list(self):
        listing = ("NAME                ID     SIZE   MODIFIED\nqwen3.5:4b   abc  3.4 GB  1 day ago\n"
                   "embeddinggemma:latest  def  600 MB  2 days ago\n")
        miss = model_profiles.missing(model_profiles.LAPTOP16, listing)
        self.assertNotIn("qwen3.5:4b", miss)
        self.assertNotIn("embeddinggemma", miss)
        self.assertIn("gemma4:e2b", miss)

    def test_custom_models_are_not_pulled(self):
        self.assertNotIn("dante-coder-7b:latest", model_profiles.PC2GB.tags())

    def test_team_files_are_free_and_local(self):
        from dante.config import _load_toml
        for prof in model_profiles.PROFILES.values():
            s = _load_toml(REPO / prof.team_file)
            active = s.active_providers()
            self.assertTrue(active, prof.team_file)
            for p in active:
                self.assertFalse(p.paid, p.name)
                self.assertTrue(p.base_url.startswith("http://127.0.0.1"), p.name)
            models = {p.model for p in active}
            for role in ("coder", "coder_strong"):
                self.assertIn(prof.roles[role], models)

    def test_report_mentions_permission(self):
        txt = model_profiles.report(model_profiles.LAPTOP16, 4, 16)
        self.assertIn("ollama pull qwen3.5:4b", txt)
        self.assertIn("так", txt)


if __name__ == "__main__":
    unittest.main()
