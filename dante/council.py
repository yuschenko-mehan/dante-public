"""
council.py — a short pre-execution council (нарада): a few models propose a plan, then one merge.
council.py — коротка нарада перед виконанням: кілька моделей дають план, тоді один звід.

EN: cross-checks the approach before a mission. Defensive: degrades to a single voice, then to "".
    Kept cheap (short answers) and local-first so it does not burn cloud quota.
UA: звіряє підхід перед місією. Захищено: до одного голосу, тоді до "". Дешево (стислі відповіді),
    локальні моделі перші, щоб не палити хмарну квоту.
"""
from __future__ import annotations


def deliberate(goal: str, llms, k: int = 3, max_tokens: int = 300) -> str:
    """EN: gather up to k short plans, synthesize one. Returns "" if no model answered.
       UA: зібрати до k стислих планів і звести в один. "" якщо ніхто не відповів."""
    proposals: list[str] = []
    for llm in list(llms)[:k]:
        try:
            out = llm.complete("Ти — радник. Дай стислий план (3-5 кроків), без коду.",
                               goal, max_tokens=max_tokens, timeout_s=60, retries=1)
            text = getattr(out, "content", str(out)).strip()
            if text:
                proposals.append(text)
        except Exception:
            pass
    if not proposals:
        return ""
    if len(proposals) == 1:
        return proposals[0]
    try:  # EN: merge with the first model. / UA: звести першою моделлю.
        merged = llms[0].complete(
            "Зведи ці плани в один короткий план без повторів, збережи найкраще / merge into one short plan.",
            "\n---\n".join(proposals), max_tokens=max_tokens, timeout_s=60, retries=1)
        return getattr(merged, "content", str(merged)).strip() or proposals[0]
    except Exception:
        return proposals[0]
