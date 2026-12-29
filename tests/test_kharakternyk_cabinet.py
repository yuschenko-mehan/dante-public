# EN: tests for the Electronic Cabinet SIMULATOR and Kharakternyk filing into it (2026-12-29): the form's rows and
#     checks, receipts and journal, Mykola's yes before every filing, the real transport is only designed and never
#     files, the books are reconciled with the receipt, card data is masked everywhere. No network.
# UA: тести СИМУЛЯТОРА Електронного кабінету і подання в нього Характерником (29.12.2026): рядки й перевірки форми,
#     квитанції й журнал, «так» Миколи перед кожним поданням, справжній транспорт лише спроєктований і ніколи не
#     подає, облік звіряється з квитанцією, дані карток скрізь масковано. Без мережі.
import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from dante import kharakternyk as K
from dante import kharakternyk_cabinet as CAB
from dante import kharakternyk_cabinet_sim as S
from dante import kharakternyk_money as M

REPO = Path(__file__).resolve().parents[1]
DAY = date(2027, 1, 20)                 # EN/UA: before the year deadline 09.02.2027 / до строку річної
RATE = lambda c, d: Decimal("41.50")    # noqa: E731  EN/UA: fixed NBU rate, no network / курс без мережі
# EN/UA: test card data is built at run time, so no card number sits in the source / вигадані, складаються під час тесту
PAN = "4111 " + " ".join(["1111"] * 3)            # EN/UA: a well-known test Visa number (passes Luhn) / тестовий номер Visa
IBAN = "UA21" + "3223130000026007233566001"


def yes(q):
    return True


def no(q):
    return False


@pytest.fixture
def root(tmp_path, monkeypatch):
    def offline(*a, **k):
        raise AssertionError("мережа в симуляторі заборонена")
    monkeypatch.setattr("urllib.request.urlopen", offline)
    for day, amount in (("2026-02-10", "1000.00"), ("2026-05-03", "2500.50"), ("2026-08-01", "300"),
                        ("2026-11-20", "1234.56")):
        M.add_entry(tmp_path, "дохід", amount, "USD", "itch.io", day=day)
    return tmp_path


def file_year(root):
    return [CAB.file(root, 2026, q, confirm=yes, rate=RATE, today=DAY) for q in (1, 2, 3, 4)]


def decl(root, q=1, **over):
    d, probs = CAB.build_declaration(root, 2026, q, rate=RATE, transport=CAB.simulator(root), today=DAY)
    assert not probs
    d.update(over)
    return d


# ---------------------------------------------------------------- the whole year / увесь рік

def test_four_quarters_are_registered_with_running_totals_and_match_the_books(root):
    res = file_year(root)
    assert [r["status"] for r in res] == ["filed"] * 4 and all(r["diffs"] == [] for r in res)
    rows = [r["declaration"]["rows"] for r in res]
    # EN/UA: running total and rows 13/24 from the previous declaration / наростаючий підсумок і рядки 13, 24
    assert rows[0]["08"] == "41500.00" and rows[0]["13"] == "0.00" and rows[0]["11"] == "2075.00"
    for a, b in zip(rows, rows[1:]):
        assert b["13"] == a["12"] and b["24"] == a["23"] and S.kop(b["08"]) > S.kop(a["08"])
    y = rows[3]
    assert y["08"] == "208954.99" and y["11"] == "10447.75" and y["23"] == "2089.55"
    assert S.kop(y["14"]) == S.kop(y["12"]) - S.kop(y["13"]) and S.kop(y["25"]) == S.kop(y["23"]) - S.kop(y["24"])
    # EN/UA: annex 1 only with the year: 12 × minimum ESV 2026 / додаток 1 лише з річною
    assert res[0]["declaration"]["annex1"] is None and y["21"] == S.uah(12 * 190234)
    j = CAB.simulator(root).journal()
    assert len(j) == 4 and all(r["simulator"] is True and r["status"] == "accepted" for r in j)
    for r in res:
        rec = Path(root) / "money" / "cabinet-sim" / "receipts"
        assert S.BANNER in (rec / f"{r['result']['reg_no']}-1.txt").read_text(encoding="utf-8")
        assert "ЗАРЕЄСТРОВАНО (симуляція)" in (rec / f"{r['result']['reg_no']}-2.txt").read_text(encoding="utf-8")
    report = (Path(root) / "outbox" / "kharakternyk" / "fop" / "simulator-2026-Q4.md").read_text(encoding="utf-8")
    assert report.startswith("# СИМУЛЯТОР") and S.BANNER in report and "F0103309" in report and "КЕП" in report
    assert "Квитанція збігається з обліком" in report


def test_vat_payer_uses_row_05_and_3_percent(root):
    (Path(root) / "money" / "settings.json").write_text(json.dumps({"fop_group": 3, "vat": True}), encoding="utf-8")
    r = CAB.file(root, 2026, 1, confirm=yes, rate=RATE, today=DAY)
    assert r["status"] == "filed"
    rows = r["declaration"]["rows"]
    assert rows["05"] == "41500.00" and rows["06"] == "0.00" and rows["10"] == "1245.00" and rows["11"] == "0.00"


def test_over_the_limit_goes_to_row_07_at_15_percent(root):
    M.add_entry(root, "дохід", "300000", "USD", "великий замовник", day="2026-03-01")
    r = CAB.file(root, 2026, 1, confirm=yes, rate=RATE, today=DAY)
    rows = r["declaration"]["rows"]
    assert r["status"] == "filed" and rows["06"] == "10091049.00"
    assert S.kop(rows["07"]) == S.kop(rows["08"]) - 1009104900 and rows["09"] == S.uah(S.pct_kop(S.kop(rows["07"]),
                                                                                                  15, 100))
    assert any("рядок 07" in w for w in r["result"]["warnings"])


# ---------------------------------------------------------------- simulator checks / перевірки симулятора

def check(root, d, today=DAY):
    return CAB.simulator(root).check(d, today)


def test_simulator_catches_wrong_arithmetic(root):
    d = decl(root)
    d["rows"]["11"] = "2075.01"
    err, _, _ = check(root, d)
    assert any("рядок 11" in e for e in err) and any("рядок 12" not in e for e in err)
    d = decl(root)
    d["rows"]["08"] = "1.00"
    assert any("рядок 08" in e for e in check(root, d)[0])
    d = decl(root)
    d["rows"]["23"] = "0.00"
    assert any("рядок 23" in e for e in check(root, d)[0])


def test_simulator_checks_rows_13_and_24_against_the_previous_declaration(root):
    CAB.file(root, 2026, 1, confirm=yes, rate=RATE, today=DAY)
    d = decl(root, 2)
    d["rows"]["13"], d["rows"]["14.1"], d["rows"]["14"] = "0.00", d["rows"]["12"], d["rows"]["12"]
    err, _, _ = check(root, d)
    assert any("рядок 13" in e and "рядку 12" in e for e in err)


def test_repeated_and_new_filings(root):
    CAB.file(root, 2026, 1, confirm=yes, rate=RATE, today=DAY)
    err, _, _ = check(root, decl(root, 1))
    assert any("уже зареєстровано" in e for e in err)
    err, _, _ = check(root, decl(root, 1, type="звітна нова"))
    assert any("строк подання" in e and "минув" in e for e in err)      # EN/UA: Q1 deadline passed / строк минув
    file_year_rest = [CAB.file(root, 2026, q, confirm=yes, rate=RATE, today=DAY) for q in (2, 3, 4)]
    assert all(r["status"] == "filed" for r in file_year_rest)
    r = CAB.file(root, 2026, 4, confirm=yes, rate=RATE, today=DAY, kind="звітна нова")
    assert r["status"] == "filed"                    # EN/UA: before 09.02.2027 / до строку
    fresh = S.CabinetSimulator(root)
    assert fresh.accepted(2026, 4)["type"] == "звітна нова"
    err, _, _ = check(root, decl(root, 3, type="звітна нова"))
    assert any("минув" in e for e in err)                # EN/UA: Q3 deadline 09.11.2026 passed / строк минув


def test_new_filing_without_a_previous_one_and_amending_are_rejected(root):
    assert any("нічого немає" in e for e in check(root, decl(root, 1, type="звітна нова"))[0])
    assert any("уточнюючу" in e for e in check(root, decl(root, 1, type="уточнююча"))[0])


def test_period_not_ended_wrong_form_no_simulator_mark_other_group(root):
    assert any("не закінчився" in e for e in check(root, decl(root, 4), today=date(2026, 12, 30))[0])
    assert any("F0103309" in e for e in check(root, decl(root, form="F0100000"))[0])
    assert any("симулятор" in e for e in check(root, decl(root, simulator=False))[0])
    assert any("лише декларацію 3 групи" in e for e in check(root, decl(root, group=2))[0])
    assert check(root, None)[0]


def test_annex_1_rules(root):
    d = decl(root, 1)
    d["annex1"] = {"months": [], "total": "0"}
    assert any("лише з річною" in e for e in check(root, d)[0])
    for q in (1, 2, 3):
        CAB.file(root, 2026, q, confirm=yes, rate=RATE, today=DAY)
    y = decl(root, 4)
    no_annex = dict(y, annex1=None)
    assert any("без додатка 1" in e for e in check(root, no_annex)[0])
    low = json.loads(json.dumps(y))
    low["annex1"]["months"][0]["base"] = "8000.00"
    err = check(root, low)[0]
    assert any("менша за мінімальну зарплату" in e for e in err) and any("внесок" in e for e in err)
    assert not check(root, y)[0]


def test_limit_without_row_07_is_rejected(root):
    d = decl(root)
    big = "10091049.01"
    d["rows"].update({"06": big, "08": big, "11": S.uah(S.pct_kop(S.kop(big), 5, 100))})
    d["rows"]["12"] = d["rows"]["14.1"] = d["rows"]["14"] = d["rows"]["11"]
    d["rows"]["23"] = d["rows"]["25"] = S.uah(S.pct_kop(S.kop(big), 1, 100))
    err = check(root, d)[0]
    assert err == [e for e in err if "ліміт" in e] and err


def test_rnokpp_checked_and_masked_in_the_journal(root):
    good = "1234567899"                 # EN/UA: control digit computed by hand / контрольна цифра пораховано вручну
    assert S.rnokpp_ok(good) and not S.rnokpp_ok("1234567890") and not S.rnokpp_ok("12345")
    d = decl(root)
    d["header"]["rnokpp"] = "1234567890"
    assert any("РНОКПП" in e for e in check(root, d)[0])
    d["header"]["rnokpp"] = good
    res = CAB.simulator(root).submit(d, DAY)
    assert res["status"] == "accepted"
    raw = (Path(root) / "money" / "cabinet-sim" / "journal.jsonl").read_text(encoding="utf-8")
    assert good not in raw and "******7899" in raw


# ---------------------------------------------------------------- Mykola's control / контроль Миколи

def test_nothing_is_filed_without_mykolas_yes(root):
    r = CAB.file(root, 2026, 1, confirm=None, rate=RATE, today=DAY)
    assert r["status"] == "stopped" and "Чекає твого так" in r["text"] and CAB.simulator(root).journal() == []
    assert "симулятор" in (Path(root) / "outbox" / "kharakternyk" / "waiting.md").read_text(encoding="utf-8")
    r = CAB.file(root, 2026, 1, confirm=no, rate=RATE, today=DAY)
    assert r["status"] == "stopped" and CAB.simulator(root).journal() == []
    asked = []
    CAB.file(root, 2026, 1, confirm=lambda q: asked.append(q) or True, rate=RATE, today=DAY)
    assert len(asked) == 1 and "СИМУЛЯТОР" in asked[0] and "41500.00" in asked[0]
    j = (Path(root) / "outbox" / "kharakternyk" / "journal.jsonl").read_text(encoding="utf-8")
    assert j.count('"cabinet"') == 3


def test_real_transport_is_only_designed_and_never_files(root):
    called = []

    class Real(CAB.RealCabinetTransport):
        def submit(self, d, today=None):
            called.append(d)
            return super().submit(d, today)
    r = CAB.file(root, 2026, 1, confirm=yes, transport=Real(), rate=RATE, today=DAY)
    assert r["status"] == "mykola" and called == [] and "сам" in r["text"] and "КЕП" in r["text"]
    with pytest.raises(CAB.RealFilingNotAllowed):
        CAB.RealCabinetTransport().submit(r["declaration"])
    # EN/UA: no transport has a way to pay or move money / жоден транспорт не вміє платити
    for t in (CAB.RealCabinetTransport, S.CabinetSimulator):
        assert not [n for n in dir(t) if re.search(r"pay|transfer|card|bank", n, re.I)]


def test_stops_instead_of_guessing(root, monkeypatch):
    M.add_entry(root, "дохід", "10", "EUR", "без курсу", day="2026-03-02")
    r = CAB.file(root, 2026, 1, confirm=yes, rate=lambda c, d: None if c == "EUR" else Decimal("41.50"), today=DAY)
    assert r["status"] == "stopped" and "без курсу" in r["text"] and CAB.simulator(root).journal() == []
    real = M.tax_estimate

    def off(*a, **k):
        e = real(*a, **k)
        e["single_tax"] += Decimal("0.01")
        return e
    monkeypatch.setattr(M, "tax_estimate", off)
    r = CAB.file(root, 2026, 1, confirm=yes, rate=RATE, today=DAY)
    assert r["status"] == "stopped" and "не збіглися" in r["text"]


def test_2027_needs_mykolas_rates_first(tmp_path):
    p = tmp_path / "money" / "ledger.jsonl"
    p.parent.mkdir(parents=True)
    p.write_text(json.dumps({"id": "x", "kind": "income", "amount": "100.00", "currency": "UAH", "day": "2027-02-01"})
                 + "\n", encoding="utf-8")
    r = CAB.file(tmp_path, 2027, 1, confirm=yes, rate=RATE, today=date(2027, 4, 15))
    assert r["status"] == "stopped" and "ставки 2027" in r["text"]


def test_reconcile_spots_a_receipt_that_differs_from_the_books(root):
    d = decl(root)
    assert CAB.reconcile(d, {"rows": dict(d["rows"])}, d) == []
    bad = dict(d["rows"], **{"14": "1.00"})
    assert any("рядок 14" in x for x in CAB.reconcile(d, {"rows": bad}, d))
    fresh = json.loads(json.dumps(d))
    fresh["rows"]["08"] = "1.00"
    assert any("облік зараз" in x for x in CAB.reconcile(d, {"rows": dict(d["rows"])}, fresh))


def test_rejected_filing_is_reported_with_reasons(root):
    class Strict(S.CabinetSimulator):
        def check(self, d, today=None):
            err, warn, k = super().check(d, today)
            return err + ["вигадана помилка кабінету"], warn, k
    r = CAB.file(root, 2026, 1, confirm=yes, transport=Strict(root), rate=RATE, today=DAY)
    assert r["status"] == "rejected" and "НЕ ПРИЙНЯВ" in r["text"] and "вигадана помилка кабінету" in r["text"]
    assert CAB.simulator(root).accepted(2026, 1) is None


def test_console_commands(root, capsys, monkeypatch):
    monkeypatch.setattr(M, "default_rate", lambda root=None: RATE)
    assert K.main(["симулятор"], root=root) == 0
    assert "нічого немає" in capsys.readouterr().out
    assert K.main(["симулятор", "подати", "2026", "1"], root=root) == 1     # EN/UA: no console -> no yes / без консолі
    assert "нічого не подано" in capsys.readouterr().out and CAB.simulator(root).journal() == []
    assert "симулятор подати" in (REPO / "kharakternyk.bat").read_text(encoding="utf-8")


# ---------------------------------------------------------------- cards / картки

def test_card_data_is_masked(root):
    t = K.mask_cards(f"картка {PAN}, ще {PAN.replace(' ', '-')}, {PAN.replace(' ', '')}; CVV: 123; cvc2 987; "
                     f"PIN 4321; рахунок {IBAN}")
    assert "4111 1111" not in t and "41111111" not in t and t.count("**** 1111") == 3
    assert "123" not in t and "987" not in t and "4321" not in t and "6001" in t and IBAN not in t
    assert K.mask_cards("замовлення 1234567890123 сума 2026-12-29") == "замовлення 1234567890123 сума 2026-12-29"
    assert K.mask_cards("дохід 208954.99 і 10091049.00 грн") == "дохід 208954.99 і 10091049.00 грн"
    row = M.add_entry(root, "витрата", "10", "USD", f"оплата карткою {PAN}", note=f"cvv 555, {IBAN}")
    raw = (Path(root) / "money" / "ledger.jsonl").read_text(encoding="utf-8")
    assert PAN not in raw and "555" not in raw and IBAN not in raw and row["source"].endswith("**** 1111")
    K._journal(root, {"text": f"картка {PAN}"})
    assert PAN not in (Path(root) / "outbox" / "kharakternyk" / "journal.jsonl").read_text(encoding="utf-8")


def test_no_card_like_numbers_in_kharakternyk_code():
    for p in list((REPO / "dante").glob("kharakternyk*.py")):
        for m in re.finditer(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)", p.read_text(encoding="utf-8")):
            d = re.sub(r"\D", "", m.group(0))
            assert not K._luhn(d), f"{p.name}: схоже на номер картки"
