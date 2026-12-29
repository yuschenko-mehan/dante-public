"""
kharakternyk_cabinet.py — Kharakternyk files the FOP single tax declaration: builds it from the ledger in the form's
                          rows, files it through a transport, reads the receipt and reconciles it with the books.
kharakternyk_cabinet.py — Характерник подає декларацію платника єдиного податку ФОП: складає її з обліку в рядках
                          форми, подає через транспорт, читає квитанцію і звіряє з обліком.

EN: Today the only transport that works is the local SIMULATOR (kharakternyk_cabinet_sim.CabinetSimulator). The path to
    real filing is only designed: RealCabinetTransport marks the place where the real transport (an F0103309 file signed
    with Mykola's qualified e-signature and sent to cabinet.tax.gov.ua) would be plugged in later. It is NOT
    implemented, and even when it is, file() never sends anything real by itself: with a real transport it only prepares
    the declaration and stops with "sign and submit it yourself" — signing (KEP / Diia.Pidpys) and submitting are always
    Mykola's. Mykola, 2026-12-29: high control, "because it is money and he will see my cards". So: every filing (even
    to the simulator) needs his explicit yes; no card numbers, CVV or passwords are kept (redact masks cards to the last
    4 digits); there is no way here to move money or write to a bank; every step goes to the journal.
UA: Сьогодні працює лише локальний СИМУЛЯТОР. Шлях до справжнього подання лише спроєктовано: RealCabinetTransport
    позначає місце, куди пізніше підключиться справжній транспорт (файл F0103309 з КЕП Миколи, надісланий до
    cabinet.tax.gov.ua). Його НЕ реалізовано, і навіть коли буде, file() сам нічого справжнього не надсилає: зі справжнім
    транспортом він лише готує декларацію і зупиняється з «підпиши й подай сам» — підпис (КЕП / Дія.Підпис) і подання
    завжди за Миколою. Микола 29.12.2026: контроль високий, «бо то кошти, і він бачитиме мої карти». Тому: кожне подання
    (навіть у симулятор) — лише з його явного «так»; номерів карток, CVV і паролів не зберігаємо (redact маскує картку до
    4 останніх цифр); способу рухати гроші чи писати в банк тут немає; кожен крок іде в журнал.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from dante import kharakternyk_cabinet_sim as S
from dante import kharakternyk_money as M

from dante.paths import ROOT  # EN: portable root (C:\\DANTE by default) / UA: корінь не прив'язаний до диска C
D = ROOT


# ---------------------------------------------------------------- transports / транспорти

class RealFilingNotAllowed(RuntimeError):
    """EN/UA: real filing is Mykola's own step / справжнє подання — крок самого Миколи."""


class RealCabinetTransport:
    """EN: DESIGN ONLY. The place for the real Electronic Cabinet later: build the F0103309 file from the declaration
           dict, Mykola signs it with his KEP himself, then it is sent and the receipts are read back into the same dict
           shape the simulator returns ({"status", "reg_no", "receipt1", "receipt2", "rows", ...}). Nothing of that is
           implemented; submit() always refuses.
       UA: ЛИШЕ ПРОЄКТ. Місце для справжнього кабінету пізніше: файл F0103309 з декларації, Микола сам підписує його
           своїм КЕП, потім надсилання і квитанції в тому ж вигляді, що й у симулятора. Нічого з цього не реалізовано;
           submit() завжди відмовляє."""

    is_real = True
    name = "Електронний кабінет платника (cabinet.tax.gov.ua) — не підключено"

    def submit(self, decl: dict, today: date | None = None) -> dict:
        raise RealFilingNotAllowed("Справжнє подання не реалізовано й не автоматизується: декларацію підписуєш своїм "
                                   "КЕП або Дія.Підписом і подаєш у кабінеті ти сам.")


def simulator(root: Path = D) -> S.CabinetSimulator:
    return S.CabinetSimulator(root)


# ---------------------------------------------------------------- build / скласти

def _prev_period_rows(root: Path, transport, year: int, quarter: int, rate) -> tuple[dict, str]:
    """EN: rows 12 and 23 of the previous period: from the registered declaration if there is one, else from the books.
       UA: рядки 12 і 23 попереднього періоду: із зареєстрованої декларації, а якщо її немає — з обліку."""
    if quarter == 1:
        return {"12": 0, "23": 0, "08": 0}, ""
    if transport is not None and hasattr(transport, "accepted"):
        prev = transport.accepted(year, quarter - 1)
        if prev:
            r = prev.get("rows") or {}
            return ({x: S.kop(r.get(x, "0")) for x in ("12", "23", "08")},
                    f"рядки 13 і 24 — з декларації за {S.PERIODS[quarter - 1]} ({prev.get('reg_no')})")
    d, probs = build_declaration(root, year, quarter - 1, rate=rate, transport=None)
    if probs or d is None:
        raise ValueError("попередній період не складається: " + "; ".join(probs))
    r = d["rows"]
    return ({x: S.kop(r[x]) for x in ("12", "23", "08")},
            f"декларації за {S.PERIODS[quarter - 1]} у журналі немає, рядки 13 і 24 взяв з обліку — звір")


def build_declaration(root: Path = D, year: int | None = None, quarter: int | None = None, rate=None,
                      kind: str = "звітна", transport=None, today: date | None = None) -> tuple[dict | None, list[str]]:
    """EN: (declaration dict in the form's rows, stop reasons). Any stop reason -> nothing is filed.
       UA: (декларація в рядках форми, причини зупинки). Є причина — нічого не подаємо."""
    today = today or date.today()
    if year is None or quarter is None:
        prev = today.replace(day=1) - timedelta(days=1)
        year, quarter = prev.year, (prev.month - 1) // 3 + 1
    rate = rate or M.default_rate(root)
    st = M.settings(root)
    group = int(st.get("fop_group") or 3)
    if group != 3:
        return None, [f"група {group}: подавати в симулятор поки вмію лише декларацію 3 групи"]
    rows = M.entries(root)
    cum = M.quarter_summary(rows, year, quarter, rate, upto=True)
    stops = []
    if cum["missing_rate"]:
        stops.append(f"{len(cum['missing_rate'])} записів без курсу НБУ — дохід неповний, не подаю")
    tax = M.load_tax(root, year)
    stop, warn = M.tax_stop(tax, year, root, today)
    if stop:
        stops.append(stop)
    if stops:
        return None, stops
    vat = bool(st.get("vat"))
    income = S.kop(str(M._q(cum["income_uah"])))
    limit = S.kop(str(tax["group3"]["limit"]))
    base, over = min(income, limit), max(0, income - limit)
    r = {x: 0 for x in S.ROWS_G3}
    r["05" if vat else "06"] = base
    r["07"] = over
    r["08"] = r["05"] + r["06"] + r["07"]
    r["09"] = S.pct_kop(r["07"], 15, 100)
    r["10"] = S.pct_kop(r["05"], 3, 100)
    r["11"] = S.pct_kop(r["06"], 5, 100)
    r["12"] = r["09"] + r["10"] + r["11"]
    try:
        prev, how = _prev_period_rows(root, transport, year, quarter, rate)
    except ValueError as e:
        return None, [str(e)]
    r["13"], r["24"] = prev["12"], prev["23"]
    r["14.1"] = r["12"] - r["13"]
    r["14"] = r["14.1"]
    r["23"] = S.pct_kop(r["05"] + r["06"] + r["07"], 1, 100)
    r["25"] = r["23"] - r["24"]
    # EN: second, independent way: Kharakternyk's own estimate of the cumulative tax must give the same row 12 and 23.
    # UA: другий незалежний спосіб: власна оцінка Характерника за наростаючим підсумком має дати ті самі рядки 12 і 23.
    if not over:
        est = M.tax_estimate(cum["income_uah"], 3, 3, vat=vat, year=year, root=root, today=today)
        if est["total"] is None:
            return None, [est["stop"] or est["label"]]
        if (M._kop(est["single_tax"]), M._kop(est["military"])) != (r["12"], r["23"]):
            return None, ["дві незалежні перевірки податку не збіглися — не подаю, звір вручну"]
    annex, notes = None, list(warn)
    if how:
        notes.append(how)
    if quarter == 4 and not st.get("esv_exempt"):
        mw = S.kop(str(tax["min_wage"]))
        num, den = Decimal(str(tax["esv_rate"])).as_integer_ratio()
        first = 1
        if st.get("fop_registered"):
            try:
                reg = date.fromisoformat(str(st["fop_registered"]))
                first = reg.month if reg.year == year else (13 if reg.year > year else 1)
            except ValueError:
                notes.append("дата реєстрації ФОП у settings.json хибна — рахую ЄСВ за весь рік, звір")
        months = [{"month": m, "base": S.uah(mw), "rate": f"{tax['esv_rate']}", "sum": S.uah(S.pct_kop(mw, num, den))}
                  for m in range(first, 13)]
        total = sum(S.kop(m["sum"]) for m in months)
        annex = {"category": "6", "months": months, "total": S.uah(total)}
        r["21"] = total
        notes.append("додаток 1: ЄСВ за мінімальною базою (мінімальна зарплата) за кожен місяць діяльності — звір, "
                     "якщо платив більше або діяв не весь рік")
    decl = {"simulator": True, "form": S.FORM, "form_name": S.FORM_NAME, "form_source": S.FORM_SOURCE,
            "type": kind, "year": year, "period": quarter, "period_name": S.PERIODS[quarter], "group": 3,
            "vat": vat, "esv_exempt": bool(st.get("esv_exempt")),
            "header": {"name": None, "rnokpp": None, "tax_office": None,
                       "note": "у справжньому кабінеті з КЕП і реєстрації; Характерник не зберігає"},
            "rows": {x: S.uah(v) for x, v in r.items()}, "annex1": annex, "notes": notes,
            "income_period_uah": M._fmt(M.quarter_summary(rows, year, quarter, rate)["income_uah"])}
    return decl, []


# ---------------------------------------------------------------- file / подати

def _report(root: Path, year: int, quarter: int, text: str) -> Path:
    from dante.kharakternyk import redact
    p = Path(root) / "outbox" / "kharakternyk" / "fop" / f"simulator-{year}-Q{quarter}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(redact(text), encoding="utf-8")
    return p


def reconcile(decl: dict, result: dict, fresh: dict | None) -> list[str]:
    """EN: what the receipt registered vs what was sent vs what the books say now. [] = all agree.
       UA: що зареєстровано за квитанцією, що надіслано і що каже облік зараз. [] = усе сходиться."""
    out = []
    got = result.get("rows") or {}
    for x in S.ROWS_G3:
        if S.kop(got.get(x, "0")) != S.kop(decl["rows"].get(x, "0")):
            out.append(f"рядок {x}: надіслано {decl['rows'].get(x)}, у квитанції {got.get(x)}")
    if fresh is None:
        out.append("облік зараз не складається в декларацію — звірити не вдалося")
    else:
        for x in ("08", "12", "14", "23", "25", "21"):
            if fresh["rows"].get(x) != decl["rows"].get(x):
                out.append(f"рядок {x}: подано {decl['rows'].get(x)}, а облік зараз дає {fresh['rows'].get(x)}")
    return out


def file(root: Path = D, year: int | None = None, quarter: int | None = None, confirm=None, transport=None,
         kind: str = "звітна", rate=None, today: date | None = None) -> dict:
    """EN: build -> Mykola's yes -> submit -> read receipt No 2 -> reconcile with the books -> report and journal.
           status: filed (registered), rejected (not accepted, reasons inside), stopped (nothing sent), mykola (a real
           transport: prepared only, signing and submitting are his).
       UA: скласти -> «так» Миколи -> подати -> прочитати квитанцію №2 -> звірити з обліком -> звіт і журнал."""
    from dante import kharakternyk as K
    today = today or date.today()
    transport = transport if transport is not None else simulator(root)
    rate = rate or M.default_rate(root)
    decl, stops = build_declaration(root, year, quarter, rate=rate, kind=kind, transport=transport, today=today)
    if decl is None:
        text = S.BANNER + "\n\nНе подав: " + "; ".join(stops) + "."
        K._journal(root, {"cabinet": "stopped", "simulator": not transport.is_real, "why": stops})
        return {"status": "stopped", "text": text, "declaration": None}
    year, quarter = decl["year"], decl["period"]
    what = (f"декларацію 3 групи за {S.PERIODS[quarter]} {year} ({kind}): дохід наростаючим {decl['rows']['08']} грн, "
            f"єдиний податок до сплати {decl['rows']['14']} грн, військовий збір {decl['rows']['25']} грн")
    if transport.is_real:
        text = (f"Підготував {what}. Підписати своїм КЕП або Дія.Підписом і подати в Електронному кабінеті маєш ти "
                "сам — справжнє подання я не роблю.")
        K._wait(root, text)
        K._journal(root, {"cabinet": "mykola", "simulator": False, "year": year, "period": quarter})
        return {"status": "mykola", "text": text, "declaration": decl}
    if confirm is None:
        text = (S.BANNER + f"\n\nЧекає твого так: подати в СИМУЛЯТОР {what}. Дозволити можеш лише ти, у консолі: "
                f"kharakternyk.bat симулятор подати {year} {quarter}.")
        K._wait(root, f"подати в симулятор {what}")
        K._journal(root, {"cabinet": "stopped", "simulator": True, "why": "немає кому підтвердити"})
        return {"status": "stopped", "text": text, "declaration": decl}
    if not confirm(f"{S.SIMULATOR}: подати {what}? Це навчальне подання, до податкової нічого не піде."):
        K._journal(root, {"cabinet": "stopped", "simulator": True, "why": "Микола не дозволив"})
        return {"status": "stopped", "text": S.BANNER + "\n\nТи не дозволив — у симулятор нічого не подано.",
                "declaration": decl}
    result = transport.submit(decl, today)
    fresh, _ = build_declaration(root, year, quarter, rate=rate, kind=kind,
                                 transport=None, today=today)
    if fresh is not None and quarter > 1:
        # EN/UA: compare with the books on the same footing: rows 13/24 as sent / ті самі рядки 13 і 24, що й надіслано
        for x in ("13", "24"):
            fresh["rows"][x] = decl["rows"][x]
        fresh["rows"]["14.1"] = fresh["rows"]["14"] = S.uah(S.kop(fresh["rows"]["12"]) - S.kop(decl["rows"]["13"]))
        fresh["rows"]["25"] = S.uah(S.kop(fresh["rows"]["23"]) - S.kop(decl["rows"]["24"]))
    diffs = reconcile(decl, result, fresh) if result["status"] == "accepted" else []
    ok = result["status"] == "accepted"
    head = (f"У симуляторі ЗАРЕЄСТРОВАНО {result['reg_no']}: {what}." if ok else
            f"Симулятор НЕ ПРИЙНЯВ декларацію ({result['reg_no']}): {len(result['errors'])} помилок, див. нижче.")
    if ok:
        head += (" Квитанція збігається з обліком." if not diffs else
                 f" Але квитанція й облік розходяться в {len(diffs)} місцях — звір.")
    lines = [f"# {S.SIMULATOR}: декларація ФОП 3 групи — {S.PERIODS[quarter]} {year}", "", S.BANNER, "", head, ""]
    if diffs:
        lines += ["## Розбіжності з обліком"] + [f"- {d}" for d in diffs] + [""]
    if result["errors"]:
        lines += ["## Чому не прийнято"] + [f"- {e}" for e in result["errors"]] + [""]
    if result["warnings"] or decl["notes"]:
        lines += ["## Зауваження"] + [f"- {w}" for w in result["warnings"] + decl["notes"]] + [""]
    lines += ["## Рядки декларації (як подано)", "| рядок | сума, грн |", "|---|---|"]
    lines += [f"| {x} | {decl['rows'][x]} |" for x in S.ROWS_G3]
    lines += ["", f"Форма: {S.FORM_NAME} ({S.FORM}); {S.FORM_SOURCE}.",
              f"Дохід лише за {quarter} квартал {year}: {decl['income_period_uah']} грн.",
              "", "## Квитанція №2", "```", result["receipt2"], "```", "",
              "Справжню декларацію підписуєш своїм КЕП або Дія.Підписом і подаєш в Електронному кабінеті ти сам; "
              "сплачуєш теж ти сам. Я лише рахую, тренуюсь у симуляторі й нагадую."]
    text = "\n".join(lines) + "\n"
    path = _report(root, year, quarter, text)
    K._journal(root, {"cabinet": result["status"], "simulator": True, "reg_no": result["reg_no"], "year": year,
                      "period": quarter, "diffs": len(diffs), "errors": len(result["errors"])})
    return {"status": "filed" if ok else "rejected", "text": text, "declaration": decl, "result": result,
            "diffs": diffs, "report": str(path)}
