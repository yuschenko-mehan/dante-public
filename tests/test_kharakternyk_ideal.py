# EN: Kharakternyk brought to working order (2026-12-29): honest secret scan of real code, clear publish results,
#     tiny paid spends not hidden, 2027 rates only after Mykola's yes, robot pages are not "law changes", fresh money
#     facts in the chat, portable report path in kharakternyk.bat. Old tests are not changed.
# UA: Характерник доведений до робочого стану (29.12.2026): чесна перевірка ключів у справжньому коді, зрозумілий
#     результат публікації, дрібні платні витрати не ховаються, ставки 2027 лише після «так» Миколи, сторінка-перевірка
#     на робота — не «зміна закону», свіжі гроші в розмові, шлях до звіту в kharakternyk.bat не прив'язаний до C:.
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from dante import kharakternyk as K
from dante import kharakternyk_chat as KC
from dante import kharakternyk_fop as F
from dante import kharakternyk_money as M

REPO = Path(__file__).resolve().parents[1]
FAKE = "ghp_" + "Zx81Kq0Lm2Np3Rs4Tu5Vw6Yz7"            # EN/UA: fake, built at run time / вигаданий


def yes(q):
    return True


def no(q):
    return False


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.delenv("DANTE_GITHUB_TOKEN", raising=False)
    p = tmp_path / "projects" / "kalkulator"
    p.mkdir(parents=True)
    (p / "README.md").write_text("# Калькулятор\n\n" + "Рахує податки ФОП третьої групи без інтернету. " * 8,
                                 encoding="utf-8")
    (p / "VERSION").write_text("0.3.0", encoding="utf-8")
    return tmp_path


# ---------------------------------------------------------------- secret scan / перевірка ключів

@pytest.mark.parametrize("line", [
    "token = os.environ.get(TOKEN_ENV, '')",
    "SECRET_RE = re.compile(r'...')",
    "_ENV_SECRET = re.compile(r'TOKEN|KEY')",
    "token = secrets.token_urlsafe()",
    "token = load_or_make_token(base)",
    "API_KEY=значення, TOKEN=значення",
    "if not password:\n    errors.append('x')",
    "Token = C:\\\\DANTE\\\\web-token.txt;",
    "token={TOKEN}",
])
def test_code_lines_are_not_secrets(line):
    assert not K.SCAN_RE.search(line), line


@pytest.mark.parametrize("line", [
    f"token={FAKE}",
    "password = \"Hunter2Hunter2x9\"",
    "MY_API_KEY=aB3dE5fG7hJ9kL1m",
    "пароль: Qwerty12345678",
    "gsk_" + "ABCDEFGHIJKLMNOPQRSTUV",
])
def test_real_looking_keys_are_found(line):
    assert K.SCAN_RE.search(line), line


def test_keys_in_tests_are_a_warning_and_in_the_project_a_blocker(root):
    p = root / "projects" / "kalkulator"
    (p / "tests").mkdir()
    (p / "tests" / "test_api.py").write_text(f"T = '{FAKE}'\n", encoding="utf-8")
    (p / "app.py").write_text("token = os.environ.get('X')\n", encoding="utf-8")
    a = K.analyze(root, "kalkulator")
    assert a["blockers"] == [] and {c["key"]: c["ok"] for c in a["checks"]}["secrets"]
    assert a["warnings"] and "tests" in a["warnings"][0] and FAKE not in json.dumps(a, ensure_ascii=False)
    (p / "settings.ini").write_text(f"token={FAKE}\n", encoding="utf-8")
    a = K.analyze(root, "kalkulator")
    assert a["blockers"] and "settings.ini" in a["blockers"][0]


def test_dantes_own_code_has_no_false_blockers(tmp_path):
    # EN: before 2026-12-29 the scan found 10 "secrets" in DANTE's own code, so DANTE could never be published.
    # UA: до 29.12.2026 перевірка знаходила 10 «секретів» у власному коді Данте, тож Данте ніколи не публікувався.
    import shutil
    dst = tmp_path / "dante"
    shutil.copytree(REPO, dst, ignore=shutil.ignore_patterns(".git", "__pycache__", "graphify-out", "site", "fonts"))
    a = K.analyze(tmp_path, "")
    assert a["blockers"] == [], a["blockers"]


# ---------------------------------------------------------------- publishing / публікація

def _ready(root, monkeypatch):
    monkeypatch.setenv("DANTE_GITHUB_TOKEN", FAKE)
    p = root / "projects" / "kalkulator"
    (p / "kharakternyk.json").write_text(json.dumps({"github_repo": "me/kalk"}), encoding="utf-8")
    return p


def test_existing_tag_says_what_to_do(root, monkeypatch):
    _ready(root, monkeypatch)
    r = K.publish(root, "kalkulator", "github", confirm=yes, http=lambda *a: (422, {"message": f"exists {FAKE}"}),
                  say=lambda *a, **k: "")
    assert r["status"] == "stopped" and "422" in r["text"] and "VERSION" in r["text"] and FAKE not in r["text"]


def test_published_text_counts_files(root, monkeypatch):
    p = _ready(root, monkeypatch)
    (p / "dist").mkdir()
    (p / "dist" / "a.zip").write_bytes(b"PK")
    (p / "dist" / "b.exe").write_bytes(b"MZ")

    def http(method, url, headers, body):
        if "uploads" in url:
            return (500, {}) if "b.exe" in url else (201, {})
        return 201, {"html_url": "https://github.com/me/kalk/releases/tag/v0.3.0",
                     "upload_url": "https://uploads.github.com/repos/me/kalk/releases/1/assets{?name,label}"}
    r = K.publish(root, "kalkulator", "github", confirm=yes, http=http, say=lambda *a, **k: "")
    assert r["status"] == "published" and "1 з 2" in r["text"] and "b.exe" in r["text"]


def test_release_without_build_says_so(root, monkeypatch):
    _ready(root, monkeypatch)
    http = lambda *a: (201, {"html_url": "https://github.com/me/kalk/releases/tag/v0.3.0", "upload_url": "u{x}"})
    r = K.publish(root, "kalkulator", "github", confirm=yes, http=http, say=lambda *a, **k: "")
    assert r["status"] == "published" and "dist" in r["text"]


# ---------------------------------------------------------------- wallet / платні моделі

def test_tiny_paid_calls_are_summed_not_hidden(tmp_path):
    rows = [{"ts": "2026-10-02T10:00:00", "provider": "paid-x", "usd": 0.0004}] * 3 + \
           [{"ts": "2026-10-02T11:00:00", "provider": "paid-y", "usd": 0.25},
            {"ts": "2026-10-03T09:00:00", "provider": "paid-x", "usd": 0.000001}]
    (tmp_path / "wallet.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    w = {(r["day"], r["source"]): r for r in M.entries(tmp_path)}
    assert w[("2026-10-02", "платні моделі (paid-x)")]["amount"] == "0.01"
    assert "0.0012" in w[("2026-10-02", "платні моделі (paid-x)")]["note"]
    assert w[("2026-10-02", "платні моделі (paid-y)")]["amount"] == "0.25"
    assert w[("2026-10-03", "платні моделі (paid-x)")]["amount"] == "0.01"
    assert len(w) == 3


# ---------------------------------------------------------------- 2027 rates / ставки 2027

def test_2027_table_adds_up_and_matches_the_budget():
    t = M.TAX_2027_PROPOSED
    assert M.table_problems(t) == []
    assert t["min_wage"] == 9546 and t["esv_min_month"] == Decimal("2100.12") and t["group3"]["limit"] == 11140182
    assert all("2026" in v or "ДПС" in v or "ПКУ" in v for v in t["sources"].values())


def test_2027_rates_need_mykolas_yes(root):
    t = M.tax_estimate(Decimal("100000"), 3, 3, year=2027, root=root, today=date(2027, 3, 1))
    assert t["total"] is None and "ставки 2027" in t["stop"] and "не рахую" in t["stop"]
    assert M.confirm_rates(root, 2027)["written"] is False
    assert M.confirm_rates(root, 2027, confirm=no)["written"] is False
    assert not (root / "money" / "tax-rates-2027.json").exists()
    asked = []
    r = M.confirm_rates(root, 2027, confirm=lambda q: asked.append(q) or True, today=date(2026, 12, 30))
    assert r["written"] and "9546" in asked[0] and "7eminar" in asked[0]
    t = M.tax_estimate(Decimal("100000"), 3, 3, year=2027, root=root, today=date(2027, 3, 1))
    assert (t["single_tax"], t["military"], t["esv"], t["total"]) == (
        Decimal("5000.00"), Decimal("1000.00"), Decimal("6300.36"), Decimal("12300.36"))
    # EN/UA: the 2026 declaration still uses the 2026 table / декларація за 2026 і далі за таблицею 2026
    t26 = M.tax_estimate(Decimal("100000"), 3, 3, year=2026, root=root, today=date(2027, 1, 15))
    assert t26["esv"] == Decimal("5707.02")


def test_old_rates_file_stays_with_its_year(root):
    M.confirm_rates(root, 2027, confirm=yes, today=date(2026, 12, 30))
    (root / "money" / "tax-rates.json").write_text(json.dumps({"esv_min_month": "2000.00"}), encoding="utf-8")
    assert M.load_tax(root, 2027)["esv_min_month"] == Decimal("2100.12")
    assert M.load_tax(root, 2026)["esv_min_month"] == Decimal("2000.00")
    (root / "money" / "tax-rates.json").write_text(json.dumps({"year": 2027, "esv_min_month": "2100.12"}),
                                                   encoding="utf-8")
    assert M.load_tax(root, 2026)["year"] == 2026


def test_unknown_year_has_no_table(root):
    r = M.confirm_rates(root, 2031, confirm=yes)
    assert r["written"] is False and "немає" in r["text"]


def test_confirmed_rates_clear_a_source_change_stop(root):
    (root / "money").mkdir()
    (root / "money" / "tax-watch.json").write_text(json.dumps({"last_change": "2027-01-10"}), encoding="utf-8")
    M.confirm_rates(root, 2027, confirm=yes, today=date(2026, 12, 30))
    t = M.tax_estimate(Decimal("1000"), 3, 3, year=2027, root=root, today=date(2027, 1, 20))
    assert t["total"] is None and "змінилось" in t["stop"]
    M.confirm_rates(root, 2027, confirm=yes, today=date(2027, 1, 20))
    t = M.tax_estimate(Decimal("1000"), 3, 3, year=2027, root=root, today=date(2027, 1, 20))
    assert t["total"] is not None


def test_console_command_without_a_person_writes_nothing(root, capsys):
    assert K.main(["ставки", "2027"], root=root) == 1
    assert "2100.12" in capsys.readouterr().out and not (root / "money" / "tax-rates-2027.json").exists()


def test_report_reminds_about_next_years_rates_in_december(root):
    K.report(root, "kalkulator", say=lambda *a, **k: "", fetch=lambda u: "ok", rate=lambda c, d: Decimal("41"),
             today=date(2026, 12, 29))
    text = (root / "outbox" / "kharakternyk-report.md").read_text(encoding="utf-8")
    assert "kharakternyk.bat ставки 2027" in text
    M.confirm_rates(root, 2027, confirm=yes, today=date(2026, 12, 29))
    K.report(root, "kalkulator", say=lambda *a, **k: "", fetch=lambda u: "ok", rate=lambda c, d: Decimal("41"),
             today=date(2026, 12, 29))
    assert "ставки 2027" not in (root / "outbox" / "kharakternyk-report.md").read_text(encoding="utf-8")


# ---------------------------------------------------------------- watching the law / стеження за законом

def test_robot_page_is_not_a_change_of_the_law(tmp_path):
    law = "<html>Податковий кодекс. Редакція від 01.12.2026, підстава ...</html>"
    pages = {u: law for u, _ in F.SOURCES}
    F.watch_sources(tmp_path, fetch_text=lambda u: pages[u], today=date(2026, 12, 20))
    first = F.SOURCES[0][0]
    pages[first] = "<html>Підтвердіть, що ви не робот</html>"
    r = F.watch_sources(tmp_path, fetch_text=lambda u: pages[u], today=date(2026, 12, 21))
    assert r["changed"] == [] and first in r["failed"]
    state = json.loads((tmp_path / "money" / "tax-watch.json").read_text(encoding="utf-8"))
    assert "last_change" not in state and state["prints"][first].startswith("edition:")
    pages[first] = law.replace("01.12.2026", "25.12.2026")
    r = F.watch_sources(tmp_path, fetch_text=lambda u: pages[u], today=date(2026, 12, 26))
    assert r["changed"] == [first] and "ставки 2026" in r["summary"]


# ---------------------------------------------------------------- chat / розмова

def test_chat_has_fresh_money_without_network(tmp_path):
    M.add_entry(tmp_path, "дохід", "1500", "UAH", "замовник", day=date.today().isoformat())
    M.add_entry(tmp_path, "дохід", "10", "USD", "gumroad", day=date.today().isoformat())
    ev = KC.evidence(tmp_path)
    assert "ГРОШІ ЗАРАЗ" in ev and "1500.00" in ev and "без курсу" in ev
    assert not (tmp_path / "apps" / "apps.json").exists()


def test_chat_lists_apps_when_there_are_some(tmp_path):
    (tmp_path / "apps").mkdir()
    (tmp_path / "apps" / "apps.json").write_text(json.dumps([{"key": "poruch", "name": "Poruch",
                                                              "package": "ua.poruch.app"}]), encoding="utf-8")
    assert "ua.poruch.app" in KC.evidence(tmp_path)


def test_chat_window_is_wired_in_the_dashboard():
    from dante import webform as W
    cfg = W.ROLE_WINDOWS["kharakternyk"]
    assert cfg["module"] == "dante.kharakternyk_chat" and cfg["run"] == "dante.kharakternyk:run"
    assert hasattr(KC, "evidence") and hasattr(KC, "ask") and callable(K.run)


# ---------------------------------------------------------------- kharakternyk.bat

def test_bat_opens_the_report_in_the_real_root():
    bat = (REPO / "kharakternyk.bat").read_text(encoding="utf-8")
    assert "C:\\DANTE\\outbox" not in bat and "DANTE_ROOT" in bat and "ставки" in bat
