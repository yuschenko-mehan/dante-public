"""
test_testers_evidence.py — testers count a defect only with a verbatim quote, confirm it and reproduce it;
web failures are retried; tickets carry evidence and steps; repeats do not make new tickets.
test_testers_evidence.py — брак лише з дослівною цитатою, підтвердженням і повтором; збої веба повторюються;
квитки з доказами й кроками; повтори не дають нових квитків. Без мережі й моделей.
Spec: docs/SPEC-2026-12-20-testers-and-master.md, section 3.
"""
import json
from types import SimpleNamespace

import pytest

from dante import master as M
from dante import testers as TS

REPORT_TEXT = ("# Звіт публіциста\n\n1. Habr — стаття про Данте. Посилання: https://habr.com\n"
               "2. ??? — Посилання: (немає)\nКінець звіту.")


class Seq:
    """EN: a model that answers from a list, in order. / UA: модель, що відповідає зі списку по черзі."""
    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts = []

    def complete(self, system, user, **kw):
        self.prompts.append(user)
        return SimpleNamespace(content=self.answers.pop(0) if self.answers else "")


def v(works=False, defect="", sev=0, ev="", imp=""):
    return json.dumps({"works": works, "defect": defect, "severity": sev, "evidence": ev, "improvement": imp},
                      ensure_ascii=False)


def subject(content=REPORT_TEXT, refetch=None):
    return {"title": "звіт публіциста", "content": content, "steps": ["Відкрити C:\\DANTE\\outbox\\publicist-report.md"],
            "refetch": refetch if refetch is not None else (lambda: content)}


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    out = tmp_path / "outbox"
    out.mkdir()
    for mod in (TS, M):
        monkeypatch.setattr(mod, "OUT", out)
    monkeypatch.setattr(TS, "REPORT", out / "testers-report.md")
    monkeypatch.setattr(TS, "COOLDOWN", out / "testers-last.json")
    monkeypatch.setattr(M, "FIXES", tmp_path / "master" / "fixes")
    monkeypatch.setattr(M, "CSVP", tmp_path / "evidence" / "master.csv")
    monkeypatch.setattr(M, "SEEN_FP", tmp_path / "master" / "seen-fp.json")
    return out


# ---------- quotes / цитати ----------

def test_quote_in_exact_and_spacing():
    assert TS.quote_in("??? — Посилання: (немає)", REPORT_TEXT)
    assert TS.quote_in("«???  —  Посилання:   (немає)»", REPORT_TEXT)


def test_quote_in_rejects_invented_short_and_cut_marker():
    assert not TS.quote_in("Посилання веде на 404", REPORT_TEXT)
    assert not TS.quote_in("Habr", REPORT_TEXT)                        # EN: too short / UA: закоротко
    cut = REPORT_TEXT + "\n[…далі обрізано ТЕСТУВАЛЬНИКОМ лише для стислості — це НЕ брак Данте]"
    assert not TS.quote_in("далі обрізано ТЕСТУВАЛЬНИКОМ лише для стислості", cut)


def test_judge_reads_evidence_and_old_json_still_works():
    j = TS._judge(Seq(v(defect="порожнє посилання", sev=3, ev="Посилання: (немає)")), "t", "c")
    assert j["evidence"] == "Посилання: (немає)"
    old = TS._judge(Seq('{"works": false, "defect": "x", "severity": 2, "improvement": "y"}'), "t", "c")
    assert old["evidence"] == "" and old["defect"] == "x"


# ---------- panel with evidence / панель з доказами ----------

def test_two_quoted_votes_are_real_and_reproduced():
    crew = [("a", Seq(v(defect="порожнє посилання", sev=3, ev="??? — Посилання: (немає)", imp="дописати"))),
            ("b", Seq(v(defect="місце без назви", sev=2, ev="2. ??? — Посилання"))),
            ("c", Seq(v(works=True)))]
    p = TS.panel_checked(subject(), crew)
    assert p["real_defect"] is True and p["reproduced"] is True and p["votes"] == 2
    assert p["evidence"] in REPORT_TEXT


def test_votes_without_quote_are_rejected():
    crew = [("a", Seq(v(defect="посилання веде на 404", sev=3, ev="Посилання веде на 404"))),
            ("b", Seq(v(defect="текст англійською", sev=3, ev=""))),
            ("c", Seq(v(works=True)))]
    p = TS.panel_checked(subject(), crew)
    assert p["real_defect"] is False and p["votes"] == 0 and len(p["rejected"]) == 2


def test_single_hard_vote_needs_confirmation_yes():
    crew = [("a", Seq(v(defect="місце без назви й посилання", sev=5, ev="??? — Посилання: (немає)"))),
            ("b", Seq(v(works=True), '{"confirm": true, "why": "так, назви немає"}')),
            ("c", Seq(v(works=True)))]
    p = TS.panel_checked(subject(), crew)
    assert p["real_defect"] is True and p["confirmed_by"] == "b"


def test_single_hard_vote_needs_confirmation_no():
    crew = [("a", Seq(v(defect="місце без назви й посилання", sev=5, ev="??? — Посилання: (немає)"))),
            ("b", Seq(v(works=True), '{"confirm": false, "why": "це чернетка"}')),
            ("c", Seq(v(works=True), '{"confirm": false}'))]
    p = TS.panel_checked(subject(), crew)
    assert p["real_defect"] is False


def test_defect_gone_on_refetch_is_not_reproduced():
    crew = [("a", Seq(v(defect="порожнє посилання", sev=3, ev="??? — Посилання: (немає)"))),
            ("b", Seq(v(defect="порожнє посилання", sev=3, ev="Посилання: (немає)")))]
    p = TS.panel_checked(subject(refetch=lambda: "# Звіт публіциста\n\n1. Habr — https://habr.com"), crew)
    assert p["real_defect"] is False and p["reproduced"] is False


# ---------- web probes with retry / проби веба з повтором ----------

def _web(status_body):
    """EN: fake GET/POST from a dict path -> list of (status, body) answers. / UA: підставні GET/POST."""
    def call(url, obj=None, **kw):
        path = "/" + url.split("/", 3)[3]
        seq = status_body[path]
        r = seq.pop(0) if len(seq) > 1 else seq[0]
        if isinstance(r, Exception):
            raise r
        return r
    return call


def _healthy():
    return {"/api/status": [(200, '{"engine": "працює"}')], "/api/reports": [(200, "{}")],
            "/api/ask": [(200, '{"answer": "Я Керманич."}')], "/api/upload": [(200, '{"note": "прийнято"}')]}


def test_probes_all_good():
    w = _healthy()
    bad, flaky = TS.probe_checks("http://127.0.0.1:1", get=_web(w), post=_web(w), sleep=lambda s: None)
    assert bad == [] and flaky == []


def test_probe_failing_twice_is_reproduced_with_steps():
    w = _healthy()
    w["/api/ask"] = [(200, '{"answer": ""}'), (200, '{"answer": ""}')]
    bad, flaky = TS.probe_checks("http://127.0.0.1:1", get=_web(w), post=_web(w), sleep=lambda s: None)
    assert [b["path"] for b in bad] == ["/api/ask"] and flaky == []
    steps = " ".join(bad[0]["steps"])
    assert "POST /api/ask" in steps and "Очікувано" in steps and "Отримано" in steps


def test_probe_failing_once_is_flaky_not_reproduced():
    w = _healthy()
    w["/api/status"] = [TimeoutError("timed out"), (200, '{"engine": "працює"}')]
    bad, flaky = TS.probe_checks("http://127.0.0.1:1", get=_web(w), post=_web(w), sleep=lambda s: None)
    assert bad == [] and [f["path"] for f in flaky] == ["/api/status"]


def test_probe_no_port_is_one_reproduced_failure():
    bad, flaky = TS.probe_checks(None, get=None, post=None, sleep=lambda s: None)
    assert len(bad) == 1 and "web-port.txt" in " ".join(bad[0]["steps"])


# ---------- tickets / квитки ----------

def test_web_ticket_has_evidence_steps_and_dedups(dirs):
    fail = {"check": "відповідь Керманича", "method": "POST", "path": "/api/ask",
            "steps": ["Відкрити веб-панель", "POST /api/ask {\"msg\": \"...\"}", "Очікувано: непорожня відповідь",
                      "Отримано: HTTP 200, answer порожній"],
            "expected": "непорожня відповідь", "got": "HTTP 200, answer порожній"}
    assert TS.file_web(fail) == "new"
    assert TS.file_web(fail) == "repeat"
    files = list(M.FIXES.glob("*.md"))
    assert len(files) == 1
    md = files[0].read_text(encoding="utf-8")
    assert "## Докази" in md and "answer порожній" in md and "## Кроки відтворення" in md
    assert "**Джерело:** tester:web" in md


def test_defect_ticket_has_quote(dirs):
    p = {"title": "звіт публіциста", "real_defect": True, "reproduced": True, "defect": "місце без назви",
         "evidence": "??? — Посилання: (немає)", "severity": 3, "votes": 2, "total": 3,
         "steps": ["Відкрити C:\\DANTE\\outbox\\publicist-report.md"], "improvements": ["дописати назву"]}
    assert TS.file_defect(p) == "new"
    assert TS.file_defect(p) == "repeat"
    md = next(M.FIXES.glob("*.md")).read_text(encoding="utf-8")
    assert "??? — Посилання: (немає)" in md and "publicist-report.md" in md


# ---------- report / звіт ----------

def test_report_voice_and_autofix_marks():
    from dante import voice
    panels = [{"title": "звіт публіциста", "real_defect": True, "reproduced": True, "defect": "місце без назви",
               "evidence": "??? — Посилання", "votes": 2, "total": 3, "rejected": [], "improvements": ["x"]},
              {"title": "навчання", "real_defect": False, "reproduced": None, "defect": "", "evidence": "",
               "votes": 0, "total": 3, "rejected": [{"tester": "a", "defect": "вигадане", "why": "цитати немає"}],
               "improvements": []}]
    flaky = [{"check": "стан", "path": "/api/status", "got": "timed out"}]
    text = TS.render_report("2026-12-20 10:00", ["a", "b", "c"], [], flaky, panels, 1, 0, True)
    first = text.split("\n")[2]
    assert voice.check_reply(first) == [] and first.startswith("Тестувальники")
    marked = [ln for ln in text.splitlines() if "БРАК" in ln or ln.strip().startswith("- ❌")]
    assert len(marked) == 1 and "звіт публіциста" in marked[0]           # EN: only the confirmed one / UA: лише підтверджений
    assert "вигадане" in text and "/api/status" in text


def test_run_offline_end_to_end(dirs, monkeypatch):
    w = _healthy()
    w["/api/ask"] = [(200, '{"answer": ""}')]
    monkeypatch.setattr(TS, "_web_base", lambda: "http://127.0.0.1:1")
    monkeypatch.setattr(TS, "_http_get", _web(w))
    monkeypatch.setattr(TS, "_http_post", _web(w))
    monkeypatch.setattr(TS, "_sleep", lambda s: None)
    monkeypatch.setattr(TS, "_crew", lambda k=3: [])
    s = TS.run(light=True)
    assert s["web_anomalies"] == 1 and s["tickets_filed"] == 1
    s2 = TS.run(light=True)
    assert s2["tickets_filed"] == 0 and s2["repeats"] == 1
    assert len(list(M.FIXES.glob("*.md"))) == 1
    assert TS.REPORT.read_text(encoding="utf-8").splitlines()[2].startswith("Тестувальники")
