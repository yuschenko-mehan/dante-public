"""
test_master_evidence.py — Master checks the diagnosis against the log and reproduces the failure before a ticket.
test_master_evidence.py — Майстер звіряє діагноз із журналом і повторює помилку перед квитком.
No network, no models: model answers and commands are fakes. / Без мережі й моделей: відповіді й команди підставні.
Spec: docs/SPEC-2026-12-20-testers-and-master.md, section 2.
"""
import os
import time

import pytest

from dante import master as M
from dante import tickets as T

LOG = """Running job train
Traceback (most recent call last):
  File "C:\\DANTE\\dante\\dante\\railway.py", line 211, in pick_track
    track = tracks[idx]
IndexError: list index out of range
EXIT 1
"""

PYTEST_LOG = """============ short test summary info ============
FAILED tests/test_railway_fake.py::test_pick - IndexError: list index out of range
1 failed, 3 passed
"""

IMPORT_LOG = """Traceback (most recent call last):
  File "<string>", line 1, in <module>
ModuleNotFoundError: No module named 'dante.vision_check'
"""

GOOD = """Причина: у railway.py список колій порожній, коли всі квоти вичерпані.
Доказ: IndexError: list index out of range
Виправлення: у railway.py перевіряти порожній список перед tracks[idx].
Тест: tests/test_railway_fake.py::test_pick"""

INVENTED = """Причина: падає модуль magic_engine.py через пам'ять.
Доказ: MemoryError: out of memory in magic_engine
Виправлення: переписати magic_engine.py.
Тест: tests/test_magic.py::test_mem"""

NEEDS = """Причина: потрібен Claude.
Доказ: IndexError: list index out of range
Виправлення: —
Тест: —"""


@pytest.fixture
def root(tmp_path):
    """EN: a tiny repository: dante/railway.py and one test file. / UA: маленький репозиторій."""
    r = tmp_path / "repo"
    (r / "dante").mkdir(parents=True)
    (r / "tests").mkdir()
    (r / "dante" / "railway.py").write_text("tracks = []\n", encoding="utf-8")
    (r / "tests" / "test_railway_fake.py").write_text("def test_pick():\n    pass\n", encoding="utf-8")
    return r


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    out = tmp_path / "outbox"
    out.mkdir()
    monkeypatch.setattr(M, "OUT", out)
    monkeypatch.setattr(M, "FIXES", tmp_path / "master" / "fixes")
    monkeypatch.setattr(M, "SEEN", tmp_path / "master" / "seen.json")
    monkeypatch.setattr(M, "SEEN_FP", tmp_path / "master" / "seen-fp.json")
    monkeypatch.setattr(M, "CSVP", tmp_path / "evidence" / "master.csv")
    monkeypatch.setattr(M, "REPORT", out / "master-report.md")
    return out


# ---------- diagnosis parsing and checking / розбір і перевірка діагнозу ----------

def test_parse_diagnosis_fields():
    d = M.parse_diagnosis(GOOD)
    assert d["cause"].startswith("у railway.py")
    assert d["quote"] == "IndexError: list index out of range"
    assert "перевіряти" in d["fix"]
    assert d["test"] == "tests/test_railway_fake.py::test_pick"


def test_parse_diagnosis_prose_is_empty_fields():
    d = M.parse_diagnosis("Щось зламалось, не знаю що.")
    assert d["quote"] == "" and d["test"] == ""


def test_check_good_diagnosis_is_verified(root):
    c = M.check_diagnosis(M.parse_diagnosis(GOOD), LOG, root)
    assert c["quote_ok"] is True and c["unknown_files"] == [] and c["verified"] is True
    assert c["test_node"] == "tests/test_railway_fake.py::test_pick"


def test_check_invented_diagnosis_is_not_verified(root):
    c = M.check_diagnosis(M.parse_diagnosis(INVENTED), LOG, root)
    assert c["quote_ok"] is False and "magic_engine.py" in c["unknown_files"] and c["verified"] is False
    assert c["test_node"] == ""          # EN: the test file does not exist / UA: такого тесту немає


def test_check_needs_claude_is_not_verified(root):
    assert M.check_diagnosis(M.parse_diagnosis(NEEDS), LOG, root)["verified"] is False


def test_quote_ignores_spacing_and_quotes(root):
    d = M.parse_diagnosis(GOOD.replace("Доказ: IndexError: list index out of range",
                                       "Доказ: «IndexError:   list index out of range»"))
    assert M.check_diagnosis(d, LOG, root)["quote_ok"] is True


def test_pick_prefers_verified_over_longer(root):
    long_invented = INVENTED + "\n" + "Детально. " * 50
    checked = [M.check_diagnosis(M.parse_diagnosis(t), LOG, root) for t in (long_invented, GOOD, GOOD)]
    best = M.pick_diagnosis(checked)
    assert best["verified"] is True and best["agree"] == 2


def test_pick_none_when_empty():
    assert M.pick_diagnosis([]) is None


# ---------- reproduction / повтор ----------

def test_reproduce_pytest_node_red_is_reproduced(root, tmp_path):
    log = tmp_path / "t.txt"
    log.write_text(PYTEST_LOG, encoding="utf-8")
    calls = []

    def runner(args, cwd, timeout):
        calls.append(args)
        return (1, "1 failed")

    r = M.reproduce(log.name, "log", PYTEST_LOG, root=root, runner=runner, out=tmp_path)
    assert r["status"] == "reproduced" and r["tests_red"] == ["tests/test_railway_fake.py::test_pick"]
    assert calls and calls[0][-1] == "tests/test_railway_fake.py::test_pick"
    assert any("pytest" in s for s in r["steps"])


def test_reproduce_pytest_node_green_is_not_reproduced(root, tmp_path):
    log = tmp_path / "t.txt"
    log.write_text(PYTEST_LOG, encoding="utf-8")
    r = M.reproduce(log.name, "log", PYTEST_LOG, root=root, runner=lambda a, c, t: (0, "1 passed"), out=tmp_path)
    assert r["status"] == "not_reproduced"


def test_reproduce_log_overwritten_is_not_reproduced(root, tmp_path):
    log = tmp_path / "zz-train-1.txt"
    log.write_text("all green now\nEXIT 0\n", encoding="utf-8")
    r = M.reproduce(log.name, "log", LOG, root=root, runner=lambda a, c, t: (0, ""), out=tmp_path)
    assert r["status"] == "not_reproduced"


def test_reproduce_still_in_log_is_seen_again(root, tmp_path):
    log = tmp_path / "zz-train-1.txt"
    log.write_text(LOG, encoding="utf-8")

    def runner(args, cwd, timeout):
        raise AssertionError("nothing may be run for a plain log / для простого журналу нічого не запускається")

    r = M.reproduce(log.name, "log", LOG, root=root, runner=runner, out=tmp_path)
    assert r["status"] == "seen_again"
    assert any("zz-train-1.txt" in s for s in r["steps"])


def test_reproduce_import_error_runs_import_only(root, tmp_path):
    log = tmp_path / "imp.txt"
    log.write_text(IMPORT_LOG, encoding="utf-8")
    calls = []

    def runner(args, cwd, timeout):
        calls.append(args)
        return (1, "ModuleNotFoundError")

    r = M.reproduce(log.name, "log", IMPORT_LOG, root=root, runner=runner, out=tmp_path)
    assert r["status"] == "reproduced"
    assert calls == [[M.sys.executable, "-c", "import dante.vision_check"]]


def test_reproduce_never_runs_commands_from_log(root, tmp_path):
    evil = PYTEST_LOG.replace("tests/test_railway_fake.py::test_pick", "tests/x.py::t; del C:\\*")
    log = tmp_path / "e.txt"
    log.write_text(evil + "\nTraceback\nException: boom", encoding="utf-8")
    seen = []
    M.reproduce(log.name, "log", evil + "\nException: boom", root=root,
                runner=lambda a, c, t: (seen.append(a), (1, ""))[1], out=tmp_path)
    assert all("del" not in " ".join(a) for a in seen)


def test_reproduce_stuck(tmp_path, root):
    p = tmp_path / "job.running"
    p.write_text("", encoding="utf-8")
    old = time.time() - 3 * 3600
    os.utime(p, (old, old))
    assert M.reproduce(p.name, "stuck", "", root=root, out=tmp_path)["status"] == "seen_again"
    p.unlink()
    assert M.reproduce(p.name, "stuck", "", root=root, out=tmp_path)["status"] == "not_reproduced"


# ---------- the whole pass / увесь прохід ----------

def test_process_files_ticket_with_evidence_steps_and_red_test(root, dirs):
    (dirs / "zz-train-1.txt").write_text(LOG + "\n" + PYTEST_LOG, encoding="utf-8")
    r = M.process("zz-train-1.txt", "log", LOG + "\n" + PYTEST_LOG, ask=lambda prompt: [GOOD, INVENTED],
                  root=root, runner=lambda a, c, t: (1, "1 failed"))
    assert r["status"] == "new"
    tickets = list(M.FIXES.glob("*.md"))
    assert len(tickets) == 1
    md = tickets[0].read_text(encoding="utf-8")
    assert "## Докази" in md and "IndexError: list index out of range" in md
    assert "## Кроки відтворення" in md and "**Стан діагнозу:** підтверджено" in md
    assert T.parse_tests(md) == ["tests/test_railway_fake.py::test_pick"]
    assert "magic_engine" not in md.split("## Діагноз Майстра")[1].split("## Тест")[0]


def test_process_same_failure_again_is_repeat_not_new_ticket(root, dirs):
    (dirs / "a.txt").write_text(LOG, encoding="utf-8")
    (dirs / "b.txt").write_text(LOG.replace("line 211", "line 219"), encoding="utf-8")
    ask = lambda prompt: [GOOD]
    run = lambda a, c, t: (1, "")
    assert M.process("a.txt", "log", LOG, ask=ask, root=root, runner=run)["status"] == "new"
    assert M.process("b.txt", "log", LOG.replace("line 211", "line 219"), ask=ask, root=root, runner=run)["status"] == "repeat"
    files = list(M.FIXES.glob("*.md"))
    assert len(files) == 1 and "- повтор:" in files[0].read_text(encoding="utf-8")


def test_process_not_reproduced_files_nothing(root, dirs):
    (dirs / "zz-train-1.txt").write_text("fine\nEXIT 0\n", encoding="utf-8")
    r = M.process("zz-train-1.txt", "log", LOG, ask=lambda p: [GOOD], root=root, runner=lambda a, c, t: (0, ""))
    assert r["status"] == "not_reproduced"
    assert not M.FIXES.exists() or not list(M.FIXES.glob("*.md"))


def test_process_unverified_diagnosis_goes_to_claude(root, dirs):
    (dirs / "a.txt").write_text(LOG, encoding="utf-8")
    r = M.process("a.txt", "log", LOG, ask=lambda p: [INVENTED], root=root, runner=lambda a, c, t: (1, ""))
    assert r["status"] == "new"
    md = next(M.FIXES.glob("*.md")).read_text(encoding="utf-8")
    assert "не підтверджено — потрібен Claude" in md
    from dante import brigade_close
    assert brigade_close.classify(md)[0] == brigade_close.NEEDS


def test_process_green_suggested_test_is_not_put_in_ticket(root, dirs):
    (dirs / "a.txt").write_text(LOG, encoding="utf-8")
    M.process("a.txt", "log", LOG, ask=lambda p: [GOOD], root=root, runner=lambda a, c, t: (0, "1 passed"))
    md = next(M.FIXES.glob("*.md")).read_text(encoding="utf-8")
    assert T.parse_tests(md) == []
    assert "не ловить" in md


def test_submit_fix_old_signature_still_works_and_dedups(dirs):
    assert M.submit_fix("launcher:zombie", "launcher", "Залиплі процеси тримають порти") is True
    assert M.submit_fix("launcher:zombie", "launcher", "Залиплі процеси тримають порти") is True
    files = list(M.FIXES.glob("*.md"))
    assert len(files) == 1
    md = files[0].read_text(encoding="utf-8")
    assert "**Джерело:** launcher:zombie (launcher)" in md and "- повтор:" in md
    assert M.CSVP.exists()


def test_report_is_in_dante_voice(root, dirs):
    from dante import voice
    results = [{"name": "a.txt", "status": "new", "verified": True, "repro": "reproduced", "ticket": "x.md"},
               {"name": "b.txt", "status": "repeat"},
               {"name": "c.txt", "status": "not_reproduced"}]
    text = M.write_report(results)
    first = text.split("\n\n")[1]                 # EN: after the title line / UA: після заголовка
    assert first.startswith("Майстер")
    assert voice.check_reply(first) == []
    assert "готово" not in text.lower()
    assert M.REPORT.read_text(encoding="utf-8") == text


def test_report_when_nothing_found(dirs):
    text = M.write_report([])
    assert text.split("\n")[2].startswith("Майстер нових помилок не знайшов")


def test_main_runs_offline(root, dirs, monkeypatch):
    (dirs / "zz-train-9.txt").write_text(LOG, encoding="utf-8")
    monkeypatch.setattr(M, "ROOT", root)
    monkeypatch.setattr(M, "_ensemble", lambda prompt: [GOOD])
    monkeypatch.setattr(M, "_runner", lambda a, c, t: (1, ""))
    assert M.main() == 0
    assert len(list(M.FIXES.glob("*.md"))) == 1
    assert M.main() == 0                                 # EN: unchanged log -> skipped / UA: незмінний журнал — пропуск
    assert len(list(M.FIXES.glob("*.md"))) == 1
    assert "- повтор:" not in next(M.FIXES.glob("*.md")).read_text(encoding="utf-8")
