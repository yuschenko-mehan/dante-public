"""
kharakternyk_chat.py — the conversation with Kharakternyk (its own window in the web dashboard: /role/kharakternyk).
kharakternyk_chat.py — розмова з Характерником (окреме вікно у веб-панелі: /role/kharakternyk).

EN: Spec docs/SPEC-2026-12-20-kharakternyk.md §12. The engine is dante.role_chat (shared with Chumak); this file gives
    Kharakternyk's rules and its evidence: FRESH facts computed by code before every question (its report, money,
    the next tax deadlines, what waits for Mykola, the apps it looks after), so the model explains numbers and never
    computes taxes itself. The conversation never publishes, pays, signs or submits anything.
UA: Рушій — dante.role_chat (спільний із Чумаком); тут правила Характерника і його докази: СВІЖІ факти, пораховані
    кодом перед кожним питанням (звіт, гроші, найближчі податкові строки, що чекає рішення, застосунки на супроводі),
    тож модель пояснює цифри й сама податків не рахує. Розмова нічого не публікує, не платить, не підписує й не подає.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from dante import role_chat

ROLE = "kharakternyk"
SPEAKER = "Характерник"
HIST_NAME = "kharakternyk-chat.jsonl"
PART = 6000

RULES = ("Як працюєш у розмові:\n"
         "- Висновок першим. Спираєшся на ФАКТИ перед питанням (їх порахував код), файли-докази й пам'ять розмови. "
         "Якщо потрібен файл, напиши окремим рядком [READ: шлях] (шлях відносно кореня Данте) і більше нічого. Не "
         "вигадуй шляхів.\n"
         "- Суми податків і грошей бери лише з ФАКТІВ: код рахує їх двічі. Сам податків не рахуй і ставок не вигадуй; "
         "якщо цифри немає — скажи, яку команду запустити (kharakternyk.bat гроші, календар, декларація). Ставки й "
         "строки — завжди з позначкою «звірити».\n"
         "- Реєстрацію ФОП, декларації, акаунти, умови платформ, оплату, публікацію оновлень і відповіді на відгуки "
         "робить автор сам: ти готуєш до кінця й кажеш, що натиснути і де.\n"
         "- Ти нічого не публікуєш, не платиш, не підписуєш і не подаєш; файли з ключами не читаєш. Усе платне — "
         "лише після явної згоди автора, двічі, з сумою.\n"
         "- Де брати проєкти й гранти — робота Чумака; відсилай до нього.")
LONG = re.compile(r"план|звіт|податк|фоп|деклар|облік|гроші|дохід|витрат|розмі|платформ|застосун|відгук|збо[їй]|"
                  r"оновлен|календар|строк", re.I)

load = role_chat.load


def _head(p: Path, n: int = PART) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")[:n]
    except Exception:
        return ""


def evidence(root) -> str:
    """EN: fresh facts before every question. / UA: свіжі факти перед кожним питанням."""
    root = Path(root)
    out = root / "outbox"
    parts = ["ФАЙЛИ-ДОКАЗИ, які можна просити рядком [READ: шлях] (шляхи відносно кореня Данте): "
             "outbox/kharakternyk-report.md, outbox/kharakternyk-money.md, outbox/kharakternyk-apps.md, "
             "outbox/kharakternyk/waiting.md, outbox/chumak-report.md, money/ledger.jsonl"]
    for rel in ("kharakternyk-report.md", "kharakternyk-money.md", "kharakternyk-apps.md", "kharakternyk/waiting.md"):
        t = _head(out / rel)
        if t.strip():
            parts.append(f"## outbox/{rel} (початок)\n" + role_chat.PC.mask(t))
    try:
        from dante import kharakternyk_fop as F
        from dante import kharakternyk_money as M
        group = int(M.settings(root).get("fop_group") or 3)
        parts.append("## НАЙБЛИЖЧІ СТРОКИ (пораховано кодом, звірити)\n" + F.calendar_text(group=group, days=60))
    except Exception as e:
        parts.append(f"## НАЙБЛИЖЧІ СТРОКИ\nне вдалося порахувати: {type(e).__name__}")
    parts.append(money_now(root))
    apps = apps_now(root)
    if apps:
        parts.append(apps)
    if not any(p.startswith("## outbox/") for p in parts):
        parts.insert(1, "Звітів Характерника ще немає: їх збирає кнопка «Зібрати звіт» або kharakternyk.bat.")
    return "\n\n".join(parts)


def _no_network(url):
    raise OSError("у розмові курс береться лише з кешу")


def money_now(root, today: date | None = None) -> str:
    """EN: FRESH money facts from the ledger, computed by code before every question (2026-12-29). The report on disk
           may be days old; this is not. No network: exchange rates only from the cache (money\\rates.json).
       UA: СВІЖІ факти про гроші з обліку, пораховані кодом перед кожним питанням (29.12.2026). Звіт на диску може
           бути давній, це — ні. Без мережі: курс лише з кешу."""
    from dante import kharakternyk_money as M
    today = today or date.today()
    y, q = today.year, (today.month - 1) // 3 + 1
    try:
        rows = M.entries(root)
        rate = lambda c, d: M.nbu_rate(c, d, fetch=_no_network, root=Path(root))
        s = M.quarter_summary(rows, y, q, rate)
        cum = M.quarter_summary(rows, y, q, rate, upto=True)
    except Exception as e:
        return f"## ГРОШІ ЗАРАЗ\nне вдалося порахувати: {type(e).__name__}"
    lines = [f"## ГРОШІ ЗАРАЗ (пораховано кодом з обліку на {today.isoformat()}; курс лише з кешу НБУ)",
             f"- записів в обліку всього: {len(rows)}",
             f"- {q} квартал {y}: дохід {M._fmt(s['income_uah'])} грн, витрати {M._fmt(s['expense_uah'])} грн",
             f"- з початку {y}: дохід {M._fmt(cum['income_uah'])} грн, витрати {M._fmt(cum['expense_uah'])} грн"]
    if s["missing_rate"] or cum["missing_rate"]:
        n = len({r.get('id', id(r)) for r in s["missing_rate"] + cum["missing_rate"]})
        lines.append(f"- без курсу в кеші, не пораховано: {n} (повний підрахунок з курсом НБУ: kharakternyk.bat гроші)")
    lines.append("- податки за цей квартал рахує команда kharakternyk.bat гроші (двічі, з позначкою «оцінка»); сам не "
                 "рахуй")
    return "\n".join(lines)


def apps_now(root) -> str:
    """EN: the apps under maintenance, read without creating anything. / UA: застосунки на супроводі, лише читання."""
    import json
    try:
        rows = json.loads((Path(root) / "apps" / "apps.json").read_text(encoding="utf-8"))
    except Exception:
        return ""
    names = [f"{r.get('name')} ({r.get('package') or 'пакет не вказано'}, версія {r.get('version') or '?'}, "
             f"оновлено {r.get('last_update') or '?'})" for r in rows if isinstance(r, dict) and r.get("name")]
    return ("## ЗАСТОСУНКИ НА СУПРОВОДІ (apps/apps.json)\n" + "\n".join(f"- {n}" for n in names)) if names else ""


def ask(q: str, complete, root, hist_path, evidence_text: str = "") -> str:
    """EN: one turn with Kharakternyk (same signature as chumak_chat.ask). / UA: один хід розмови з Характерником."""
    return role_chat.ask(q, complete, root, hist_path, role=ROLE, rules=RULES, speaker=SPEAKER, long_re=LONG)
