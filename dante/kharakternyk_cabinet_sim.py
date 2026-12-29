"""
kharakternyk_cabinet_sim.py — a LOCAL SIMULATOR of the taxpayer's Electronic Cabinet (cabinet.tax.gov.ua) for the FOP
                              single tax declaration. Nothing here goes to the tax service: no network, no signature.
kharakternyk_cabinet_sim.py — ЛОКАЛЬНИЙ СИМУЛЯТОР Електронного кабінету платника для декларації платника єдиного
                              податку ФОП. Нічого звідси не йде до податкової: без мережі, без підпису.

EN: Mykola, 2026-12-29: "let him file in the simulator already, and when he is ideal he will file with the tax service
    and keep the books". So Kharakternyk practises here: the simulator takes a declaration, checks it the way the
    cabinet would (required fields, arithmetic, the group limit, the deadline, the running total of group 3, a repeated
    filing), answers with receipt No 1 (delivered) and receipt No 2 (registered / not accepted, with reasons) and keeps
    a journal of everything filed. Arithmetic is done here independently of kharakternyk_money: whole kopecks, integers
    only, so a mistake in Kharakternyk's own sums is caught. Every receipt and journal line says SIMULATOR.
UA: Микола 29.12.2026: «Хай подає в симуляторі уже, а як буде ідеальним то подаватиме в податковій і робитеме облік».
    Тож Характерник тренується тут: симулятор приймає декларацію, перевіряє її так, як перевіряв би кабінет (обов'язкові
    поля, арифметика, ліміт групи, строк, наростаючий підсумок 3 групи, повторне подання), відповідає квитанцією №1
    (доставлено) і квитанцією №2 (зареєстровано / не прийнято з причинами) і веде журнал поданого. Арифметика тут своя,
    незалежна від kharakternyk_money: цілі копійки, лише цілі числа, тож помилку в сумах Характерника буде спіймано.
    Кожна квитанція й рядок журналу кажуть СИМУЛЯТОР.

Form / Форма (звірено Claude 29.12.2026):
    «Податкова декларація платника єдиного податку — фізичної особи — підприємця», затверджена наказом Мінфіну
    від 19.06.2015 № 578 у редакції наказу від 31.01.2025 № 57; електронний код форми F0103309.
    Джерела: бланк на tax.gov.ua (tax.gov.ua/data/normativ/000/005/79404/, «Податкова декларація платника єдиного податку
    фізичної особи підприємця»); інструкція заповнення для 3 групи news.dtkt.ua/accounting/reposts/107107 (20.01.2026).
    Рядки 3 групи: 05 (дохід за 3%), 06 (за 5%), 07 (за 15%), 08 = 05+06+07, 09 = 07×15%, 10 = 05×3%, 11 = 06×5%,
    12 = 09+10+11, 13 = рядок 12 попередньої декларації того ж року, 14.1 = 12−13, 14 = 14.1 (+14.2, лише з додатком 2),
    21 = «Усього» графи 4 розділу 9 додатка 1 (ЄСВ, лише з річною), 23 = (05+06+07)×1%, 24 = рядок 23 попередньої
    декларації того ж року, 25 = 23−24. Звітні періоди 3 групи: I квартал, півріччя, три квартали, рік (наростаючим
    підсумком). Це НЕ XML-схема F0103309: симулятор відтворює рядки й перевірки бланка, а не формат файлу кабінету.

What the simulator does NOT do yet (honestly) / Чого симулятор поки НЕ вміє (чесно):
    groups 1 and 2, the amending declaration (sections VI and VIII), annex 2, holidays in deadlines.
    1 і 2 групи, уточнюючу декларацію (розділи VI і VIII), додаток 2, свята в строках.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from dante import kharakternyk_fop as F
from dante import kharakternyk_money as M

SIMULATOR = "СИМУЛЯТОР"
BANNER = ("СИМУЛЯТОР Електронного кабінету — це НЕ податкова. Нічого не подано до ДПС, нічого не підписано, "
          "нічого не сплачено.")
FORM = "F0103309"
FORM_NAME = "Податкова декларація платника єдиного податку — фізичної особи — підприємця"
FORM_SOURCE = ("наказ Мінфіну від 19.06.2015 № 578 у ред. наказу від 31.01.2025 № 57; бланк tax.gov.ua/data/normativ/"
               "000/005/79404/; інструкція для 3 групи news.dtkt.ua/accounting/reposts/107107 (звірено 29.12.2026)")
TYPES = ("звітна", "звітна нова", "уточнююча")
PERIODS = {1: "I квартал", 2: "півріччя", 3: "три квартали", 4: "рік"}
ROWS_G3 = ("05", "06", "07", "08", "09", "10", "11", "12", "13", "14.1", "14", "21", "23", "24", "25")
RNOKPP_W = (-1, 5, 7, 9, 4, 6, 10, 5, 7)


# ---------------------------------------------------------------- helpers / допоміжне

def kop(value) -> int:
    """EN: "123.45" -> 12345 kopecks; anything else -> ValueError. / UA: «123.45» -> 12345 копійок; інше — ValueError."""
    s = str(value if value is not None else "").strip().replace(",", ".")
    if not re.fullmatch(r"-?\d+(\.\d{1,2})?", s):
        raise ValueError(s)
    sign = -1 if s.startswith("-") else 1
    whole, _, frac = s.lstrip("-").partition(".")
    return sign * (int(whole) * 100 + int((frac + "00")[:2]))


def uah(k: int) -> str:
    """EN/UA: 12345 -> "123.45" """
    sign = "-" if k < 0 else ""
    k = abs(int(k))
    return f"{sign}{k // 100}.{k % 100:02d}"


def pct_kop(k: int, num: int, den: int) -> int:
    """EN: k × num/den rounded half up, integers only. / UA: k × num/den з округленням до копійки, лише цілі числа."""
    v, r = divmod(k * num, den)
    return v + (1 if 2 * r >= den else 0)


def rnokpp_ok(code: str) -> bool:
    """EN: 10 digits with the control digit of the State Register of individual taxpayers.
       UA: 10 цифр із контрольною цифрою Державного реєстру фізичних осіб — платників податків."""
    s = str(code or "")
    if not re.fullmatch(r"\d{10}", s):
        return False
    total = sum(int(d) * w for d, w in zip(s[:9], RNOKPP_W))
    return (total % 11) % 10 == int(s[9])


def mask_id(code) -> str:
    """EN/UA: keep only the last 4 digits of an ID / лишити лише 4 останні цифри."""
    s = str(code or "")
    return ("*" * max(0, len(s) - 4) + s[-4:]) if s else ""


def period_end(year: int, period: int) -> date:
    return F._q_end(year, period)


def deadline(year: int, period: int) -> date:
    """EN: group 3: 40 days after the period, moved off weekends (same as the tax calendar).
       UA: 3 група: 40 днів після періоду, з вихідних переноситься (як у податковому календарі)."""
    return F._workday(F._plus(period_end(year, period), 40))


# ---------------------------------------------------------------- the simulator / симулятор

class CabinetSimulator:
    """EN: the simulated cabinet: journal in money\\cabinet-sim\\journal.jsonl, receipts next to it.
       UA: симульований кабінет: журнал у money\\cabinet-sim\\journal.jsonl, квитанції поруч."""

    is_real = False
    name = "Симулятор Електронного кабінету (локально, без мережі)"

    def __init__(self, root: Path):
        self.dir = Path(root) / "money" / "cabinet-sim"
        self.root = Path(root)

    # ------------------------------------------------ journal / журнал

    @property
    def journal_path(self) -> Path:
        return self.dir / "journal.jsonl"

    def journal(self) -> list[dict]:
        out = []
        try:
            for line in self.journal_path.read_text(encoding="utf-8").splitlines():
                try:
                    out.append(json.loads(line))
                except Exception:
                    continue
        except Exception:
            pass
        return out

    def accepted(self, year: int, period: int) -> dict | None:
        """EN: the last REGISTERED declaration for the period (звітна or звітна нова). / UA: остання зареєстрована."""
        found = None
        for r in self.journal():
            if r.get("status") == "accepted" and r.get("year") == year and r.get("period") == period:
                found = r
        return found

    def _write(self, rec: dict) -> None:
        from dante.kharakternyk import redact
        self.dir.mkdir(parents=True, exist_ok=True)
        with self.journal_path.open("a", encoding="utf-8") as f:
            f.write(redact(json.dumps(rec, ensure_ascii=False)) + "\n")

    def _next_no(self, today: date) -> str:
        n = len(self.journal()) + 1
        return f"СИМ-{today.year}-{n:06d}"

    # ------------------------------------------------ checks / перевірки

    def check(self, decl: dict, today: date | None = None) -> tuple[list[str], list[str], dict]:
        """EN: (errors, warnings, rows in kopecks). Errors -> "not accepted". / UA: (помилки, попередження, рядки)."""
        today = today or date.today()
        err, warn, k = [], [], {}
        if not isinstance(decl, dict):
            return ["документ не є декларацією (порожній або зіпсований)"], [], {}
        if decl.get("form") != FORM:
            err.append(f"код форми «{decl.get('form')}», а очікується {FORM} — не та форма")
        if decl.get("simulator") is not True:
            err.append("у документі немає позначки «симулятор»: у симулятор приймаю лише навчальні документи")
        kind = decl.get("type")
        if kind not in TYPES:
            err.append(f"тип декларації «{kind}» невідомий: звітна, звітна нова або уточнююча")
        elif kind == "уточнююча":
            err.append("уточнюючу декларацію (розділи VI і VIII) симулятор ще не вміє перевіряти — у справжньому "
                       "кабінеті її подаєш ти сам")
        try:
            year, period = int(decl.get("year")), int(decl.get("period"))
            if period not in PERIODS:
                raise ValueError
        except (TypeError, ValueError):
            err.append("звітний період не вказано або вказано хибно (рік і I квартал / півріччя / три квартали / рік)")
            return err, warn, k
        if decl.get("group") != 3:
            err.append(f"група {decl.get('group')}: симулятор поки приймає лише декларацію 3 групи")
            return err, warn, k
        if today <= period_end(year, period):
            err.append(f"період «{PERIODS[period]} {year}» ще не закінчився ({period_end(year, period).isoformat()}) — "
                       "декларацію за нього подати не можна")
        head = decl.get("header") or {}
        code = head.get("rnokpp")
        if code:
            if not rnokpp_ok(code):
                err.append("РНОКПП у заголовку хибний (10 цифр із контрольною цифрою)")
        else:
            warn.append("ПІБ, РНОКПП і податкову адресу симулятор не вимагає: у справжньому кабінеті їх бере з твого "
                        "КЕП і реєстрації, а Характерник їх не зберігає")
        rows = decl.get("rows") or {}
        for r in ROWS_G3:
            v = rows.get(r, "0.00")
            try:
                k[r] = kop(v if v not in (None, "") else "0")
            except ValueError:
                err.append(f"рядок {r}: «{v}» — не сума в гривнях з копійками")
                k[r] = 0
        for r in ("05", "06", "07", "08", "09", "10", "11", "12", "13", "21", "23", "24"):
            if k.get(r, 0) < 0:
                err.append(f"рядок {r} від'ємний")
        if err:
            return err, warn, k
        tax = M.load_tax(self.root, year)
        if int(tax.get("year", 0)) != year:
            err.append(f"у симуляторі немає ставок і лімітів на {year} рік (їх треба підтвердити: kharakternyk.bat "
                       f"ставки {year})")
            return err, warn, k
        # EN/UA: section IV and V arithmetic / арифметика розділів IV і V
        if k["05"] and k["06"]:
            warn.append("заповнено і рядок 05 (3%), і рядок 06 (5%): так буває лише при зміні ставки протягом року — "
                        "звір")
        if bool(decl.get("vat")) and k["06"]:
            warn.append("платник ПДВ показав дохід за ставкою 5% (рядок 06) — звір ставку")
        if k["08"] != k["05"] + k["06"] + k["07"]:
            err.append(f"рядок 08 ({uah(k['08'])}) ≠ 05 + 06 + 07 ({uah(k['05'] + k['06'] + k['07'])})")
        for r, base, num, den, p in (("09", "07", 15, 100, "15%"), ("10", "05", 3, 100, "3%"),
                                     ("11", "06", 5, 100, "5%")):
            want = pct_kop(k[base], num, den)
            if k[r] != want:
                err.append(f"рядок {r} ({uah(k[r])}) ≠ рядок {base} × {p} ({uah(want)})")
        if k["12"] != k["09"] + k["10"] + k["11"]:
            err.append(f"рядок 12 ({uah(k['12'])}) ≠ 09 + 10 + 11 ({uah(k['09'] + k['10'] + k['11'])})")
        prev = self.accepted(year, period - 1) if period > 1 else None
        prev_rows = {r: kop(v) for r, v in ((prev or {}).get("rows") or {}).items()} if prev else {}
        if period == 1:
            if k["13"] or k["24"]:
                err.append("за I квартал рядки 13 і 24 мають бути 0: попереднього періоду цього року немає")
        elif prev:
            if k["13"] != prev_rows.get("12", 0):
                err.append(f"рядок 13 ({uah(k['13'])}) ≠ рядку 12 декларації за {PERIODS[period - 1]} "
                           f"({uah(prev_rows.get('12', 0))}, {prev.get('reg_no')})")
            if k["24"] != prev_rows.get("23", 0):
                err.append(f"рядок 24 ({uah(k['24'])}) ≠ рядку 23 декларації за {PERIODS[period - 1]} "
                           f"({uah(prev_rows.get('23', 0))})")
            if k["08"] < prev_rows.get("08", 0):
                err.append(f"наростаючий підсумок зменшився: рядок 08 ({uah(k['08'])}) менший, ніж за "
                           f"{PERIODS[period - 1]} ({uah(prev_rows.get('08', 0))})")
        else:
            warn.append(f"декларації за {PERIODS[period - 1]} {year} у журналі симулятора немає — рядки 13 і 24 "
                        "звірити ні з чим")
        if k["14.1"] != k["12"] - k["13"]:
            err.append(f"рядок 14.1 ({uah(k['14.1'])}) ≠ 12 − 13 ({uah(k['12'] - k['13'])})")
        if k["14"] != k["14.1"]:
            err.append(f"рядок 14 ({uah(k['14'])}) ≠ 14.1 ({uah(k['14.1'])}): додатка 2 немає, тож 14.2 порожній")
        if k["14.1"] < 0:
            warn.append("рядок 14.1 від'ємний: за наростаючим підсумком податку менше, ніж уже нараховано — звір")
        # EN/UA: the group limit / ліміт групи
        limit = kop(str(tax["group3"]["limit"]))
        if k["05"] + k["06"] > limit:
            err.append(f"дохід за ставками 3% і 5% ({uah(k['05'] + k['06'])}) більший за ліміт 3 групи "
                       f"({uah(limit)}): перевищення має йти в рядок 07 за 15%")
        if k["07"]:
            warn.append("заповнено рядок 07 (15%): це перевищення ліміту або порушення умов — з наступного кварталу "
                        "треба перейти на загальну систему, звір із бухгалтером")
        # EN/UA: military levy (section VIII, subsection 2) / військовий збір
        want23 = pct_kop(k["05"] + k["06"] + k["07"], 1, 100)
        if k["23"] != want23:
            err.append(f"рядок 23 ({uah(k['23'])}) ≠ (05 + 06 + 07) × 1% ({uah(want23)})")
        if k["25"] != k["23"] - k["24"]:
            err.append(f"рядок 25 ({uah(k['25'])}) ≠ 23 − 24 ({uah(k['23'] - k['24'])})")
        # EN/UA: annex 1 (ESV) only with the year declaration / додаток 1 лише з річною
        annex = decl.get("annex1")
        if period != 4:
            if annex or k["21"]:
                err.append("додаток 1 (ЄСВ) і рядок 21 подаються лише з річною декларацією")
        elif decl.get("esv_exempt"):
            if annex or k["21"]:
                err.append("позначено, що від ЄСВ звільнений, а додаток 1 або рядок 21 заповнено")
        else:
            err += self._check_annex(annex, k, tax, warn)
        # EN/UA: a repeated filing / повторне подання
        before = self.accepted(year, period)
        dl = deadline(year, period)
        if kind == "звітна" and before:
            err.append(f"за {PERIODS[period]} {year} уже зареєстровано {before.get('reg_no')}: до строку подають "
                       "«звітну нову», після строку — уточнюючу")
        if kind == "звітна нова":
            if not before:
                err.append("«звітна нова» замінює вже подану звітну, а за цей період у журналі нічого немає")
            elif today > dl:
                err.append(f"строк подання ({dl.isoformat()}) минув: «звітну нову» вже не можна, лише уточнюючу")
        if today > dl and not err:
            warn.append(f"подано після строку ({dl.isoformat()}): за справжнє запізнення можливий штраф (ст. 120 ПКУ) — "
                        "звірити")
        return err, warn, k

    def _check_annex(self, annex, k: dict, tax: dict, warn: list) -> list[str]:
        err = []
        if not isinstance(annex, dict) or not annex.get("months"):
            return ["річна декларація без додатка 1 (ЄСВ), а звільнення від ЄСВ не позначено"]
        mw = kop(str(tax["min_wage"]))
        rate_num, rate_den = Decimal(str(tax["esv_rate"])).as_integer_ratio()
        seen, total = set(), 0
        for m in annex["months"]:
            try:
                n, base, s = int(m["month"]), kop(m["base"]), kop(m["sum"])
                rt = Decimal(str(m["rate"]))
            except (KeyError, TypeError, ValueError, InvalidOperation):
                err.append(f"додаток 1: рядок місяця зіпсований ({m})")
                continue
            if not 1 <= n <= 12 or n in seen:
                err.append(f"додаток 1: місяць {n} хибний або повторюється")
                continue
            seen.add(n)
            if base < mw:
                err.append(f"додаток 1, місяць {n:02d}: база {uah(base)} менша за мінімальну зарплату {uah(mw)}")
            if base > mw * 20:
                warn.append(f"додаток 1, місяць {n:02d}: база більша за 20 мінімальних зарплат — звір максимальну базу")
            if rt != Decimal(str(tax["esv_rate"])):
                err.append(f"додаток 1, місяць {n:02d}: ставка {rt} ≠ {tax['esv_rate']}")
            want = pct_kop(base, rate_num, rate_den)
            if s != want:
                err.append(f"додаток 1, місяць {n:02d}: внесок {uah(s)} ≠ база × ставка ({uah(want)})")
            total += s
        try:
            if kop(annex.get("total")) != total:
                err.append(f"додаток 1: «Усього» {annex.get('total')} ≠ сумі місяців {uah(total)}")
        except ValueError:
            err.append("додаток 1: «Усього» не вказано")
        if k["21"] != total:
            err.append(f"рядок 21 ({uah(k['21'])}) ≠ «Усього» додатка 1 ({uah(total)})")
        if len(seen) < 12:
            warn.append(f"додаток 1 має {len(seen)} місяців з 12: так лише, якщо ФОП діяв не весь рік — звір")
        return err

    # ------------------------------------------------ submit / подати

    def submit(self, decl: dict, today: date | None = None) -> dict:
        """EN: accept a document, check it, write the journal and both receipts. Returns the result.
           UA: прийняти документ, перевірити, записати журнал і обидві квитанції. Повертає результат."""
        today = today or date.today()
        now = datetime.now().isoformat(timespec="seconds")
        reg = self._next_no(today)
        errors, warnings, k = self.check(decl, today)
        status = "rejected" if errors else "accepted"
        year, period = (decl or {}).get("year"), (decl or {}).get("period")
        r1 = "\n".join([BANNER, "", "КВИТАНЦІЯ №1 (симуляція)", f"Документ {FORM} доставлено до симулятора {now}.",
                        f"Номер у журналі симулятора: {reg}.", "Це лише навчальне подання."])
        r2_head = ("ЗАРЕЄСТРОВАНО (симуляція)" if status == "accepted" else "НЕ ПРИЙНЯТО (симуляція)")
        r2 = [BANNER, "", f"КВИТАНЦІЯ №2 (симуляція): {r2_head}", f"Номер: {reg}, {now}.",
              f"Період: {PERIODS.get(period, '?')} {year}, тип: {(decl or {}).get('type')}."]
        if errors:
            r2 += ["", "Причини:"] + [f"- {e}" for e in errors]
        if warnings:
            r2 += ["", "Зауваження:"] + [f"- {w}" for w in warnings]
        if status == "accepted":
            r2 += ["", f"Єдиний податок до сплати за період (рядок 14): {uah(k['14'])} грн.",
                   f"Військовий збір до сплати за період (рядок 25): {uah(k['25'])} грн."]
            if period == 4 and k.get("21"):
                r2.append(f"ЄСВ за рік за додатком 1 (рядок 21): {uah(k['21'])} грн.")
        r2 = "\n".join(r2)
        rec = {"simulator": True, "reg_no": reg, "at": now, "day": today.isoformat(), "status": status,
               "form": (decl or {}).get("form"), "type": (decl or {}).get("type"), "year": year, "period": period,
               "group": (decl or {}).get("group"), "rnokpp": mask_id(((decl or {}).get("header") or {}).get("rnokpp")),
               "rows": {r: uah(v) for r, v in k.items()}, "errors": errors, "warnings": warnings}
        self._write(rec)
        rd = self.dir / "receipts"
        rd.mkdir(parents=True, exist_ok=True)
        from dante.kharakternyk import redact
        (rd / f"{reg}-1.txt").write_text(redact(r1) + "\n", encoding="utf-8")
        (rd / f"{reg}-2.txt").write_text(redact(r2) + "\n", encoding="utf-8")
        return {"simulator": True, "reg_no": reg, "status": status, "errors": errors, "warnings": warnings,
                "receipt1": r1, "receipt2": r2, "rows": rec["rows"]}

    def journal_text(self, limit: int = 20) -> str:
        rows = self.journal()[-limit:]
        if not rows:
            return BANNER + "\n\nУ журналі симулятора ще нічого немає."
        lines = [BANNER, "", "Журнал симулятора (останні подання):"]
        for r in rows:
            st = "зареєстровано" if r.get("status") == "accepted" else "не прийнято"
            lines.append(f"- {r.get('reg_no')} {r.get('at')}: {PERIODS.get(r.get('period'), '?')} {r.get('year')}, "
                         f"{r.get('type')} — {st}" + (f" ({len(r.get('errors') or [])} помилок)"
                                                     if r.get("errors") else ""))
        return "\n".join(lines)
