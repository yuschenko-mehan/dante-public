"""
test_brigade_verify.py — a ticket is closed as fixed only by a green test. / квиток закривається лише зеленим тестом.
Spec: docs/SPEC-2026-12-20-testers-and-master.md, section 4.
"""
import pytest

from dante import brigade_close as B
from dante import tickets as T


@pytest.fixture
def fx(tmp_path, monkeypatch):
    fixes = tmp_path / "master" / "fixes"
    monkeypatch.setattr(B, "FIXES", fixes)
    monkeypatch.setattr(B, "CLOSED", fixes / "closed")
    monkeypatch.setattr(B, "NEEDS", fixes / "needs-claude")
    monkeypatch.setattr(B, "TODO", fixes / "brigade-todo")
    monkeypatch.setattr(B, "LOG", tmp_path / "brigade-close.log")
    monkeypatch.setattr(B, "VERIFY_STATE", tmp_path / "master" / "verify-state.json")
    monkeypatch.setattr(B, "BENCH_TASKS", tmp_path / "bench" / "tasks")
    return fixes


def _md(tests, source="zz-railway-1.txt", fp="aaaaaaaaaaaa"):
    return T.render(tid="1", source=source, kind="log", fp=fp, summary="Збій колії.",
                    evidence=["IndexError: list index out of range"], steps=["Відкрити журнал"],
                    diagnosis="Причина: порожній список", tests=tests, status="підтверджено", repro="повторено")


def test_green_test_closes(fx):
    t = T.write(fx / "brigade-todo", "1", "a", _md(["tests/test_r.py::test_pick"]))
    assert B.verify_close(t, runner=lambda a, c, tm: (0, "1 passed")) == "closed"
    closed = list((fx / "closed").glob("*.md"))
    assert len(closed) == 1 and not t.exists()
    text = closed[0].read_text(encoding="utf-8")
    assert "тест зелений" in text and "tests/test_r.py::test_pick" in text


def test_red_test_stays_and_notes_once(fx):
    t = T.write(fx, "1", "a", _md(["tests/test_r.py::test_pick"]))
    red = lambda a, c, tm: (1, "1 failed")
    assert B.verify_close(t, runner=red) == "red"
    assert B.verify_close(t, runner=red) == "red"
    assert t.exists() and t.read_text(encoding="utf-8").count("тест ще червоний") == 1


def test_no_test_cannot_close(fx):
    t = T.write(fx, "1", "a", _md([]))

    def runner(a, c, tm):
        raise AssertionError("no test -> nothing runs / без тесту нічого не запускається")

    assert B.verify_close(t, runner=runner) == "no_test"
    assert B.verify_close(t, runner=runner) == "no_test"
    assert t.exists() and t.read_text(encoding="utf-8").count("немає тесту") == 1


def test_main_closes_green_and_classifies_rest(fx, monkeypatch):
    green = T.write(fx / "brigade-todo", "1", "a", _md(["tests/test_r.py::test_pick"], fp="111111111111"))
    noise = T.write(fx, "2", "b", _md([], source="zc-copy-1.txt", fp="222222222222"))
    bug = T.write(fx, "3", "c", _md([], source="railway-run.txt", fp="333333333333"))
    monkeypatch.setattr(B, "_runner", lambda a, c, tm: (0, "1 passed"))
    assert B.main() == 0
    closed = {p.name for p in (fx / "closed").glob("*.md")}
    assert green.name in closed and noise.name in closed
    assert (fx / "brigade-todo" / bug.name).exists()


def test_old_classify_unchanged_for_noise_and_needs(fx):
    assert B.classify("**Джерело:** zc-copy-1.txt (log)\nшум")[0] == B.CLOSED
    assert B.classify("**Джерело:** railway.txt (log)\nпотрібен Claude")[0] == B.NEEDS
    assert B.classify("**Джерело:** railway.txt (log)\nсправжній баг")[0] == B.TODO
