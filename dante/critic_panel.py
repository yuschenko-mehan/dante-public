"""
critic_panel.py — a panel of critics with a sane gate. TESTS are the hard gate; critics only advise.
critic_panel.py — панель критиків з розумним гейтом. Жорсткий гейт — ТЕСТИ; критики лише радять.

EN: NEVER requires 10/10 — weak local models can't reach it (they either lie "10" = false pass,
    or never give 10 = endless fail). Pass = median score >= THRESHOLD OR at least 2 of 3 critics
    score >= THRESHOLD. Local models are tried first to save cloud quota.
UA: НІКОЛИ не вимагає 10/10 — слабкі локальні моделі його не дають (або брешуть «10» = фальшивий
    прохід, або ніколи = вічний фейл). Прохід = медіана >= ПОРІГ АБО щонайменше 2 з 3 критиків >=
    ПОРІГ. Локальні моделі перші, щоб берегти хмарну квоту.
"""
from __future__ import annotations

from statistics import median

from dante.critic import critic_prompt, parse_critic

THRESHOLD = 8.0  # EN: advisory pass mark (never 10). / UA: порадний бал (ніколи 10).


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
