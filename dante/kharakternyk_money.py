"""
kharakternyk_money.py — bookkeeping of Kharakternyk: ledger of income and expenses, NBU exchange rates, FOP tax
                        estimate, unit economics and the money report.
kharakternyk_money.py — бухгалтерія Характерника: облік доходів і витрат, курс НБУ, оцінка податків ФОП, економіка
                        продажу і звіт про гроші.

EN: Spec docs/SPEC-2026-12-20-kharakternyk.md §9, §11. Mykola, 2026-12-20: "so that they do not mess up the taxes".
    Therefore every sum is computed here in code with Decimal (never by a model), the rates live in one table with the
    source and the date they were checked, the table is checked against its own formulas (limits = N minimum wages
    and so on), every tax sum is computed twice by two independent ways (Decimal and whole kopecks), and when the
    table is for another year, does not add up, or an official source changed after the check, the estimate STOPS and
    says what to check instead of guessing. Standard library only.
UA: Микола 20.12.2026: «аби вони з податками не налажали». Тому кожна сума рахується тут у коді через Decimal (ніколи
    моделлю), ставки — в одній таблиці з джерелом і датою звірки, таблиця перевіряється за власними формулами (ліміти =
    N мінімальних зарплат тощо), кожна сума податку рахується двічі двома незалежними способами (Decimal і цілі
    копійки), а коли таблиця на інший рік, не сходиться або офіційне джерело змінилось після звірки — оцінка
    ЗУПИНЯЄТЬСЯ і каже, що звірити, а не вгадує.
"""
from __future__ import annotations

import copy
import json
import re
import uuid
from datetime import date, datetime
from decimal import ROUND_HALF_UP, ROUND_UP, Decimal, InvalidOperation
from pathlib import Path

from dante.paths import ROOT  # EN: portable root (C:\\DANTE by default) / UA: корінь не прив'язаний до диска C
D = ROOT
CURRENCIES = ("UAH", "USD", "EUR")
KINDS = {"дохід": "income", "income": "income", "витрата": "expense", "expense": "expense"}
CENT = Decimal("0.01")
STALE_DAYS = 180                       # EN/UA: older check -> warning / давніша звірка — попередження

# EN: tax rates for 2026, checked by Claude on 2026-12-20 by web search. Each figure has its source.
#     For a new year put money\tax-rates.json next to the ledger (same keys); the table is checked by its formulas.
# UA: ставки на 2026, звірені Claude 20.12.2026 пошуком. Кожна цифра має джерело. На новий рік — money\tax-rates.json
#     (ті самі ключі); таблиця перевіряється за власними формулами.
TAX_2026 = {
    "year": 2026,
    "checked": "2026-12-20",
    "min_wage": 8647,                  # EN/UA: minimum wage on 01.01 / мінімальна зарплата на 01.01
    "subsistence": 3328,               # EN/UA: subsistence minimum for able-bodied / прожитковий мінімум працездатних
    "esv_rate": Decimal("0.22"),
    "esv_min_month": Decimal("1902.34"),
    "group1": {"single_tax_max_month": Decimal("332.80"), "military_month": Decimal("864.70"), "limit": 1444049},
    "group2": {"single_tax_max_month": Decimal("1729.40"), "military_month": Decimal("864.70"), "limit": 7211598},
    "group3": {"single_tax": Decimal("0.05"), "single_tax_vat": Decimal("0.03"), "military": Decimal("0.01"),
               "limit": 10091049},
    "sources": {
        "min_wage, subsistence, limits, esv, group 1-2 single tax":
            "buhplatforma.com.ua/news/109554 (29.12.2025, закон про держбюджет 2026)",
        "group 3 rates, military 1%": "buhplatforma.com.ua/news/109482 (29.12.2025, ДПС у Київській області)",
        "military levy groups 1, 2: 10% of minimum wage, by the 20th monthly":
            "news.dtkt.ua/simple/individual-single-tax/106746",
        "deadlines group 3: declaration 40 days, payment 10 days after":
            "kherson.tax.gov.ua (пам'ятка ДПС «Сплата податків і подання звітності ФОП»)",
        "deadlines groups 1, 2: single tax and military by the 20th of the current month":
            "cv.tax.gov.ua (брошура ДПС для 1-2 груп, пп. 295.1, 295.2 ПКУ)",
    },
}
# EN: rates for 2027, checked by Claude on 2026-12-29 in two independent sources (and by the formulas below). They are a
#     PROPOSAL: estimates for 2027 use them only after Mykola looks at them and confirms with `kharakternyk.bat ставки
#     2027`, which writes money\tax-rates-2027.json with the date of his check. Without it 2027 still stops.
# UA: ставки на 2027, звірені Claude 29.12.2026 у двох незалежних джерелах (і за формулами нижче). Це ПРОПОЗИЦІЯ: оцінки
#     на 2027 беруть їх лише після того, як Микола перегляне й підтвердить командою `kharakternyk.bat ставки 2027`
#     (вона пише money\tax-rates-2027.json із датою його звірки). Без цього 2027 і далі зупиняється.
TAX_2027_PROPOSED = {
    "year": 2027,
    "checked": "2026-12-29",
    "min_wage": 9546,
    "subsistence": 3691,
    "esv_rate": Decimal("0.22"),
    "esv_min_month": Decimal("2100.12"),
    "group1": {"single_tax_max_month": Decimal("369.10"), "military_month": Decimal("954.60"), "limit": 1594182},
    "group2": {"single_tax_max_month": Decimal("1909.20"), "military_month": Decimal("954.60"), "limit": 7961364},
    "group3": {"single_tax": Decimal("0.05"), "single_tax_vat": Decimal("0.03"), "military": Decimal("0.01"),
               "limit": 11140182},
    "sources": {
        "min_wage, subsistence, esv, limits, groups 1-3, military":
            "7eminar.ua/news/27715 (29.12.2026, за Законом про Держбюджет-2027 від 10.12.2026 № 5119-IX)",
        "the same figures, budget signed 23.12.2026, published 24.12.2026":
            "news.dtkt.ua/simple/individual-single-tax/112049 (11.12.2026, з приміткою про підпис)",
        "deadlines group 3: declaration 40 days, payment 10 days after":
            TAX_2026["sources"]["deadlines group 3: declaration 40 days, payment 10 days after"],
        "deadlines groups 1, 2: single tax and military by the 20th of the current month":
            TAX_2026["sources"]["deadlines groups 1, 2: single tax and military by the 20th of the current month"],
    },
}
PROPOSED = {2026: TAX_2026, 2027: TAX_2027_PROPOSED}

# EN/UA: formulas the table must satisfy (cross-check of the table itself) / формули, яким має відповідати таблиця
LIMIT_WAGES = {"group1": 167, "group2": 834, "group3": 1167}

LABEL = "ОЦІНКА — звір із чинними ставками (податкова, бухгалтер)"


# ---------------------------------------------------------------- helpers / допоміжне

def _money_dir(root: Path) -> Path:
    return Path(root) / "money"


def _q(x) -> Decimal:
    return Decimal(x).quantize(CENT, rounding=ROUND_HALF_UP)


def _redact(text: str) -> str:
    from dante.kharakternyk import redact
    return redact(text)


def _dec(value, what: str = "сума") -> Decimal:
    try:
        d = Decimal(str(value).strip().replace(",", "."))
    except (InvalidOperation, ValueError):
        raise ValueError(f"{what}: «{value}» — не число")
    if not d.is_finite():
        raise ValueError(f"{what}: «{value}» — не число")
    return d


# ---------------------------------------------------------------- ledger / облік

def add_entry(root: Path, kind: str, amount, currency: str, source: str, project: str = "", note: str = "",
              day: str | None = None, doc: str = "") -> dict:
    """EN: append one income or expense to money\\ledger.jsonl. Wrong input -> ValueError (Ukrainian message).
       UA: додати один дохід чи витрату. Хибні дані -> ValueError з українським поясненням."""
    k = KINDS.get(str(kind).strip().casefold())
    if not k:
        raise ValueError(f"вид «{kind}» невідомий: пиши «дохід» або «витрата»")
    a = _dec(amount)
    if a <= 0:
        raise ValueError("сума має бути більша за нуль")
    if a != a.quantize(CENT):
        raise ValueError("сума: не більше двох знаків після коми (копійки, центи)")
    cur = str(currency).strip().upper()
    if cur not in CURRENCIES:
        raise ValueError(f"валюта «{currency}» невідома: можна {', '.join(CURRENCIES)}")
    day = day or date.today().isoformat()
    try:
        d = date.fromisoformat(str(day))
    except ValueError:
        raise ValueError(f"дата «{day}»: пиши як 2026-10-05 (рік-місяць-день)")
    if d > date.today():
        raise ValueError(f"дата {day} ще не настала: записую лише те, що вже сталося")
    row = {"id": uuid.uuid4().hex[:10], "kind": k, "amount": str(_q(a)), "currency": cur, "day": d.isoformat(),
           "source": _redact(str(source).strip())[:120] or "без джерела", "project": str(project).strip()[:60],
           "note": _redact(str(note).strip())[:300], "doc": _redact(str(doc).strip())[:200],
           "written": datetime.now().isoformat(timespec="seconds")}
    p = _money_dir(root) / "ledger.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def entries(root: Path) -> list[dict]:
    """EN: ledger rows + paid model spends from wallet.jsonl (as expenses in USD): nothing paid is hidden.
       UA: рядки обліку + витрати на платні моделі з wallet.jsonl (як витрати в USD): нічого платного не сховано."""
    out = []
    for p in (_money_dir(root) / "ledger.jsonl",):
        try:
            for line in p.read_text(encoding="utf-8").splitlines():
                try:
                    r = json.loads(line)
                    if r.get("kind") in ("income", "expense") and r.get("currency") in CURRENCIES:
                        out.append(r)
                except Exception:
                    continue
        except Exception:
            pass
    # EN: paid model calls cost fractions of a cent each (wallet keeps 6 decimals). Rounding every call to cents hid
    #     them all (0.000123 -> 0.00), so they are summed exactly per day and provider first, then rounded UP to a cent:
    #     nothing paid disappears. UA: платні виклики коштують частки цента; округлення кожного до центів ховало їх
    #     усі, тож спершу точна сума за день і постачальника, потім округлення ВГОРУ до цента: нічого не зникає.
    spent: dict = {}
    for p in (Path(root) / "wallet.jsonl", Path(root) / "master" / "wallet.jsonl"):
        try:
            for line in p.read_text(encoding="utf-8").splitlines():
                try:
                    r = json.loads(line)
                    usd = Decimal(str(r["usd"]))
                    day = date.fromisoformat(str(r["ts"])[:10]).isoformat()
                    if usd.is_finite() and usd > 0:
                        k = (day, str(r.get("provider", "?")), p.name)
                        spent[k] = spent.get(k, Decimal("0")) + usd
                except Exception:
                    continue
        except Exception:
            pass
    for (day, provider, fname), usd in sorted(spent.items()):
        amount = usd.quantize(CENT, rounding=ROUND_UP)
        note = "" if amount == usd else f"точно {usd.normalize()} USD, округлено вгору до цента"
        out.append({"id": "wallet", "kind": "expense", "amount": str(amount), "currency": "USD", "day": day,
                    "source": f"платні моделі ({provider})", "project": "", "note": note, "doc": fname})
    return out


# ---------------------------------------------------------------- rates / курс

def _nbu_fetch(url: str):
    import urllib.request
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "DANTE"}), timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def nbu_rate(currency: str, day: str, fetch=_nbu_fetch, root: Path = D) -> Decimal | None:
    """EN: the official NBU rate of `currency` on `day` (UAH per unit), cached in money\\rates.json; None if unknown.
       UA: офіційний курс НБУ на день (гривень за одиницю), кеш у money\\rates.json; None, якщо невідомо."""
    cur = currency.upper()
    if cur == "UAH":
        return Decimal("1")
    key = f"{cur}:{day}"
    cache_p = _money_dir(root) / "rates.json"
    try:
        cache = json.loads(cache_p.read_text(encoding="utf-8"))
    except Exception:
        cache = {}
    if key in cache:
        return Decimal(cache[key])
    url = ("https://bank.gov.ua/NBUStatService/v1/statdirectory/exchange?valcode="
           f"{cur}&date={day.replace('-', '')}&json")
    try:
        rows = fetch(url)
        rate = next(Decimal(str(r["rate"])) for r in rows if str(r.get("cc", "")).upper() == cur)
    except Exception:
        return None
    if rate <= 0:
        return None
    cache[key] = str(rate)
    try:
        cache_p.parent.mkdir(parents=True, exist_ok=True)
        cache_p.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")
    except Exception:
        pass
    return rate


def default_rate(root: Path = D):
    return lambda c, d: nbu_rate(c, d, root=root)


def _quarter(day: str) -> tuple[int, int]:
    d = date.fromisoformat(day)
    return d.year, (d.month - 1) // 3 + 1


def quarter_summary(rows: list[dict], year: int, quarter: int, rate, upto: bool = False) -> dict:
    """EN: income and expenses in UAH for one quarter (or the year up to that quarter with upto=True), by project.
           Entries without a rate go to `missing_rate` and are NOT counted.
       UA: доходи й витрати в гривнях за квартал (або з початку року до кварталу, upto=True), по проєктах.
           Записи без курсу — у `missing_rate` і НЕ рахуються."""
    inc, exp, by, missing = Decimal("0"), Decimal("0"), {}, []
    for r in rows:
        try:
            y, q = _quarter(r["day"])
        except Exception:
            continue
        if y != year or (q > quarter if upto else q != quarter):
            continue
        rt = Decimal("1") if r["currency"] == "UAH" else rate(r["currency"], r["day"])
        if rt is None:
            missing.append(r)
            continue
        uah = _q(Decimal(r["amount"]) * Decimal(rt))
        p = by.setdefault(r.get("project") or "без проєкту", {"income_uah": Decimal("0"), "expense_uah": Decimal("0")})
        if r["kind"] == "income":
            inc += uah
            p["income_uah"] += uah
        else:
            exp += uah
            p["expense_uah"] += uah
    return {"income_uah": _q(inc), "expense_uah": _q(exp), "by_project": by, "missing_rate": missing}


# ---------------------------------------------------------------- tax table / таблиця ставок

def _to_dec(v):
    if isinstance(v, dict):
        return {k: _to_dec(x) for k, x in v.items()}
    if isinstance(v, str) and re.fullmatch(r"-?\d+(\.\d+)?", v):
        return Decimal(v)
    return v


def load_tax(root: Path | None = None, year: int | None = None) -> dict:
    """EN: TAX_2026, or for `year` the table Mykola confirmed (money\\tax-rates-<year>.json, written by
           `kharakternyk.bat ставки <рік>`), with money\\tax-rates.json on top (same keys) when it exists. That old
           file is applied to the table of its own "year" (no "year" = the built-in 2026), so a 2027 table does not
           break the 2026 declaration and the other way round.
       UA: TAX_2026, або для `year` таблиця, яку підтвердив Микола (money\\tax-rates-<рік>.json), а поверх —
           money\\tax-rates.json (ті самі ключі), якщо він є; той файл діє на таблицю свого «year» (без «year» —
           на вбудовану 2026), тож таблиця 2027 не ламає декларацію за 2026 і навпаки."""
    tax = copy.deepcopy(TAX_2026)
    if root is None:
        return tax
    if year is not None:
        try:
            yf = json.loads((_money_dir(root) / f"tax-rates-{int(year)}.json").read_text(encoding="utf-8"))
            if isinstance(yf, dict) and int(yf.get("year", 0)) == int(year):
                tax = _to_dec(yf)
        except Exception:
            pass
    try:
        over = json.loads((_money_dir(root) / "tax-rates.json").read_text(encoding="utf-8"))
    except Exception:
        return tax
    if not isinstance(over, dict):
        return tax
    oy = over.get("year")
    try:
        oy = int(oy) if oy is not None else None
    except (TypeError, ValueError):
        return tax
    if oy is not None and oy != int(tax["year"]):
        if year is not None and int(year) != oy:
            return tax
        tax = copy.deepcopy(TAX_2026)        # EN/UA: as before: the file for its year on top of the defaults
    elif oy is None and int(tax["year"]) != int(TAX_2026["year"]):
        return tax
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(tax.get(k), dict):
            tax[k].update(_to_dec(v))
        else:
            tax[k] = _to_dec(v)
    return tax


def table_problems(tax: dict) -> list[str]:
    """EN: cross-check of the table by its own formulas. [] = consistent.
       UA: перехресна перевірка таблиці за її ж формулами. [] = сходиться."""
    out = []
    try:
        mw, sub = Decimal(tax["min_wage"]), Decimal(tax["subsistence"])
        if _q(mw * Decimal(tax["esv_rate"])) != _q(tax["esv_min_month"]):
            out.append(f"мінімальний ЄСВ {tax['esv_min_month']} ≠ {tax['esv_rate']} × {mw}")
        for g, n in LIMIT_WAGES.items():
            if Decimal(tax[g]["limit"]) != mw * n:
                out.append(f"ліміт {g[-1]} групи {tax[g]['limit']} ≠ {n} мінімальних зарплат")
        if _q(sub * Decimal("0.10")) != _q(tax["group1"]["single_tax_max_month"]):
            out.append("єдиний податок 1 групи ≠ 10% прожиткового мінімуму")
        if _q(mw * Decimal("0.20")) != _q(tax["group2"]["single_tax_max_month"]):
            out.append("єдиний податок 2 групи ≠ 20% мінімальної зарплати")
        for g in ("group1", "group2"):
            if _q(mw * Decimal("0.10")) != _q(tax[g]["military_month"]):
                out.append(f"військовий збір {g[-1]} групи ≠ 10% мінімальної зарплати")
    except Exception as e:
        out.append(f"таблиця неповна: {type(e).__name__}")
    return out


def tax_stop(tax: dict, year: int, root: Path | None = None, today: date | None = None) -> tuple[str, list[str]]:
    """EN: (stop reason or "", warnings). Stops: another year, a table that does not add up, an official source that
           changed after the check. Warning: the check is older than STALE_DAYS.
       UA: (причина зупинки або "", попередження). Зупинка: інший рік, таблиця не сходиться, офіційне джерело змінилось
           після звірки. Попередження: звірка давніша за STALE_DAYS."""
    warn = []
    if int(tax.get("year", 0)) != int(year):
        if int(year) in PROPOSED:
            return (f"ставок на {year} рік ти ще не підтвердив (таблиця на {tax.get('year')}). Я підготував їх і звірив "
                    f"за двома джерелами: переглянь і підтверди командою kharakternyk.bat ставки {year} — до того не "
                    "рахую."), warn
        return (f"ставок на {year} рік не внесено (таблиця на {tax.get('year')}). Звір чинні ставки й поклади їх у "
                f"money\\tax-rates.json — до того не рахую."), warn
    probs = table_problems(tax)
    if probs:
        return "таблиця ставок не сходиться: " + "; ".join(probs) + ". Звір і виправ money\\tax-rates.json.", warn
    today = today or date.today()
    try:
        checked = date.fromisoformat(str(tax.get("checked")))
        if (today - checked).days > STALE_DAYS:
            warn.append(f"ставки звірені {checked.isoformat()}, понад {STALE_DAYS} днів тому — звір їх")
    except ValueError:
        warn.append("дата звірки ставок невідома — звір їх")
        checked = None
    if root is not None and checked:
        try:
            w = json.loads((_money_dir(root) / "tax-watch.json").read_text(encoding="utf-8"))
            ch = str(w.get("last_change", ""))[:10]
            if ch and date.fromisoformat(ch) > checked:
                return (f"офіційне джерело змінилось {ch}, уже після звірки ставок ({checked.isoformat()}). "
                        "Звір ставки й строки, онови money\\tax-rates.json (поле checked) — до того не рахую."), warn
        except Exception:
            pass
    return "", warn


# ---------------------------------------------------------------- confirming a year's rates / підтвердження ставок

def rates_text(tax: dict) -> str:
    """EN: the table in plain words, with sources, for Mykola to check. / UA: таблиця простими словами з джерелами."""
    g1, g2, g3 = tax["group1"], tax["group2"], tax["group3"]
    pct = lambda d: f"{(Decimal(d) * 100).normalize():f}%"
    lines = [f"Ставки ФОП на {tax['year']} рік (звірено {tax.get('checked')}):",
             f"- мінімальна зарплата з 1 січня: {tax['min_wage']} грн; прожитковий мінімум працездатних: "
             f"{tax['subsistence']} грн",
             f"- мінімальний ЄСВ: {_fmt(tax['esv_min_month'])} грн на місяць ({pct(tax['esv_rate'])} мінімальної зарплати)",
             f"- 1 група: єдиний податок до {_fmt(g1['single_tax_max_month'])} грн на місяць, військовий збір "
             f"{_fmt(g1['military_month'])} грн на місяць, ліміт доходу {g1['limit']} грн на рік",
             f"- 2 група: єдиний податок до {_fmt(g2['single_tax_max_month'])} грн на місяць, військовий збір "
             f"{_fmt(g2['military_month'])} грн на місяць, ліміт доходу {g2['limit']} грн на рік",
             f"- 3 група: єдиний податок {pct(g3['single_tax'])} доходу ({pct(g3['single_tax_vat'])} із ПДВ), "
             f"військовий збір {pct(g3['military'])} доходу, ліміт доходу {g3['limit']} грн на рік",
             "Джерела: " + "; ".join(str(v) for v in tax.get("sources", {}).values())]
    return "\n".join(lines)


def _plain(v):
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    return f"{v}" if isinstance(v, Decimal) else v


def confirm_rates(root: Path, year: int, confirm=None, today: date | None = None) -> dict:
    """EN: show the prepared table for `year` and, only after Mykola's "yes" in the console, write
           money\\tax-rates-<year>.json with today's date as the check date. No one to ask -> nothing is written.
       UA: показати підготовлену таблицю на `year` і лише після «так» Миколи в консолі записати
           money\\tax-rates-<рік>.json з сьогоднішньою датою звірки. Нікому підтвердити — нічого не пишемо."""
    today = today or date.today()
    base = PROPOSED.get(int(year))
    if base is None:
        return {"written": False, "text": f"Ставок на {year} у мене немає. Звір їх у податковій і поклади в "
                                          f"money\\tax-rates-{year}.json (ті самі поля, що в таблиці 2026)."}
    probs = table_problems(base)
    if probs:
        return {"written": False, "text": "Підготовлена таблиця не сходиться: " + "; ".join(probs) + ". Не пишу."}
    text = rates_text(base)
    if confirm is None:
        return {"written": False, "text": text + "\n\nПідтвердити можеш лише ти, у консолі: kharakternyk.bat ставки "
                                                 f"{year}."}
    if not confirm(text + "\n\nТи звірив ці цифри з джерелами (або з бухгалтером) і вони правильні?"):
        return {"written": False, "text": text + "\n\nНе підтверджено — ставок не записав, оцінки на цей рік зупинені."}
    data = _plain(copy.deepcopy(base))
    data["checked"] = today.isoformat()
    data["proposed"] = f"Claude, {base.get('checked')}"
    data["confirmed_by"] = "Микола, kharakternyk.bat ставки"
    p = _money_dir(root) / f"tax-rates-{int(year)}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"written": True, "path": str(p),
            "text": f"Записав ставки на {year} у {p}; звірено {today.isoformat()}. Тепер оцінки на {year} рахуються."}


# ---------------------------------------------------------------- tax / податки

def _kop(x) -> int:
    """EN/UA: whole kopecks, rounded half up / цілі копійки з округленням."""
    return int(_q(Decimal(x)) * 100)


def _pct_kop(income_kop: int, rate: Decimal) -> int:
    """EN: percent of whole kopecks with integers only (second, independent way). / UA: відсоток лише цілими числами."""
    num, den = Decimal(rate).as_integer_ratio()
    v = income_kop * num
    q, r = divmod(v, den)
    return q + (1 if 2 * r >= den else 0)


def tax_estimate(income_uah: Decimal, months: int, group: int, vat: bool = False, year: int | None = None,
                 tax: dict | None = None, local_month: Decimal | None = None, root: Path | None = None,
                 today: date | None = None) -> dict:
    """EN: FOP tax ESTIMATE for a period of `months`. Groups 1, 2 (fixed per month, the local council sets the rate;
           without `local_month` the maximum is used and marked) and 3 (percent of income). ESV is the minimum.
           Computed twice (Decimal and whole kopecks); a mismatch, another year or a broken table -> `stop`, total None.
       UA: ОЦІНКА податків ФОП за `months` місяців. Групи 1, 2 (фіксовано на місяць, ставку встановлює місцева рада;
           без `local_month` береться максимум із позначкою) і 3 (відсоток доходу). ЄСВ — мінімальний. Рахується двічі;
           розбіжність, інший рік чи зламана таблиця -> `stop`, total None."""
    tax = tax or load_tax(root, year)
    year = year or int(tax["year"])
    income = _q(income_uah)
    res = {"group": group, "months": months, "income": income, "single_tax": None, "military": None, "esv": None,
           "total": None, "over_limit": False, "label": LABEL, "notes": [], "stop": ""}
    if group not in (1, 2, 3):
        res["label"] = f"для {group} групи ставок не внесено — розрахунок не роблю, звір із бухгалтером"
        res["stop"] = res["label"]
        return res
    stop, warn = tax_stop(tax, year, root, today)
    res["notes"] += warn
    if stop:
        res["stop"] = stop
        res["label"] = "РОЗРАХУНОК ЗУПИНЕНО: " + stop
        return res
    g = tax[f"group{group}"]
    esv = _q(Decimal(tax["esv_min_month"]) * months)
    if group == 3:
        rate = Decimal(g["single_tax_vat"] if vat else g["single_tax"])
        single, military = _q(income * rate), _q(income * Decimal(g["military"]))
        k_single, k_mil = _pct_kop(_kop(income), rate), _pct_kop(_kop(income), Decimal(g["military"]))
    else:
        month = Decimal(local_month) if local_month is not None else Decimal(g["single_tax_max_month"])
        if local_month is None:
            res["notes"].append("єдиний податок узято за максимумом: твою ставку встановлює місцева рада — звір")
        elif month > Decimal(g["single_tax_max_month"]):
            res["stop"] = f"ставка {month} грн більша за максимум {g['single_tax_max_month']} — перевір"
            res["label"] = "РОЗРАХУНОК ЗУПИНЕНО: " + res["stop"]
            return res
        single, military = _q(month * months), _q(Decimal(g["military_month"]) * months)
        k_single, k_mil = _kop(month) * months, _kop(g["military_month"]) * months
    total = _q(single + military + esv)
    k_total = k_single + k_mil + _kop(tax["esv_min_month"]) * months
    if (_kop(single), _kop(military), _kop(total)) != (k_single, k_mil, k_total):
        res["stop"] = "дві незалежні перевірки суми не збіглися — не рахую, звір вручну"
        res["label"] = "РОЗРАХУНОК ЗУПИНЕНО: " + res["stop"]
        return res
    res.update(single_tax=single, military=military, esv=esv, total=total, cross_checked=True)
    res["over_limit"] = income > Decimal(g["limit"])
    if res["over_limit"]:
        res["notes"].append(f"дохід більший за ліміт {group} групи ({g['limit']} грн) — потрібна інша група, звір")
    return res


# ---------------------------------------------------------------- unit economics / економіка продажу

def unit_economics(price: Decimal, commission_pct: Decimal = Decimal("0"), fixed_fee: Decimal = Decimal("0"),
                   processing_pct: Decimal = Decimal("0"), processing_fixed: Decimal = Decimal("0"),
                   tax_pct: Decimal = Decimal("0")) -> dict:
    """EN: what one sale leaves: price - platform share - fixed fee - card processing - tax (of the price).
       UA: що лишає один продаж: ціна - частка платформи - фіксована плата - оплата карткою - податок (від ціни)."""
    p = Decimal(price)
    fees = _q(p * Decimal(commission_pct) / 100) + _q(fixed_fee) + _q(p * Decimal(processing_pct) / 100) + \
        _q(processing_fixed)
    tax = _q(p * Decimal(tax_pct) / 100)
    return {"price": _q(p), "fees": _q(fees), "tax": tax, "net": _q(p - fees - tax)}


def breakeven(monthly_costs: Decimal, net_per_sale: Decimal) -> int | None:
    """EN: sales per month to cover the costs (rounded up); None when a sale leaves nothing.
       UA: скільки продажів на місяць покриють витрати (вгору); None, якщо продаж нічого не лишає."""
    c, n = Decimal(monthly_costs), Decimal(net_per_sale)
    if c <= 0:
        return 0
    if n <= 0:
        return None
    q, r = divmod(c, n)
    return int(q) + (1 if r else 0)


# ---------------------------------------------------------------- report / звіт

def settings(root: Path) -> dict:
    try:
        return json.loads((_money_dir(root) / "settings.json").read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def _fmt(d) -> str:
    return f"{Decimal(d):.2f}"


def money_report(root: Path = D, year: int | None = None, quarter: int | None = None, rate=None,
                 today: date | None = None) -> str:
    """EN: outbox\\kharakternyk-money.md: summary first, by project, tax estimate, declaration hint, Mykola's steps.
       UA: звіт про гроші: підсумок першим, по проєктах, оцінка податків, підказка щодо декларації, кроки Миколи."""
    today = today or date.today()
    if year is None or quarter is None:
        year, quarter = today.year, (today.month - 1) // 3 + 1
    rate = rate or default_rate(root)
    rows = entries(root)
    s = quarter_summary(rows, year, quarter, rate)
    st = settings(root)
    group = st.get("fop_group")
    lines = [f"# Характерник — гроші — {quarter} квартал {year}", ""]
    if not rows:
        lines += ["Записів немає: облік порожній. Додай дохід чи витрату: kharakternyk.bat дохід 100 UAH "
                  "замовник --project назва.", ""]
    profit = s["income_uah"] - s["expense_uah"]
    head = (f"За {quarter} квартал {year} дохід {_fmt(s['income_uah'])} грн, витрати {_fmt(s['expense_uah'])} грн, "
            f"різниця {_fmt(profit)} грн.")
    if s["missing_rate"]:
        head += f" Ще {len(s['missing_rate'])} записів не пораховано: курс не знайдено."
    est = tax_estimate(s["income_uah"], 3, int(group or 3), vat=bool(st.get("vat")), year=year,
                       local_month=Decimal(str(st["single_tax_month"])) if st.get("single_tax_month") else None,
                       root=root, today=today)
    if est["total"] is not None:
        head += (f" Податки за квартал, оцінка: {_fmt(est['total'])} грн." if group else
                 f" Якщо ти ФОП 3 групи, податки за квартал, оцінка: {_fmt(est['total'])} грн.")
    else:
        head += " Податки не рахував: " + est["stop"].split(".")[0] + "."
    lines += [head, "", "## По проєктах"]
    if s["by_project"]:
        lines += ["| проєкт | дохід, грн | витрати, грн |", "|---|---|---|"]
        lines += [f"| {p} | {_fmt(v['income_uah'])} | {_fmt(v['expense_uah'])} |" for p, v in sorted(s["by_project"].items())]
    else:
        lines.append("За цей квартал записів немає.")
    if s["missing_rate"]:
        lines += ["", "### Курс не знайдено (не пораховано)"]
        lines += [f"- {r['day']} {r['amount']} {r['currency']} — {r['source']}" for r in s["missing_rate"]]
    lines += ["", "## Податки ФОП", f"**{est['label']}**"]
    if not group:
        lines.append("Групу ФОП не вказано (money\\settings.json, поле fop_group), тож рахую для 3 групи як приклад.")
    if est["total"] is not None:
        lines += [f"- Єдиний податок: {_fmt(est['single_tax'])} грн", f"- Військовий збір: {_fmt(est['military'])} грн",
                  f"- ЄСВ (мінімальний, 3 місяці): {_fmt(est['esv'])} грн", f"- Разом: {_fmt(est['total'])} грн",
                  "- Сума перевірена двома незалежними способами (Decimal і цілі копійки)."]
    lines += [f"- {n}" for n in est["notes"]]
    lines += ["", "## Декларація і строки",
              "Для 3 групи декларація квартальна: подати протягом 40 днів після кінця кварталу, сплатити протягом "
              "10 днів після цього (пам'ятка ДПС; звірити). Для 1 і 2 груп — річна. Чернетка: kharakternyk.bat "
              "декларація; строки: kharakternyk.bat календар.",
              "Підписуєш і подаєш ти сам в Електронному кабінеті платника (Дія.Підпис або КЕП): це вимога закону, я "
              "лише готую цифри. Подаєш сам — і сплачуєш сам."]
    tax = load_tax(root, year)
    lines += ["", f"Ставки на {tax.get('year')}. Джерела: " + "; ".join(f"{v}" for v in tax.get("sources", {}).values()),
              f"Звірено: {tax.get('checked')}. Курс — офіційний НБУ на день надходження."]
    text = "\n".join(lines) + "\n"
    out = Path(root) / "outbox"
    out.mkdir(parents=True, exist_ok=True)
    (out / "kharakternyk-money.md").write_text(text, encoding="utf-8")
    return text
