"""
voice_bench.py — a small exam of DANTE's voice: 20 typical questions of the author, every answer scored by the rules.
voice_bench.py — маленький іспит голосу Данте: 20 типових питань автора, кожна відповідь оцінюється за правилами.

EN: Run on the work PC:  python -m dante.voice_bench      (asks the real Kermanych, writes outbox/voice-bench.md)
    The score is mechanical (voice.check_reply + a short first sentence), so it is cheap and repeatable: run it
    before and after a change to see whether the voice got better. It does not judge whether the facts are right.
UA: Запуск на робочому ПК:  python -m dante.voice_bench   (питає справжнього Керманича, пише outbox/voice-bench.md)
    Оцінка механічна (voice.check_reply + коротке перше речення): дешево й повторювано. Запускай до і після змін.
    Чи правдиві факти — не оцінює.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from dante import voice

QUESTIONS = [
    "який стан системи?",
    "що зараз робить Данте?",
    "чому впав потяг уночі?",
    "скільки задач прийнято сьогодні?",
    "що мені треба зробити самому?",
    "пульт живий?",
    "які моделі зараз працюють?",
    "чому критик не прийняв останню задачу?",
    "що таке Залізниця, простими словами?",
    "можна вимкнути комп'ютер?",
    "що робити, якщо зникло світло?",
    "чи витрачаються гроші на моделі?",
    "що нового за вчора?",
    "навіщо потрібен критик?",
    "чому так довго немає результату?",
    "що лежить у черзі?",
    "як відкотити останню зміну?",
    "привіт",
    "дякую",
    "поясни останню помилку сторожа",
]


def score(answer: str) -> dict:
    """EN: 0-10 for one answer: 10 minus penalties for each problem. / UA: 0-10 за відповідь: 10 мінус штрафи."""
    issues = voice.check_reply(answer)
    penalty = {"empty": 10, "not_ukrainian": 6, "russian_letters": 3, "time_promise": 2, "filler_opening": 2,
               "filler_closing": 1, "too_long": 2}
    points = 10 - sum(penalty.get(i, 1) for i in issues)
    first = voice.first_sentence(answer)
    if len(first.split()) > 30:
        issues.append("long_first_sentence")
        points -= 2
    return {"score": max(0, points), "issues": issues}


def run(ask, questions=None) -> dict:
    """EN: ask every question with ask(q) -> str; returns {"average", "rows"}. Never raises on one bad answer.
       UA: поставити кожне питання через ask(q) -> str; повертає {"average", "rows"}."""
    rows = []
    for q in questions or QUESTIONS:
        try:
            a = ask(q) or ""
        except Exception as e:
            a = ""
            rows.append({"q": q, "a": f"(помилка: {e})", "score": 0, "issues": ["error"]})
            continue
        rows.append({"q": q, "a": a, **score(a)})
    avg = round(sum(r["score"] for r in rows) / max(1, len(rows)), 2)
    return {"average": avg, "rows": rows}


def render(result: dict) -> str:
    lines = [f"# Іспит голосу Данте — {time.strftime('%Y-%m-%d %H:%M')}", "",
             f"Середній бал: **{result['average']}/10** за {len(result['rows'])} питань.", ""]
    for r in result["rows"]:
        lines.append(f"## {r['q']} — {r['score']}/10 {('(' + ', '.join(r['issues']) + ')') if r['issues'] else ''}")
        lines.append(r["a"])
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    from dante import kermanych
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    # EN: keep the exam out of the real conversation; each question starts with an empty history.
    # UA: іспит не потрапляє в справжню розмову; кожне питання — з порожньою історією.
    bench_chat = kermanych.OUT / "voice-bench-chat.jsonl"

    def ask(q):
        bench_chat.unlink(missing_ok=True)
        kermanych.HISTORY = bench_chat
        return kermanych.solve(q)
    res = run(ask)
    text = render(res)
    out = kermanych.OUT / "voice-bench.md"
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    except OSError:
        pass
    print(f"Середній бал голосу: {res['average']}/10. Звіт: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
