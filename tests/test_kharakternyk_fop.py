# EN: tests for Kharakternyk's FOP part (spec §11): opening plan, tax calendar, reminders, declaration draft, world
#     notes, watching official sources. No network.
# UA: тести ФОП-частини Характерника (специфікація §11): план відкриття, податковий календар, нагадування, чернетка
#     декларації, нотатки про дохід з-за кордону, стеження за офіційними джерелами. Без мережі.
from datetime import date
from decimal import Decimal

from dante import kharakternyk_fop as F
from dante import kharakternyk_money as M


def test_opening_plan_leaves_signing_to_mykola_and_stores_no_personal_data(tmp_path):
    steps = F.opening_plan("Продаю калькулятор податків для Windows")
    who = {s["who"] for s in steps}
    assert who == {"Характерник", "Микола"}
    signing = [s for s in steps if s["who"] == "Микола"]
    assert any("Дія" in s["what"] and "підпис" in s["what"].lower() for s in signing)
    assert any("62.01" in s["what"] for s in steps) and all(s.get("check") is not None for s in steps)
    text = F.prepare_opening(tmp_path, "Продаю калькулятор")
    saved = (tmp_path / "outbox" / "kharakternyk" / "fop" / "opening.md").read_text(encoding="utf-8")
    assert saved == text and "безкоштовн" in text and "звірити" in text
    assert "[впишеш сам у Дії]" in text and "ІПН" in text and not any(ch.isdigit() for ch in text.split("ІПН")[1][:30])


def test_tax_calendar_2027_group3():
    cal = F.tax_calendar(2027, group=3)
    by = {(c["kind"], c["quarter"]): c for c in cal}
    # EN/UA: Q4 2026 declaration: 40 days after 31.12 = 09.02.2027 (Tuesday) / вівторок
    assert by[("declaration", 4)]["date"] == date(2027, 2, 9) and by[("declaration", 4)]["year"] == 2026
    # EN/UA: payment 10 days after the deadline = 19.02.2027 (Friday)
    assert by[("payment", 4)]["date"] == date(2027, 2, 19)
    # EN/UA: Q1: 31.03 + 40 = 10.05.2027 (Monday) / понеділок
    assert by[("declaration", 1)]["date"] == date(2027, 5, 10)
    # EN/UA: ESV for Q1 by 20.04.2027
    assert by[("esv", 1)]["date"] == date(2027, 4, 20)
    for c in cal:
        assert c["who"] == "Микола" and c["source"] and c["check"] is True and c["date"].weekday() < 5


def test_weekend_moves_to_monday():
    cal = F.tax_calendar(2026, group=3)
    q1 = next(c for c in cal if c["kind"] == "declaration" and c["quarter"] == 1 and c["year"] == 2026)
    assert q1["date"] == date(2026, 5, 11)               # EN/UA: 10.05.2026 is Sunday / неділя
    assert F.tax_calendar(2026, group=4) == []


def test_calendar_groups_1_and_2():
    for g in (1, 2):
        cal = F.tax_calendar(2027, group=g)
        monthly = [c for c in cal if c["kind"] == "monthly"]
        assert len(monthly) == 12 and all(c["date"].day >= 20 for c in monthly)
        assert next(c for c in monthly if c["date"].month == 3)["date"] == date(2027, 3, 22)   # EN/UA: 20.03 is Sat
        dec = next(c for c in cal if c["kind"] == "declaration")
        assert dec["year"] == 2026 and dec["date"] == date(2027, 3, 1) and "річн" in dec["what"]


def test_upcoming_reminders():
    up = F.upcoming(date(2027, 1, 25), days=30, group=3)
    assert [u["kind"] for u in up] == ["declaration", "payment"]
    assert up[0]["days_left"] == 15 and "декларац" in up[0]["what"]
    assert F.upcoming(date(2027, 1, 25), days=5) == []


def test_declaration_draft_is_cumulative_and_stops_at_signature(tmp_path):
    M.add_entry(tmp_path, "дохід", "1000", "UAH", "a", day="2026-02-01")
    M.add_entry(tmp_path, "дохід", "2000", "UAH", "b", day="2026-05-01")
    M.add_entry(tmp_path, "дохід", "50", "USD", "c", day="2026-05-02")
    text = F.declaration_draft(tmp_path, 2026, 2, rate=lambda c, d: Decimal("40") if c == "USD" else None)
    assert "5000.00" in text                              # EN/UA: cumulative / наростаючим підсумком
    assert "4000.00" in text                              # EN/UA: the quarter itself / сам квартал
    assert "ОЦІНКА" in text and "підписуєш і подаєш сам" in text.lower() and "Електронн" in text
    assert (tmp_path / "outbox" / "kharakternyk" / "fop" / "declaration-2026-Q2.md").exists()


def test_world_notes_are_marked_to_check():
    assert len(F.WORLD) >= 3 and all("звірити" in w for w in F.WORLD)
    assert any("НБУ" in w for w in F.WORLD) and any("W-8BEN" in w for w in F.WORLD)


def test_watch_sources_signals_change_not_rates(tmp_path):
    pages = {u: "сторінка 1" for u, _ in F.SOURCES}
    r1 = F.watch_sources(tmp_path, fetch_text=lambda u: pages[u])
    assert r1["changed"] == [] and len(r1["checked"]) == len(F.SOURCES)
    first = F.SOURCES[0][0]
    pages[first] = "сторінка 2"
    r2 = F.watch_sources(tmp_path, fetch_text=lambda u: pages[u])
    assert r2["changed"] == [first] and "звір" in r2["summary"]
    r3 = F.watch_sources(tmp_path, fetch_text=lambda u: 1 / 0)
    assert r3["failed"] and r3["changed"] == []
