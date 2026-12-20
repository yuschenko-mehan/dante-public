"""Spec 2026-12-20 §2: the quality bench — 25 Exercism tasks, a check without models, a summary per version (Claude).
Специфікація 20.12.2026 §2: вимірювання якості — 25 задач Exercism, перевірка без моделей, підсумок версії. Без мережі."""
import csv
import json
import shutil
from pathlib import Path

import pytest

from dante import quality_bench as Q
from dante.bench import FIELDS

ROOT = Path(__file__).resolve().parents[1]
QUALITY = ROOT / "bench" / "quality"


def test_task_set_shape_and_licence():
    tasks = Q.load_tasks(Q.TASKS_DIR)
    assert Q.TASKS_DIR == QUALITY / "tasks"
    assert 20 <= len(tasks) <= 30
    man = json.loads((QUALITY / "manifest.json").read_text(encoding="utf-8"))
    assert "MIT" in man["license"] and "exercism/python" in man["source"]
    assert "MIT License" in (QUALITY / "LICENSE-EXERCISM").read_text(encoding="utf-8")
    tiers = {t["task"]: t["tier"] for t in man["tasks"]}
    assert set(tiers) == {t.name for t in tasks}
    assert set(tiers.values()) == {"easy", "hard"}
    for t in tasks:
        assert (t.dir / "task.txt").read_text(encoding="utf-8").strip()
        assert list((t.dir / "tests").glob("test_*.py"))
        assert (t.dir / "reference" / f"{t.module}.py").exists()
        assert f"`{t.module}.py`" in (t.dir / "task.txt").read_text(encoding="utf-8")


def test_check_passes_on_two_real_tasks(tmp_path):
    for name in ("raindrops", "two-bucket"):
        shutil.copytree(Q.TASKS_DIR / name, tmp_path / "tasks" / name)
    report = Q.check_tasks(tmp_path / "tasks")
    assert [r.ok for r in report] == [True, True], [r.detail for r in report]


def test_check_catches_a_broken_reference(tmp_path):
    shutil.copytree(Q.TASKS_DIR / "raindrops", tmp_path / "tasks" / "raindrops")
    (tmp_path / "tasks" / "raindrops" / "reference" / "raindrops.py").write_text(
        "def convert(n):\n    return 'wrong'\n", encoding="utf-8")
    (r,) = Q.check_tasks(tmp_path / "tasks")
    assert not r.ok and "reference" in r.detail


def test_check_catches_tests_that_pass_without_a_solution(tmp_path):
    d = tmp_path / "tasks" / "empty"
    (d / "tests").mkdir(parents=True)
    (d / "reference").mkdir()
    (d / "task.txt").write_text("Write `empty.py`.", encoding="utf-8")
    (d / "tests" / "test_empty.py").write_text(
        "import unittest\nclass T(unittest.TestCase):\n    def test(self):\n        pass\n", encoding="utf-8")
    (d / "reference" / "empty.py").write_text("X = 1\n", encoding="utf-8")
    (r,) = Q.check_tasks(tmp_path / "tasks")
    assert not r.ok and "without" in r.detail


def test_check_catches_missing_parts(tmp_path):
    (tmp_path / "tasks" / "bad" / "tests").mkdir(parents=True)
    (r,) = Q.check_tasks(tmp_path / "tasks")
    assert not r.ok


def _csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(FIELDS)
        for cfg, task, ok, secs, failed in rows:
            w.writerow([cfg, task, 1, ok, 1, secs, 10, 20, cfg, failed, ""])


def test_summary_counts_tiers_and_na(tmp_path):
    p = tmp_path / "bench-1.csv"
    _csv(p, [("groq", "raindrops", 1, 2.0, 0), ("groq", "two-bucket", 0, 4.0, 0), ("groq", "forth", 0, 1.0, 1)])
    s = Q.summarize(p, {"raindrops": "easy", "two-bucket": "hard", "forth": "hard"})
    g = s["groq"]
    assert (g["solved"], g["measured"], g["na"]) == (1, 2, 1)
    assert g["avg_seconds"] == pytest.approx(7 / 3, abs=0.01)
    assert g["by_tier"]["easy"] == {"solved": 1, "measured": 1}
    assert g["by_tier"]["hard"] == {"solved": 0, "measured": 1}


def test_run_writes_version_summary(tmp_path):
    calls = {}

    def fake_runner(tasks_dir, out_dir, settings, models, include_team=True, repeats=1, learn=False):
        calls.update(tasks=[p.name for p in tasks_dir.iterdir()], models=models, team=include_team)
        out_dir.mkdir(parents=True, exist_ok=True)
        c = out_dir / "bench-20261220-120000.csv"
        _csv(c, [("groq", "raindrops", 1, 3.0, 0)])
        c.with_suffix(".md").write_text("# x\n", encoding="utf-8")
        return c.with_suffix(".md")

    path = Q.run(["groq"], settings=object(), out_dir=tmp_path / "out", tier="easy", runner=fake_runner)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert calls["models"] == ["groq"] and calls["team"] is False
    assert "raindrops" in calls["tasks"] and "two-bucket" not in calls["tasks"]
    assert data["models"] == ["groq"] and data["tier"] == "easy"
    assert data["configs"]["groq"]["solved"] == 1
    for key in ("dante_commit", "branch", "when", "python", "tasks"):
        assert key in data


def test_compare_shows_delta(tmp_path):
    def summary(name, solved):
        p = tmp_path / name
        p.write_text(json.dumps({"dante_commit": name[:3], "configs": {
            "groq": {"solved": solved, "measured": 25, "na": 0, "avg_seconds": 10.0}}}), encoding="utf-8")
        return p
    text = Q.compare(summary("old.json", 10), summary("new.json", 13))
    assert "groq" in text and "10/25" in text and "13/25" in text and "+3" in text


def test_default_results_do_not_touch_routing():
    from dante import routing
    assert Q.RESULTS_DIR != routing.BENCH_RESULTS
