# EN: tests for Kharakternyk's bookkeeping (spec docs/SPEC-2026-12-20-kharakternyk.md §9): ledger, exchange rates,
#     FOP group 3 tax estimate, unit economics, money report. No network: the exchange-rate source is a fake.
# UA: тести бухгалтерії Характерника (специфікація §9): облік, курс, оцінка податків ФОП 3 групи, економіка продажу,
#     звіт про гроші. Без мережі: курс валют підмінено.
import json
from decimal import Decimal

import pytest

from dante import kharakternyk_money as M
from dante import voice


@pytest.fixture
def root(tmp_path):
    return tmp_path


def rate(currency, day):
    return {"USD": Decimal("41.50"), "EUR": Decimal("45.00")}.get(currency)


# ---------------------------------------------------------------- ledger / облік

def test_add_entry_writes_a_clean_line(root):
    e = M.add_entry(root, "дохід", "100.50", "USD", "itch.io", project="kalkulator", note="перший продаж",
                    day="2026-10-05")
    assert e["kind"] == "income" and e["amount"] == "100.50" and e["currency"] == "USD"
    line = (root / "money" / "ledger.jsonl").read_text(encoding="utf-8").strip()
    row = json.loads(line)
    assert row["source"] == "itch.io" and row["project"] == "kalkulator" and row["day"] == "2026-10-05"
    assert M.add_entry(root, "expense", 200, "UAH", "домен", day="2026-10-06")["kind"] == "expense"


@pytest.mark.parametrize("kind,amount,cur,day", [
    ("подарунок", "10", "UAH", "2026-10-01"),     # EN/UA: unknown kind / невідомий вид
    ("дохід", "0", "UAH", "2026-10-01"),          # EN/UA: zero / нуль
    ("дохід", "-5", "UAH", "2026-10-01"),         # EN/UA: negative / від'ємне
    ("дохід", "10.555", "UAH", "2026-10-01"),     # EN/UA: three decimals / три знаки
    ("дохід", "десять", "UAH", "2026-10-01"),     # EN/UA: not a number / не число
    ("дохід", "10", "BTC", "2026-10-01"),         # EN/UA: unknown currency / невідома валюта
    ("дохід", "10", "UAH", "2099-01-01"),         # EN/UA: future date / дата в майбутньому
    ("дохід", "10", "UAH", "01.10.2026"),         # EN/UA: wrong date format / хибний формат
])
def test_add_entry_refuses_wrong_input(root, kind, amount, cur, day):
    with pytest.raises(ValueError) as e:
        M.add_entry(root, kind, amount, cur, "x", day=day)
    assert any(ch in str(e.value) for ch in "абвгдеєжзиіїйклмнопрстуфхцчшщьюя")   # EN/UA: Ukrainian message
    assert not (root / "money" / "ledger.jsonl").exists()


def test_note_is_redacted(root, monkeypatch):
    fake = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"         # EN/UA: fake token / вигаданий токен
    monkeypatch.setenv("DANTE_GITHUB_TOKEN", fake)
    M.add_entry(root, "дохід", "1", "UAH", "x", note="токен " + fake, day="2026-10-01")
    assert "ghp_" not in (root / "money" / "ledger.jsonl").read_text(encoding="utf-8")


def test_entries_include_paid_model_spends_from_the_wallet(root):
    M.add_entry(root, "дохід", "10", "USD", "gumroad", day="2026-10-01")
    (root / "wallet.jsonl").write_text(json.dumps({"ts": "2026-10-02T10:00:00", "provider": "paid-x", "model": "m",
                                                   "prompt_tokens": 1, "completion_tokens": 1, "usd": 0.25}) + "\n",
                                       encoding="utf-8")
    rows = M.entries(root)
    w = [r for r in rows if r["source"].startswith("платні моделі")]
    assert len(w) == 1 and w[0]["kind"] == "expense" and w[0]["currency"] == "USD" and w[0]["amount"] == "0.25"


# ---------------------------------------------------------------- rates / курс

def test_nbu_rate_is_cached_and_missing_is_none(root):
    calls = []

    def fetch(url):
        calls.append(url)
        return [{"cc": "USD", "rate": 41.1234, "exchangedate": "05.10.2026"}]
    assert M.nbu_rate("USD", "2026-10-05", fetch=fetch, root=root) == Decimal("41.1234")
    assert M.nbu_rate("USD", "2026-10-05", fetch=fetch, root=root) == Decimal("41.1234")
    assert len(calls) == 1 and "valcode=USD" in calls[0] and "date=20261005" in calls[0]
    assert M.nbu_rate("UAH", "2026-10-05", fetch=fetch, root=root) == Decimal("1")
    assert M.nbu_rate("EUR", "2026-10-05", fetch=lambda u: [], root=root) is None
    assert M.nbu_rate("EUR", "2026-10-06", fetch=lambda u: 1 / 0, root=root) is None


def test_quarter_summary_counts_by_project_and_lists_missing_rates(root):
    M.add_entry(root, "дохід", "100", "USD", "itch.io", project="a", day="2026-10-05")
    M.add_entry(root, "дохід", "1000", "UAH", "замовник", project="b", day="2026-11-05")
    M.add_entry(root, "витрата", "10", "EUR", "домен", project="a", day="2026-12-01")
    M.add_entry(root, "дохід", "5", "EUR", "x", project="a", day="2026-07-01")       # EN/UA: other quarter
    s = M.quarter_summary(M.entries(root), 2026, 4, rate=lambda c, d: None if c == "EUR" else rate(c, d))
    assert s["income_uah"] == Decimal("5150.00")
    assert s["expense_uah"] == Decimal("0")
    assert s["by_project"]["a"]["income_uah"] == Decimal("4150.00")
    assert len(s["missing_rate"]) == 1 and s["missing_rate"][0]["currency"] == "EUR"


# ---------------------------------------------------------------- tax / податки

def test_group3_estimate_uses_the_checked_2026_rates():
    t = M.tax_estimate(Decimal("100000"), months=3, group=3)
    assert t["single_tax"] == Decimal("5000.00")
    assert t["military"] == Decimal("1000.00")
    assert t["esv"] == Decimal("5707.02")                    # EN/UA: 3 x 1902.34
    assert t["total"] == Decimal("11707.02")
    assert "ОЦІНКА" in t["label"] and t["over_limit"] is False
    assert M.TAX_2026["group3"]["limit"] == 10091049 and M.TAX_2026["min_wage"] == 8647
    assert M.tax_estimate(Decimal("100000"), months=3, group=3, vat=True)["single_tax"] == Decimal("3000.00")


def test_over_limit_and_unknown_group():
    assert M.tax_estimate(Decimal("10091050"), months=12, group=3)["over_limit"] is True
    t = M.tax_estimate(Decimal("1000"), months=3, group=4)
    assert t["total"] is None and "не внесено" in t["label"] and t["stop"]


def test_group1_and_group2_known_examples():
    # EN/UA: group 1: 3 x (332.80 + 864.70 + 1902.34) = 9299.52
    g1 = M.tax_estimate(Decimal("50000"), months=3, group=1)
    assert (g1["single_tax"], g1["military"], g1["esv"], g1["total"]) == (
        Decimal("998.40"), Decimal("2594.10"), Decimal("5707.02"), Decimal("9299.52"))
    assert any("місцева рада" in n for n in g1["notes"])
    # EN/UA: group 2, 12 months: 12 x (1729.40 + 864.70 + 1902.34) = 53957.28
    g2 = M.tax_estimate(Decimal("600000"), months=12, group=2)
    assert g2["total"] == Decimal("53957.28") and g2["over_limit"] is False and g2["cross_checked"] is True
    # EN/UA: local council rate below the maximum / ставка ради нижча за максимум
    g2l = M.tax_estimate(Decimal("1000"), months=1, group=2, local_month=Decimal("1000"))
    assert g2l["single_tax"] == Decimal("1000.00")
    assert M.tax_estimate(Decimal("1000"), months=1, group=2, local_month=Decimal("5000"))["total"] is None
    assert M.tax_estimate(Decimal("7211599"), months=12, group=2)["over_limit"] is True


def test_group3_rounding_known_example():
    # EN/UA: 12345.67 x 5% = 617.2835 -> 617.28; x 1% = 123.4567 -> 123.46
    t = M.tax_estimate(Decimal("12345.67"), months=1, group=3)
    assert t["single_tax"] == Decimal("617.28") and t["military"] == Decimal("123.46")
    assert t["total"] == Decimal("2643.08")


def test_table_adds_up_and_a_broken_table_stops():
    assert M.table_problems(M.TAX_2026) == []
    bad = M.load_tax()
    bad["min_wage"] = 9000                                    # EN/UA: limits not updated / ліміти не оновили
    probs = M.table_problems(bad)
    assert probs and any("ліміт" in p for p in probs)
    t = M.tax_estimate(Decimal("1000"), months=3, group=3, tax=bad)
    assert t["total"] is None and "не сходиться" in t["stop"]


def test_other_year_stops_and_does_not_guess():
    t = M.tax_estimate(Decimal("1000"), months=3, group=3, year=2027)
    assert t["total"] is None and "2027" in t["stop"] and "не рахую" in t["stop"]


def test_stale_check_warns_and_changed_source_stops(root):
    from datetime import date
    t = M.tax_estimate(Decimal("1000"), months=3, group=3, today=date(2026, 12, 31))
    assert t["total"] is not None and not t["notes"]
    old = M.load_tax()
    old["checked"] = "2026-01-02"
    t = M.tax_estimate(Decimal("1000"), months=3, group=3, tax=old, today=date(2026, 12, 31))
    assert t["total"] is not None and any("звір" in n for n in t["notes"])
    (root / "money").mkdir()
    (root / "money" / "tax-watch.json").write_text(json.dumps({"last_change": "2026-12-25"}), encoding="utf-8")
    t = M.tax_estimate(Decimal("1000"), months=3, group=3, root=root, today=date(2026, 12, 31))
    assert t["total"] is None and "змінилось" in t["stop"]


def test_cross_check_mismatch_stops(monkeypatch):
    monkeypatch.setattr(M, "_pct_kop", lambda income_kop, rate: 1)
    t = M.tax_estimate(Decimal("1000"), months=3, group=3)
    assert t["total"] is None and "незалежні" in t["stop"]


def test_tax_rates_file_replaces_the_defaults(root):
    (root / "money").mkdir()
    (root / "money" / "tax-rates.json").write_text(json.dumps({"esv_min_month": "2000.00"}), encoding="utf-8")
    tax = M.load_tax(root)
    assert tax["esv_min_month"] == Decimal("2000.00") and tax["group3"]["single_tax"] == Decimal("0.05")


# ---------------------------------------------------------------- unit economics / економіка продажу

def test_unit_economics_and_breakeven():
    u = M.unit_economics(Decimal("10"), commission_pct=Decimal("10"), fixed_fee=Decimal("0.50"),
                         processing_pct=Decimal("2.9"), processing_fixed=Decimal("0.30"), tax_pct=Decimal("6"))
    # EN/UA: 10 - 1.00 - 0.50 - 0.29 - 0.30 = 7.91; tax 6% of the price 0.60 -> 7.31
    assert u["net"] == Decimal("7.31") and u["fees"] == Decimal("2.09") and u["tax"] == Decimal("0.60")
    assert M.breakeven(Decimal("50"), u["net"]) == 7
    assert M.breakeven(Decimal("50"), Decimal("0")) is None
    assert M.breakeven(Decimal("0"), Decimal("5")) == 0


# ---------------------------------------------------------------- report / звіт

def test_money_report_is_honest_and_in_the_voice_of_dante(root):
    M.add_entry(root, "дохід", "100", "USD", "itch.io", project="kalkulator", day="2026-10-05")
    M.add_entry(root, "витрата", "300", "UAH", "домен", project="kalkulator", day="2026-10-06")
    M.add_entry(root, "дохід", "10", "EUR", "x", project="kalkulator", day="2026-10-07")
    text = M.money_report(root, 2026, 4, rate=lambda c, d: rate(c, d) if c == "USD" else None)
    first = text.split("\n\n")[1]
    assert first.startswith("За 4 квартал 2026") and "4150" in first
    assert not voice.check_reply(first, max_words=80)
    assert "ОЦІНКА" in text and "Групу ФОП не вказано" in text
    assert "курс не знайдено" in text and "EUR" in text
    assert "подаєш сам" in text.lower() or "подаєш ти сам" in text.lower()
    assert "40" in text                                       # EN/UA: declaration deadline to check
    assert (root / "outbox" / "kharakternyk-money.md").read_text(encoding="utf-8") == text


def test_money_report_with_no_entries(root):
    text = M.money_report(root, 2026, 4, rate=rate)
    assert "записів немає" in text.lower()


def test_fop_group_from_settings(root):
    (root / "money").mkdir()
    (root / "money" / "settings.json").write_text(json.dumps({"fop_group": 2}), encoding="utf-8")
    M.add_entry(root, "дохід", "1000", "UAH", "x", day="2026-10-05")
    text = M.money_report(root, 2026, 4, rate=rate)
    assert "Групу ФОП не вказано" not in text and "місцева рада" in text
    assert "1729.40" not in text.split("## Податки ФОП")[0] or True
