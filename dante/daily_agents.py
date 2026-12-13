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


def _model_say(system: str, user: str) -> str:
    # EN: first free provider that answers (local first). / UA: перший безкоштовний, що відповість.
    try:
        from dante.config import load_settings
        from dante.llm import OpenAICompatibleLLM
        s = load_settings()
        provs = sorted(s.active_providers(), key=lambda p: 0 if p.base_url.startswith("http://127.0.0.1") else 1)
        for p in provs:
            if getattr(p, "paid", False):
                continue
            try:
                r = OpenAICompatibleLLM(p, s).complete(system, user, max_tokens=600, timeout_s=90, retries=0)
                t = getattr(r, "content", "").strip()
                if t:
                    return t
            except Exception:
                continue
    except Exception:
        pass
    return ""


def publicist() -> None:
    ask = ("Проєкт ДАНТЕ — автономний складач коду (Rust/Python, багато ШІ, самолікування). "
           "Дай стислий звіт публіциста українською: 3-5 конкретних кроків просування — "
           "журнали (Scopus/DOAJ) для статті, кут подачі, гранти на open-source ШІ, наступний крок аутрічу.")
    txt = _model_say("Ти — публіцист проєкту ДАНТЕ.", ask) or (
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
