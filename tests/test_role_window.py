# EN: tests for role windows and conversations (spec docs/SPEC-2026-12-20-chumak.md §6): the shared engine
#     role_chat, Chumak's conversation, the web window /role/chumak and its security. No network, no models.
# UA: тести вікон ролей і розмов (специфікація §6): спільний рушій role_chat, розмова з Чумаком, веб-вікно
#     /role/chumak і його безпека. Без мережі й моделей.
import http.client
import json
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from unittest import mock

import pytest

from dante import chumak_chat as CC
from dante import role_chat as R
from dante import webform as W

TK = "t" * 32   # fake test token, not a secret / тестовий токен, не секрет


@pytest.fixture
def root(tmp_path):
    r = tmp_path / "DANTE"
    (r / "outbox" / "chumak").mkdir(parents=True)
    (r / "outbox" / "chumak-report.md").write_text("# Чумак — Данте\nДля проєкту «Данте» знайшов 3 місця.",
                                                  encoding="utf-8")
    (r / "outbox" / "chumak" / "dante.md").write_text("звіт", encoding="utf-8")
    (r / "keys.txt").write_text("GEMINI_API_KEY=AIza" + "x" * 35, encoding="utf-8")
    return r


# ---------------------------------------------------------------- shared engine / спільний рушій

def test_engine_uses_role_voice_memory_and_files(root):
    hist = root / "outbox" / "x-chat.jsonl"
    seen = []

    def complete(system, user):
        seen.append((system, user))
        if "ФАЙЛИ, ЯКІ ТИ ПРОСИВ" in user:
            return "Знайшов 3 місця, це видно в outbox/chumak-report.md.\n\n— модель: gem"
        return "[READ: outbox/chumak-report.md]"
    a = R.ask("Що знайшов?", complete, root, hist, role="chumak", rules="ПРАВИЛА РОЗМОВИ", speaker="Чумак")
    assert a.startswith("Знайшов 3 місця") and a.endswith("— модель: gem")
    assert "Чумак Данте" in seen[0][0] and "ПРАВИЛА РОЗМОВИ" in seen[0][0]
    assert "знайшов 3 місця" in seen[1][1]
    R.ask("А далі?", lambda s, u: (seen.append((s, u)), "Далі подай заявку.")[1], root, hist,
          role="chumak", rules="", speaker="Чумак")
    assert "Чумак: Знайшов 3 місця" in seen[-1][1] and "Автор: Що знайшов?" in seen[-1][1]
    assert [m["role"] for m in R.load(hist)] == ["user", "assistant", "user", "assistant"]


def test_engine_refuses_keys_and_masks_secrets(root):
    hist = root / "outbox" / "x-chat.jsonl"
    asked = []

    def complete(system, user):
        asked.append(user)
        if "ФАЙЛИ, ЯКІ ТИ ПРОСИВ" in user:
            return "Ключ не показую."
        return "[READ: keys.txt]"
    a = R.ask("мій ключ sk-" + "a" * 20, complete, root, hist, role="chumak", rules="", speaker="Чумак")
    assert "файл із ключами — не читаю" in asked[1]
    assert "sk-aaaa" not in hist.read_text(encoding="utf-8") and "Ключ не показую" in a


def test_engine_marks_missing_paths_and_empty_question(root):
    hist = root / "outbox" / "x-chat.jsonl"
    a = R.ask("де звіт?", lambda s, u: "Дивись outbox/nema-takoho.md.", root, hist, role="chumak", rules="",
              speaker="Чумак")
    assert "Файлу «outbox/nema-takoho.md» на диску немає" in a
    assert R.ask("  ", lambda s, u: "x", root, hist, role="chumak", rules="", speaker="Чумак").startswith("Напиши")


def test_long_answers_only_for_long_questions(root):
    hist = root / "outbox" / "x-chat.jsonl"
    long_text = "Так. " + "слово " * 400
    calls = []

    def complete(system, user):
        calls.append(system)
        return long_text
    R.ask("привіт", complete, root, hist, role="chumak", rules="", speaker="Чумак", long_re=re.compile("план"))
    R.ask("дай план", complete, root, hist, role="chumak", rules="", speaker="Чумак", long_re=re.compile("план"))
    assert len(calls) == 2                      # EN/UA: no rewrite needed for length / довжина не переписується


# ---------------------------------------------------------------- Chumak conversation / розмова з Чумаком

def test_chumak_rules_and_evidence(root):
    assert "Характерник" in CC.RULES and "перевірити" in CC.RULES
    ev = CC.evidence(root)
    assert "знайшов 3 місця" in ev and "outbox/chumak/dante.md" in ev
    assert CC.evidence(root / "none").startswith("Звіту Чумака ще немає")


def test_chumak_ask_goes_through_the_engine(root):
    hist = root / "outbox" / "chumak-chat.jsonl"
    systems = []
    a = CC.ask("Де взяти грант?", lambda s, u: (systems.append(s), "Почни з NLnet, умови перевірити.")[1],
               root, hist)
    assert a.startswith("Почни з NLnet") and "Чумак Данте" in systems[0] and CC.RULES[:40] in systems[0]
    assert CC.load(hist)[-1]["text"].startswith("Почни з NLnet")


# ---------------------------------------------------------------- web functions / функції веб-панелі

def test_registry_has_chumak_with_everything():
    cfg = W.ROLE_WINDOWS["chumak"]
    for k in ("title", "icon", "about", "module", "hist", "report", "run", "hello"):
        assert cfg.get(k), k


def test_role_page_has_token_and_parts():
    page = W.role_page("chumak", TK)
    assert f'<meta name="dante-token" content="{TK}">' in page and "X-Dante-Token" in page
    for part in ("Чумак", "/api/role/chumak/ask", "/api/role/chumak/run", "/api/role/chumak/history",
                 "/api/role/chumak/report", "function md("):
        assert part in page, part
    assert W.role_page("nema", TK) is None


def test_role_ask_passes_evidence_and_history(root, monkeypatch):
    monkeypatch.setattr(W, "D", root)
    monkeypatch.setattr(W, "OUTBOX", root / "outbox")
    monkeypatch.setattr(W, "ACT", root / "outbox" / "activity")
    seen = []
    monkeypatch.setattr(W, "_best_complete", lambda: (lambda s, u: (seen.append(u), "Відповідь Чумака.")[1]))
    assert W.role_ask("chumak", "Що знайшов?") == "Відповідь Чумака."
    assert "знайшов 3 місця" in seen[0]
    assert W.role_history("chumak")[-1]["text"] == "Відповідь Чумака."
    assert "знайшов 3 місця" in W.role_report("chumak")
    assert W.role_ask("nema", "x").startswith("Немає такого вікна")
    assert W.role_ask("chumak", " ").startswith("Напиши")


def test_role_run_starts_once_in_background(root, monkeypatch):
    monkeypatch.setattr(W, "D", root)
    monkeypatch.setattr(W, "OUTBOX", root / "outbox")
    monkeypatch.setattr(W, "ACT", root / "outbox" / "activity")
    gate, calls = threading.Event(), []

    def slow_report(project="", about=""):
        calls.append((project, about))
        gate.wait(5)
        return {"places": 1}
    with mock.patch("dante.chumak.report", slow_report):
        first = W.role_run("chumak", {"project": "kalkulator", "about": "для ФОП"})
        second = W.role_run("chumak", {})
        gate.set()
        for _ in range(50):
            if not W.role_running("chumak"):
                break
            time.sleep(0.05)
    assert first.startswith("Почав збирати") and second.startswith("Уже збираю")
    assert calls == [("kalkulator", "для ФОП")]
    assert not W.role_running("chumak")
    assert (root / "outbox" / "activity" / "chumak.txt").read_text(encoding="utf-8") == "звіт готовий"
    assert W.role_run("nema", {}).startswith("Немає такого вікна")


def test_role_run_refuses_bad_project_name(root, monkeypatch):
    monkeypatch.setattr(W, "D", root)
    with mock.patch("dante.chumak.report") as rep:
        assert "назва" in W.role_run("chumak", {"project": "../x"})
    rep.assert_not_called()


def test_main_page_links_the_window():
    assert 'href="/role/chumak"' in W.PAGE


# ---------------------------------------------------------------- live server and security / сервер і безпека

class Live:
    def __init__(self):
        self.old = W._TOKEN["v"]
        W._TOKEN["v"] = TK
        self.srv = W.ExclusiveServer(("127.0.0.1", 0), W.H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.port = self.srv.server_address[1]

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()
        W._TOKEN["v"] = self.old

    def req(self, method, path, body=None, **h):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            c.request(method, path, body=body, headers=h)
            r = c.getresponse()
            return r.status, r.read().decode("utf-8", "replace")
        finally:
            c.close()


@pytest.fixture
def live():
    s = Live()
    yield s
    s.close()


def test_window_page_and_reads(live):
    st, page = live.req("GET", "/role/chumak")
    assert st == 200 and f'content="{TK}"' in page and "__DANTE_TOKEN__" not in page
    assert live.req("GET", "/role/nema")[0] == 404
    with mock.patch.object(W, "role_history", return_value=[{"role": "user", "text": "x"}]):
        st, txt = live.req("GET", "/api/role/chumak/history")
    assert st == 200 and json.loads(txt)["items"][0]["text"] == "x"
    with mock.patch.object(W, "role_report", return_value="звіт Чумака"):
        assert json.loads(live.req("GET", "/api/role/chumak/report")[1])["text"] == "звіт Чумака"


def test_ask_needs_token_and_own_origin(live):
    body = json.dumps({"msg": "привіт"}).encode("utf-8")
    own = f"http://127.0.0.1:{live.port}"
    with mock.patch.object(W, "role_ask", return_value="ok") as ask, \
            mock.patch.object(W, "role_run", return_value="Почав") as run:
        assert live.req("POST", "/api/role/chumak/ask", body, **{"Content-Type": "application/json",
                        "Origin": own})[0] == 403
        assert live.req("POST", "/api/role/chumak/ask", body, **{"Content-Type": "application/json",
                        "Origin": "https://evil.example", "X-Dante-Token": TK})[0] == 403
        assert live.req("POST", "/api/role/chumak/run", body, **{"Content-Type": "text/plain"})[0] == 403
        ask.assert_not_called()
        run.assert_not_called()
        st, txt = live.req("POST", "/api/role/chumak/ask", body, **{"Content-Type": "application/json",
                           "Origin": own, "X-Dante-Token": TK})
        assert st == 200 and json.loads(txt)["answer"] == "ok"
        ask.assert_called_once_with("chumak", "привіт")
        st, txt = live.req("POST", "/api/role/chumak/run", json.dumps({"project": "a"}).encode(), **{
            "Content-Type": "application/json", "Origin": own, "X-Dante-Token": TK})
        assert st == 200 and json.loads(txt)["answer"] == "Почав"
        assert live.req("POST", "/api/role/nema/ask", body, **{"Content-Type": "application/json",
                        "Origin": own, "X-Dante-Token": TK})[0] == 404


def test_window_script_parses(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed / node немає")
    page = W.role_page("chumak", TK)
    js = page[page.index("<script>") + len("<script>"):page.rindex("</script>")]
    f = tmp_path / "page.js"
    f.write_text(js, encoding="utf-8")
    r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
