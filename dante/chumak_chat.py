"""
chumak_chat.py — the conversation with Chumak (its own window in the web dashboard: /role/chumak).
chumak_chat.py — розмова з Чумаком (окреме вікно у веб-панелі: /role/chumak).

EN: Spec: docs/SPEC-2026-12-20-chumak.md §6. Mykola, 2026-12-20: Chumak has its own window and talks as well as
    Claude does. The engine is dante.role_chat (shared with the next role windows); this file only gives Chumak's
    rules, the evidence (its latest report) and the long-answer topics.
UA: Микола 20.12.2026: Чумак має окреме вікно й розмовляє не гірше за Claude. Рушій — dante.role_chat (спільний
    для наступних вікон ролей); тут лише правила Чумака, докази (його останній звіт) і теми довгих відповідей.
"""
from __future__ import annotations

import re
from pathlib import Path

from dante import role_chat

ROLE = "chumak"
SPEAKER = "Чумак"
HIST_NAME = "chumak-chat.jsonl"
REPORT_CHARS = 20000

RULES = ("Як працюєш у розмові:\n"
         "- Спираєшся на свій останній звіт, файли проєкту й пам'ять розмови. Якщо потрібен файл, якого немає перед "
         "тобою, напиши окремим рядком [READ: шлях] (шлях відносно кореня Данте) і більше нічого: Данте прочитає файл і "
         "спитає тебе знову. Не вигадуй шляхів.\n"
         "- Не вигадуй програм, грантів, магазинів і сум. Суми, дедлайни, умови й безкоштовність, яких не знаєш "
         "напевно, пиши «перевірити». Пропонуй лише те, що безкоштовне на старті; якщо місце бере частку чи комісію — "
         "скажи про це.\n"
         "- Коли питають, де реалізувати проєкт або як заробити, — конкретно: куди, що дає, хто може подаватись, "
         "що це коштує, наступний крок; і окремо в Україні, і у світі.\n"
         "- Новий повний звіт автор збирає кнопкою «Зібрати звіт» у цьому вікні або chumak.bat.\n"
         "- Розміщення на платформах, супровід, бухгалтерія ФОП і розрахунки грошей — робота Характерника, "
         "окремої ролі Данте з власним вікном /role/kharakternyk; він бере твої місця з outbox/chumak/<проєкт>.json. "
         "Такі питання відсилай до нього, сам суми й податки не рахуй.\n"
         "- Про проєкт кажи лише те, що є у фактах і звіті: не називай його медичним, лікувальним, сертифікованим чи "
         "прибутковим і нічого не гарантуй, якщо цього немає у фактах; обмеження проєкту з фактів називай прямо.\n"
         "- Дедлайни, що вже минули, так і називай минулими; не радь подаватись туди, де набір закрито.\n"
         "- Новий звіт для іншого проєкту збирають у цьому вікні: назва теки з projects і короткий опис.\n"
         "- Нічого нікуди не подаєш і не оплачуєш, файли з ключами не читаєш: вирішує автор.")
LONG = re.compile(r"план|місц|грант|програм|реаліз|бізнес|заробит|ринок|магазин|акселератор|конкурс|замовник|"
                  r"підтримк|фонд|продат|продаж", re.I)

load = role_chat.load


def evidence(root) -> str:
    """EN: what Chumak sees before every question: the start of the latest report and the list of reports.
       UA: що Чумак бачить перед кожним питанням: початок останнього звіту і перелік звітів."""
    root = Path(root)
    out = root / "outbox"
    try:
        rep = (out / "chumak-report.md").read_text(encoding="utf-8", errors="replace")[:REPORT_CHARS]
    except Exception:
        rep = ""
    try:
        names = sorted(p.name for p in (out / "chumak").glob("*.md"))
    except Exception:
        names = []
    files = ", ".join(f"outbox/chumak/{n}" for n in names[:30])
    try:
        projects = sorted(p.name for p in (root / "projects").iterdir() if p.is_dir() and not p.name.startswith("."))
    except Exception:
        projects = []
    proj = ("ПРОЄКТИ в projects (для них можна зібрати звіт): " + ", ".join(projects[:40]) + "\n\n") if projects else ""
    head = ("ФАЙЛИ-ДОКАЗИ, які можна просити рядком [READ: шлях] (шляхи відносно кореня Данте): outbox/chumak-report.md"
            + (", " + files if files else "") + ", outbox/publicist-report.md, projects/<проєкт>/README.md\n\n")
    if not rep.strip():
        return "Звіту Чумака ще немає: його збирає кнопка «Зібрати звіт» або chumak.bat.\n\n" + proj + head
    return proj + head + "## outbox/chumak-report.md (початок)\n" + rep


def ask(q: str, complete, root, hist_path, evidence_text: str = "") -> str:
    """EN: one turn with Chumak (same signature as publicist_chat.ask). / UA: один хід розмови з Чумаком."""
    return role_chat.ask(q, complete, root, hist_path, role=ROLE, rules=RULES, speaker=SPEAKER, long_re=LONG)
