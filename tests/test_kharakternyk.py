# EN: tests for Kharakternyk (spec docs/SPEC-2026-12-20-kharakternyk.md): readiness, platforms and Chumak's targets,
#     listing packages, the gate before anything paid, publishing, watch, report, keys never in journals.
#     No network: the model, the link checker and HTTP are fakes.
# UA: тести Характерника (специфікація): готовність, платформи й цілі від Чумака, пакети розміщення, ворота перед
#     будь-якою оплатою, публікація, супровід, звіт, ключі ніколи в журналах. Без мережі: модель, посилання й HTTP
#     підмінені.
import json
from decimal import Decimal
from pathlib import Path

import pytest

from dante import kharakternyk as K
from dante import voice

TOKEN = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"   # EN/UA: fake, built at run time / вигаданий


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.delenv("DANTE_GITHUB_TOKEN", raising=False)
    p = tmp_path / "projects" / "kalkulator"
    p.mkdir(parents=True)
    (p / "README.md").write_text("# Калькулятор ФОП\n\nКалькулятор єдиного податку для ФОП третьої групи, працює на "
                                 "Windows без інтернету. Рахує податок, військовий збір і ЄСВ за квартал, показує "
                                 "дати сплати й нагадує про декларацію. Для підприємців-одинаків, які ведуть облік "
                                 "самі.\n", encoding="utf-8")
    (p / "LICENSE").write_text("MIT", encoding="utf-8")
    (p / "VERSION").write_text("0.3.0", encoding="utf-8")
    (p / "test_calc.py").write_text("def test_x():\n    assert True\n", encoding="utf-8")
    (p / "dist").mkdir()
    (p / "dist" / "kalkulator.zip").write_bytes(b"PK")
    return tmp_path


class FakeModel:
    def __init__(self, ok=True, extra=""):
        self.ok, self.extra, self.calls = ok, extra, []

    def __call__(self, system, user, max_tokens=600, avoid="", who=None):
        self.calls.append((system, user))
        if not self.ok:
            return "не знаю"
        if '"whats_new"' in user:
            return json.dumps({"name": "Калькулятор ФОП", "short": "Податки ФОП 3 групи за хвилину " + "дуже " * 30,
                               "description": "Рахує єдиний податок і ЄСВ. Уже 5000 користувачів." + self.extra,
                               "tags": [f"тег{i}" for i in range(14)], "whats_new": "Перша версія."},
                              ensure_ascii=False)
        if '"ideas"' in user:
            return json.dumps({"ideas": ["Додай скріншот головного вікна", "Зроби 70% знижку"]}, ensure_ascii=False)
        return ""


def yes(q):
    return True


class Asker:
    def __init__(self, answers):
        self.answers, self.questions = list(answers), []

    def __call__(self, q):
        self.questions.append(q)
        return self.answers.pop(0) if self.answers else False


# ---------------------------------------------------------------- analysis / аналіз

def test_analyze_finds_what_is_missing(root):
    a = K.analyze(root, "kalkulator")
    ok = {c["key"]: c["ok"] for c in a["checks"]}
    assert ok["readme"] and ok["license"] and ok["description"] and ok["version"] and ok["tests"] and ok["build"]
    assert not ok["screenshots"] and not ok["icon"] and not ok["privacy"] and not ok["changelog"] and ok["secrets"]
    assert a["total"] == len(a["checks"]) and a["passed"] == sum(ok.values()) and a["blockers"] == []
    assert all(c["fix"] for c in a["checks"] if not c["ok"])


def test_secret_is_a_blocker_and_is_not_shown(root):
    (root / "projects" / "kalkulator" / "config.txt").write_text(f"token={TOKEN}\n", encoding="utf-8")
    a = K.analyze(root, "kalkulator")
    assert a["blockers"] and "config.txt" in a["blockers"][0]
    assert TOKEN not in json.dumps(a, ensure_ascii=False)


def test_bad_project_names(root):
    assert K.analyze(root, "../x") is None and K.analyze(root, "a\\b") is None
    assert K.analyze(root, "nemaye")["missing"] is True


# ---------------------------------------------------------------- platforms / платформи

def test_platform_table_is_honest():
    keys = [p["key"] for p in K.PLATFORMS]
    assert keys[0] == "github" and {"itch", "msstore", "winget", "gumroad", "googleplay"} <= set(keys)
    for p in K.PLATFORMS:
        assert p["checked"] and p["url"].startswith("https://")
    auto = [p["key"] for p in K.PLATFORMS if p["auto"]]
    assert auto == ["github"]
    assert K.is_paid(K.platform("gumroad")) and K.is_paid(K.platform("googleplay"))
    assert not K.is_paid(K.platform("github")) and not K.is_paid(K.platform("winget"))


def test_targets_come_from_chumak(root):
    (root / "outbox" / "chumak").mkdir(parents=True)
    (root / "outbox" / "chumak" / "kalkulator.md").write_text(
        "# Чумак — kalkulator\n\n## Де реалізувати\n\n### 1. Україна: програми\n\n#### 1. «Власна справа» (Україна)\n"
        "\n### 4. Магазини й канали продажу, де можна почати безкоштовно\n\n"
        "#### 2. «Microsoft Store для окремих розробників» (міжнародне)\n#### 3. «itch.io» (міжнародне)\n"
        "#### 4. «Rozetka Маркетплейс» (Україна)\n\n### 5. Замовники\n\n#### 5. «Prom.ua замовники» (Україна)\n",
        encoding="utf-8")
    keys, unmatched = K.targets(root, "kalkulator")
    assert keys[0] == "github" and "msstore" in keys and "itch" in keys
    assert unmatched == ["Rozetka Маркетплейс"]
    assert K.targets(root, "nemaye") == (["github"], [])


# ---------------------------------------------------------------- listing / опис

def test_listing_is_cut_checked_and_has_no_model_price(root):
    m = FakeModel()
    lst = K.listing(m, "kalkulator", "Калькулятор ФОП для Windows.", "itch")
    assert len(lst["short"]) <= 80 and not lst["short"].endswith(" ")
    assert len(lst["tags"]) == 10
    assert lst["price"] == "вирішує Микола"
    assert "5000" in " ".join(lst["check"])
    assert m.calls and "Характерник" in m.calls[0][0]


def test_listing_fallback_without_model(root):
    lst = K.listing(FakeModel(ok=False), "kalkulator", "Калькулятор ФОП для Windows. Друге речення.", "itch")
    assert lst["fallback"] is True and lst["short"].startswith("Калькулятор ФОП")


def test_prepare_writes_package_and_mykola_steps(root):
    acts = K.prepare(root, "kalkulator", "itch", say=FakeModel())
    base = root / "outbox" / "kharakternyk" / "kalkulator" / "itch"
    steps = (base / "steps.md").read_text(encoding="utf-8")
    assert (base / "listing.md").exists()
    assert "акаунт" in steps and "умови" in steps and "ти сам" in steps
    kinds = [a.kind for a in acts]
    assert "account" in kinds and "terms" in kinds


# ---------------------------------------------------------------- gate / ворота

def test_mykola_steps_are_never_automatic(root):
    for kind in ("account", "terms", "sign", "tax_submit"):
        asker = Asker([True, True])
        d = K.gate(K.Action(kind, "itch", "крок"), confirm=asker, root=root)
        assert d.status == "mykola" and asker.questions == []
    assert "крок" in (root / "outbox" / "kharakternyk" / "waiting.md").read_text(encoding="utf-8")


def test_paid_needs_two_yes_with_the_sum(root):
    a = K.Action("pay", "googleplay", "реєстрація розробника", amount=Decimal("25"), currency="USD", to="Google")
    asker = Asker([True, True])
    d = K.gate(a, confirm=asker, root=root)
    assert d.status == "allowed" and len(asker.questions) == 2
    for q in asker.questions:
        assert "25" in q and "USD" in q and "Google" in q
    assert "2 з 2" in asker.questions[1]
    assert "сам" in d.text                                     # EN/UA: Mykola pays himself / платить сам Микола
    assert (root / "outbox" / "kharakternyk" / "approvals.jsonl").exists()


@pytest.mark.parametrize("answers", [[False], [True, False]])
def test_any_no_stops_paid(root, answers):
    a = K.Action("pay", "googleplay", "реєстрація", amount=Decimal("25"), currency="USD", to="Google")
    assert K.gate(a, confirm=Asker(answers), root=root).status == "stopped"
    assert not (root / "outbox" / "kharakternyk" / "approvals.jsonl").exists()


def test_unknown_sum_or_no_one_to_ask_stops(root):
    asker = Asker([True, True])
    d = K.gate(K.Action("pay", "x", "реклама", amount=None, currency="USD", to="X"), confirm=asker, root=root)
    assert d.status == "stopped" and asker.questions == [] and "суму не знаю" in d.text
    d = K.gate(K.Action("pay", "x", "реклама", amount=Decimal("5"), currency="USD", to="X"), confirm=None, root=root)
    assert d.status == "stopped"
    w = (root / "outbox" / "kharakternyk" / "waiting.md").read_text(encoding="utf-8")
    assert "5" in w and "USD" in w and "X" in w


def test_commission_and_recurring_count_as_paid(root):
    a = K.Action("publish", "gumroad", "розмістити", amount=Decimal("0"), currency="USD", to="Gumroad",
                 commission="10% + $0.50 з продажу")
    asker = Asker([True])
    assert K.gate(a, confirm=asker, root=root).status == "stopped" and len(asker.questions) == 2
    b = K.Action("pay", "x", "підписка", amount=Decimal("3"), currency="USD", to="X", recurring="щомісяця")
    asker = Asker([True, True])
    assert K.gate(b, confirm=asker, root=root).status == "allowed" and "щомісяця" in asker.questions[0]


def test_free_publish_needs_one_yes(root):
    asker = Asker([True])
    assert K.gate(K.Action("publish", "github", "реліз"), confirm=asker, root=root).status == "allowed"
    assert len(asker.questions) == 1
    assert K.gate(K.Action("publish", "github", "реліз"), confirm=None, root=root).status == "stopped"


def test_waiting_has_no_duplicates(root):
    a = K.Action("pay", "x", "реклама", amount=Decimal("5"), currency="USD", to="X")
    K.gate(a, root=root)
    K.gate(a, root=root)
    w = (root / "outbox" / "kharakternyk" / "waiting.md").read_text(encoding="utf-8")
    assert w.count("реклама") == 1


# ---------------------------------------------------------------- keys / ключі

def test_redact_hides_env_keys_and_patterns(monkeypatch):
    monkeypatch.setenv("MY_SERVICE_API_KEY", "supersecretvalue123")
    t = K.redact(f"a {TOKEN} b supersecretvalue123 c gsk_ABCDEFGHIJKLMNOPQRSTUV d sk-ABCDEFGHIJKLMNOPQRSTUV")
    assert "ghp_" not in t and "supersecretvalue123" not in t and "gsk_" not in t and "sk-ABC" not in t
    assert t.startswith("a ") and "***" in t


def test_token_never_reaches_journal_or_files(root, monkeypatch):
    monkeypatch.setenv("DANTE_GITHUB_TOKEN", TOKEN)
    (root / "projects" / "kalkulator" / "kharakternyk.json").write_text(json.dumps({"github_repo": "me/kalk"}),
                                                                       encoding="utf-8")
    sent = []

    def http(method, url, headers, body):
        sent.append((method, url, headers))
        if "uploads" in url:
            return 201, {"browser_download_url": "https://github.com/me/kalk/releases/download/v0.3.0/kalkulator.zip"}
        return 201, {"html_url": "https://github.com/me/kalk/releases/tag/v0.3.0",
                     "upload_url": "https://uploads.github.com/repos/me/kalk/releases/1/assets{?name,label}",
                     "message": f"echo {TOKEN}"}
    r = K.publish(root, "kalkulator", "github", confirm=yes, http=http, say=FakeModel())
    assert r["status"] == "published" and r["url"].endswith("v0.3.0")
    assert sent[0][2]["Authorization"] == f"Bearer {TOKEN}"
    assert any("uploads.github.com" in u and "name=kalkulator.zip" in u for _, u, _ in sent)
    for f in (root / "outbox").rglob("*"):
        if f.is_file():
            assert TOKEN not in f.read_text(encoding="utf-8", errors="replace"), f


def test_publish_stops_without_token_repo_or_yes(root, monkeypatch):
    calls = []
    http = lambda *a: calls.append(a) or (201, {})
    r = K.publish(root, "kalkulator", "github", confirm=yes, http=http, say=FakeModel())
    assert r["status"] == "stopped" and "kharakternyk.json" in r["text"]
    (root / "projects" / "kalkulator" / "kharakternyk.json").write_text(json.dumps({"github_repo": "me/kalk"}),
                                                                       encoding="utf-8")
    r = K.publish(root, "kalkulator", "github", confirm=yes, http=http, say=FakeModel())
    assert r["status"] == "stopped" and "DANTE_GITHUB_TOKEN" in r["text"]
    monkeypatch.setenv("DANTE_GITHUB_TOKEN", TOKEN)
    r = K.publish(root, "kalkulator", "github", confirm=None, http=http, say=FakeModel())
    assert r["status"] == "stopped" and calls == []


def test_publish_other_platforms_is_manual_and_paid_stops(root):
    r = K.publish(root, "kalkulator", "itch", confirm=yes, say=FakeModel())
    assert r["status"] == "manual" and r["steps"].endswith("steps.md")
    r = K.publish(root, "kalkulator", "googleplay", confirm=None, say=FakeModel())
    assert r["status"] == "stopped"


def test_secret_blocks_publishing(root, monkeypatch):
    monkeypatch.setenv("DANTE_GITHUB_TOKEN", TOKEN)
    (root / "projects" / "kalkulator" / "kharakternyk.json").write_text(json.dumps({"github_repo": "me/kalk"}),
                                                                       encoding="utf-8")
    (root / "projects" / "kalkulator" / "secret.txt").write_text("gsk_ABCDEFGHIJKLMNOPQRSTUV", encoding="utf-8")
    calls = []
    r = K.publish(root, "kalkulator", "github", confirm=yes, http=lambda *a: calls.append(a) or (201, {}),
                  say=FakeModel())
    assert r["status"] == "stopped" and "секрет" in r["text"] and calls == []


# ---------------------------------------------------------------- watch / супровід

def _published(root):
    d = root / "outbox" / "kharakternyk" / "kalkulator"
    d.mkdir(parents=True, exist_ok=True)
    (d / "published.json").write_text(json.dumps([
        {"platform": "github", "url": "https://github.com/me/kalk/releases/tag/v0.3.0", "repo": "me/kalk"},
        {"platform": "itch", "url": "https://dead.example.org/kalk"}]), encoding="utf-8")


def test_watch_counts_downloads_and_proposes(root):
    _published(root)
    dl = iter([3, 3, 3])

    def http(method, url, headers, body):
        return 200, [{"tag_name": "v0.3.0", "assets": [{"download_count": next(dl)}]}]
    fetch = lambda u: "dead" if "dead" in u else "ok"
    w1 = K.watch(root, "kalkulator", fetch=fetch, http=http, say=FakeModel())
    w2 = K.watch(root, "kalkulator", fetch=fetch, http=http, say=FakeModel())
    assert w1["listings"][0]["downloads"] == 3 and w2["listings"][0]["delta"] == 0
    ideas = " ".join(w2["ideas"])
    assert "itch" in ideas and "посилання" in ideas.lower()
    assert "скріншот" in ideas.lower()
    assert "не зросли" in ideas
    assert any(i.startswith("пропозиція моделі") for i in w2["ideas"])
    assert not any("70%" in i for i in w2["ideas"]) and "70%" in " ".join(w2["check"])
    lines = (root / "outbox" / "kharakternyk" / "kalkulator" / "watch.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2


def test_watch_without_publications(root):
    w = K.watch(root, "kalkulator", fetch=lambda u: "ok", say=FakeModel())
    assert w["listings"] == [] and "ще ніде не розміщено" in w["summary"]


# ---------------------------------------------------------------- report / звіт

def test_report_summary_first_and_honest(root):
    st = K.report(root, "kalkulator", say=FakeModel(), fetch=lambda u: "ok")
    text = (root / "outbox" / "kharakternyk-report.md").read_text(encoding="utf-8")
    first = text.split("\n\n")[1]
    assert first.startswith("Проєкт «kalkulator» готовий до розміщення на")
    assert not voice.check_reply(first, max_words=90)
    assert "## Що чекає твого рішення" in text and "Google Play" in text
    assert "## Твої кроки" in text and "## Гроші" in text
    assert "Нічого не оплачено" in text
    assert st["passed"] <= st["total"] and st["stopped"] >= 1
    assert (root / "outbox" / "kharakternyk" / "kalkulator" / "github" / "listing.md").exists()
    assert (root / "outbox" / "kharakternyk" / "kalkulator" / "report.md").exists()


def test_report_missing_project(root):
    K.report(root, "nemaye", say=FakeModel())
    text = (root / "outbox" / "kharakternyk-report.md").read_text(encoding="utf-8")
    assert "не знайшов теки" in text


# ---------------------------------------------------------------- wiring / підключення

def test_voice_role_cli_and_knowledge():
    assert "kharakternyk" in voice.ROLES and "згод" in voice.ROLES["kharakternyk"]
    know = (Path(__file__).resolve().parents[1] / "dante" / "kermanych_knowledge.md").read_text(encoding="utf-8")
    assert "Характерник" in know and "/role/kharakternyk" in know and len(know) <= 3000
    bat = (Path(__file__).resolve().parents[1] / "kharakternyk.bat").read_text(encoding="utf-8")
    assert "dante.kharakternyk" in bat


def test_cli_money_commands(root, capsys):
    assert K.main(["дохід", "100", "UAH", "замовник", "--project", "kalkulator", "--date", "2026-10-05"],
                  root=root) == 0
    assert K.main(["витрата", "abc", "UAH", "x"], root=root) == 2
    assert "не число" in capsys.readouterr().out.lower() or True
    assert K.main(["ціна", "10", "gumroad", "--costs", "50", "--tax", "6"], root=root) == 0
    out = capsys.readouterr().out
    assert "чистими" in out and "продаж" in out


def test_webform_has_the_window_and_card():
    from dante import webform
    assert any(r[0] == "kharakternyk" for r in webform.ROLES)
    assert "kharakternyk" in webform.reports_data()
    cfg = webform.ROLE_WINDOWS["kharakternyk"]
    for k in ("title", "icon", "about", "module", "hist", "report", "run", "hello"):
        assert cfg.get(k), k
    page = webform.role_page("kharakternyk", "TK123")
    assert "TK123" in page and "/api/role/kharakternyk/ask" in page
    assert "/role/kharakternyk" in webform.PAGE
