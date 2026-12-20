"""
critic_panel.py — a panel of critics. TESTS are the hard gate; the panel decides whether the green code is accepted.
critic_panel.py — панель критиків. Жорсткий гейт — ТЕСТИ; панель вирішує, чи прийняти зелений код.

EN: the pass mark comes from the settings: config.critic_pass_mark(settings). The author decided on 2026-12-20
    that the Critic accepts only 10 out of 10 (config.AUTHOR_CRITIC_PASS_SCORE). Pass = median score >= mark OR
    at least 2 of 3 critics >= mark; with mark 10 both mean "at least 2 of 3 judges gave 10". THRESHOLD below is
    only the fallback for callers without settings (old tests). Local models are tried first to save cloud quota.
UA: поріг береться з налаштувань: config.critic_pass_mark(settings). Автор вирішив 20.12.2026: Критик приймає
    лише 10 з 10. Прохід = медіана >= ПОРІГ АБО щонайменше 2 з 3 критиків >= ПОРІГ; при порозі 10 обидві умови
    означають «щонайменше 2 з 3 суддів дали 10». THRESHOLD нижче — лише запасне значення для викликів без
    налаштувань (старі тести). Локальні моделі перші, щоб берегти хмарну квоту.
"""
from __future__ import annotations

from statistics import median

from dante.critic import critic_prompt, parse_critic

THRESHOLD = 8.0  # EN: fallback without settings (old tests); real runs use config.critic_pass_mark. / UA: запасний поріг.


def panel_pass(scores, threshold: float = THRESHOLD) -> bool:
    """EN: median>=thr OR >=2 critics>=thr; empty -> False. / UA: медіана або 2-з-3; порожньо -> ні."""
    vals = [float(s) for s in scores if isinstance(s, (int, float))]
    if not vals:
        return False
    two_strong = sum(1 for s in vals if s >= threshold) >= 2
    return (median(vals) >= threshold) or two_strong


def review(task: str, diff: str, llms, threshold: float = THRESHOLD, k: int = 3) -> dict:
    """EN: ask up to k critics (local first), return scores+verdict+issues. Defensive.
       UA: до k критиків (локальні перші), повернути бали+вердикт+зауваги. Захищено."""
    scores: list[float] = []
    issues: list[str] = []
    unreadable = 0
    # EN: walk the judges until k REAL scores; an unreadable answer is not a "0", the next judge is asked.
    # UA: опитуємо суддів, доки не буде k СПРАВЖНІХ оцінок; нерозпізнана відповідь — не «0», питаємо наступного.
    for llm in list(llms):
        if len(scores) >= k:
            break
        try:
            out = llm.complete("You are a strict but fair code critic.",
                               critic_prompt(task, diff), max_tokens=400, timeout_s=60, retries=1)
            parsed = parse_critic(getattr(out, "content", str(out)))
            if parsed.get("issues") == ["critic answer unreadable"]:
                unreadable += 1
                continue
            scores.append(parsed["score"])
            issues += parsed["issues"]
        except Exception:
            pass  # EN: a missing critic must not break the gate / UA: брак критика не ламає гейт
    return {
        "scores": scores,
        "median": median(scores) if scores else 0.0,
        "passed": panel_pass(scores, threshold),
        "issues": issues,
        "unreadable": unreadable,
    }
