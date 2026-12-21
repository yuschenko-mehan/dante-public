# EN: Task A of the 2026-12-20 plan: the critic panel of the Railway judges the main module, not the spec.
# UA: Задача A плану 20.12.2026: панель Критика Залізниці судить головний модуль, а не критерії.
import dataclasses

from dante import critic_panel, train
from dante.config import Settings


def _gate(monkeypatch, tmp_path, task, files):
    seen = {}

    def fake_review(goal, code, llms, threshold=critic_panel.THRESHOLD, k=3):
        seen["code"] = code
        return {"scores": [10, 10, 10], "median": 10.0, "passed": True, "issues": [], "unreadable": 0}
    monkeypatch.setattr(critic_panel, "review", fake_review)
    monkeypatch.setattr(train, "PROJ", tmp_path / "projects")
    monkeypatch.setattr(train, "OUT", tmp_path / "outbox")
    monkeypatch.setattr(train.railway, "open_tracks", lambda tracks, k=0: [])
    folder = tmp_path / "projects" / task["id"]
    folder.mkdir(parents=True)
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")
    train.critic_gate(dataclasses.replace(Settings(), critic_pass_score=10.0), [], task, set())
    return seen["code"]


def test_spec_first_task_sends_the_code(monkeypatch, tmp_path):
    task = {"id": "k1", "goal": "g", "steps": [
        {"kind": "spec", "out": "spec_k1.md"}, {"out": "test_m.py"}, {"out": "m.py"}]}
    code = _gate(monkeypatch, tmp_path, task, {
        "spec_k1.md": "CRITERIA ONLY", "test_m.py": "def test_x(): pass\n", "m.py": "def real_code():\n    return 1\n"})
    assert "real_code" in code and "CRITERIA" not in code


def test_explicit_main_wins(monkeypatch, tmp_path):
    task = {"id": "k2", "goal": "g", "main": "core.py", "steps": [
        {"kind": "spec", "out": "spec_k2.md"}, {"out": "helper.py"}, {"out": "core.py"}]}
    code = _gate(monkeypatch, tmp_path, task, {"spec_k2.md": "S", "helper.py": "HELPER", "core.py": "CORE"})
    assert code == "CORE"


def test_old_code_first_task_unchanged(monkeypatch, tmp_path):
    task = {"id": "k3", "goal": "g", "steps": [{"out": "m.py"}, {"out": "test_m.py"}]}
    assert _gate(monkeypatch, tmp_path, task, {"m.py": "OLD", "test_m.py": "T"}) == "OLD"


def test_missing_file_gives_empty_code(monkeypatch, tmp_path):
    task = {"id": "k4", "goal": "g", "steps": [{"kind": "spec", "out": "spec_k4.md"}, {"out": "m.py"}]}
    assert _gate(monkeypatch, tmp_path, task, {"spec_k4.md": "S"}) == ""
