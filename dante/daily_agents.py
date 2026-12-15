"""
daily_agents.py — run the daily subagents and write their reports to outbox.
daily_agents.py — запуск щоденних субагентів і запис їхніх звітів у outbox.

EN: Publicist writes promotion ideas (via a free local/cloud model); Commandant does a SAFE dry-run
    cleanup scan of outbox (lists archive candidates, moves NOTHING). Both write a report the web
    dashboard shows. Defensive: never raises.
UA: Публіцист пише ідеї просування (безкоштовною локальною/хмарною моделлю); Комендант робить
    БЕЗПЕЧНИЙ сухий скан outbox (перелік кандидатів на архів, НІЧОГО не переносить). Обидва пишуть
    звіт, який показує веб-дашборд. Захищено: не кидає винятків.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

D = Path(r"C:\DANTE")
OUT = D / "outbox"


def _model_say(system: str, user: str, max_tokens: int = 600) -> str:
    # EN: first free provider that answers (local first). / UA: перший безкоштовний, що відповість.
    try:
        from dante.config import load_settings
        from dante.llm import OpenAICompatibleLLM
        s = load_settings()
        local_first = max_tokens <= 600
        provs = sorted(s.active_providers(), key=lambda p: (0 if p.base_url.startswith("http://127.0.0.1") else 1)
                       if local_first else (0 if "gemini" in p.name else 1))
        for p in provs:
            if getattr(p, "paid", False):
                continue
            try:
                r = OpenAICompatibleLLM(p, s).complete(system, user, max_tokens=max_tokens, timeout_s=240, retries=1)
                t = getattr(r, "content", "").strip()
                if t:
                    return t
            except Exception:
                continue
    except Exception:
        pass
    return ""


def publicist() -> None:
    # EN: facts the model may rely on — everything else must be phrased as a PROPOSAL, never as done.
    # UA: факти, на які модель може спиратись; решта — лише як ПРОПОЗИЦІЯ, ніколи як «вже зроблено».
    facts = ("Факти (і тільки вони): ДАНТЕ — безкоштовний самовідновлюваний оркестратор для Windows; керує "
             "багатьма безкоштовними ШІ; естафета потягів між моделями з обходом вичерпаних квот; бригади, "
             "критик, тестувальники, Майстер; публічний репозиторій github.com/yuschenko-mehan/dante-public; "
             "двомовний EN+UA. Статей, публікацій і грантів у проєкту ПОКИ НЕМАЄ.")
    # EN: author's rule (2026-12-14): at least 10 proposals WORLDWIDE, each with analysis WHY THERE and WHAT exactly.
    # UA: правило автора (14.12.2026): мінімум 10 пропозицій ПО ВСЬОМУ СВІТУ, з аналізом ЧОМУ САМЕ ТАМ і ЩО САМЕ.
    ask = (facts + "\n\nЗвіт публіциста українською: щонайменше 10 ПРОПОЗИЦІЙ по всьому світу (різні країни/регіони: "
           "Україна, ЄС, США, Велика Британія, Азія, міжнародні фонди й конференції; журнали відкритого доступу, гранти на "
           "open-source та ШІ, конкурси, конференції, спільноти, медіа). Для КОЖНОЇ — таблиця або блок: 1) куди саме (назва, "
           "країна, посилання, якщо знаєш напевно); 2) ЩО САМЕ подати (стаття/заявка/демо/доповідь, кут подачі); 3) ЧОМУ САМЕ "
           "ТАМ — аналіз відповідності ДАНТЕ (тематика, вимоги, аудиторія, шанс); 4) ризики й що треба підготувати; "
           "5) орієнтовний наступний крок. Наприкінці — рейтинг топ-3 з обґрунтуванням. Не вигадуй фактів про ДАНТЕ: нічого "
           "не описуй як уже зроблене; якщо не впевнений у дедлайні чи сумі — так і пиши «перевірити».")
    # EN: two halves (1-5, then 6-10 + top-3): one long answer was cut by the model at item 5 (testers' defect 15.12).
    # UA: дві половини (1-5, потім 6-10 + топ-3): одна довга відповідь обривалась на п.5 (брак тестувальників 15.12).
    sys_p = ("Ти — чесний публіцист проєкту ДАНТЕ і аналітик можливостей у світі. Ніколи не вигадуєш досягнень; "
             "кожну пропозицію обґрунтовуєш.")
    p1 = _model_say(sys_p, ask + "\n\nЗАРАЗ дай ЛИШЕ пропозиції 1-5 (Україна, ЄС, США, Велика Британія, Азія), повністю, "
                    "без вступу.", max_tokens=6000)
    p2 = _model_say(sys_p, ask + "\n\nПропозиції 1-5 вже є (див. нижче) — НЕ повторюй їх. ЗАРАЗ дай пропозиції 6-10 "
                    "(міжнародні фонди, журнали відкритого доступу, конференції, спільноти, медіа) і в кінці рейтинг топ-3 "
                    "з усіх 10.\n\n" + p1[:6000], max_tokens=6000) if p1 else ""
    txt = (p1 + "\n\n" + p2).strip() or (
        "Публіцист (резерв — моделі недоступні зараз):\n"
        "- Підготувати чернетку статті про автономний складач коду (новизна: конструктор конструкторів).\n"
        "- Націлитись на журнали відкритого доступу з DOAJ (Software/AI).\n"
        "- Шукати гранти на open-source ШІ (напр. програми для відкритих інструментів).\n"
        "- Викласти демо й README (укр+англ) як вітрину.")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "publicist-report.md").write_text(
        f"# Публіцист / Publicist — {time.strftime('%Y-%m-%d %H:%M')}\n\n{txt}\n", encoding="utf-8")
    print("publicist report written")


def commandant() -> None:
    # EN: SAFE dry-run scan of outbox only (fast; never touches the huge proby tree). / UA: сухий скан лише outbox.
    body = ""
    try:
        from dante.commandant import run
        res = run(str(OUT), str(D / "_archive"), llm=None, dry_run=True)
        cands = res.get("candidates", [])[:40]
        if cands:
            lines = [f"- {c['path']} ({c['size']} б, {c['age_days']:.0f} дн) — {c['reason']}" for c in cands]
            body = ("Сухий скан outbox (нічого НЕ переносилось). Кандидати на архів:\n" + "\n".join(lines))
        else:
            body = "Старих файлів на архів не знайдено (outbox чистий)."
    except Exception as e:
        body = f"Комендант: скан недоступний: {e}"
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "commandant-report.md").write_text(
        f"# Комендант / Commandant — {time.strftime('%Y-%m-%d %H:%M')}\n\n{body}\n", encoding="utf-8")
    print("commandant report written")


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    which = argv[0] if argv else "all"
    if which in ("publicist", "all"):
        publicist()
    if which in ("commandant", "all"):
        commandant()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
