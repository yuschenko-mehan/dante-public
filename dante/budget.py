"""
budget.py — daily cloud-call budget + "after N failures -> human" escalation. Protects free limits.
budget.py — денний ліміт хмарних викликів + ескалація «після N невдач -> людина». Береже ліміти.

EN: free APIs die fast (a 3+3+3+3 scheme is ~12 cloud calls per task). This caps cloud calls per
    UTC day (persisted), so the queue never silently burns the quota. And `should_escalate` gives the
    rule the author asked for: after N failed attempts, a human decides (route to needs-claude).
UA: безкоштовні API швидко вичерпуються (схема 3+3+3+3 ≈ 12 хмарних викликів на задачу). Це обмежує
    хмарні виклики на добу (зберігається), щоб черга не палила квоту мовчки. А `should_escalate` —
    правило автора: після N невдач вирішує людина (у needs-claude).
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from dante.paths import ROOT

_DEFAULT_STATE = ROOT / "master" / "cloud-budget.json"
_DEFAULT_LIMIT = 300  # EN: cloud calls/day; tune to the tightest free tier. / UA: хмарних викликів/добу.


class CloudBudget:
    """EN: at most `limit` cloud calls per UTC day; state persists across runs.
       UA: не більше `limit` хмарних викликів на добу (UTC); стан зберігається між запусками."""

    _default = None

    def __init__(self, limit: int = _DEFAULT_LIMIT, state: Path | str = _DEFAULT_STATE):
        self.limit = int(limit)
        self.state = Path(state)

    @classmethod
    def default(cls) -> "CloudBudget":
        if cls._default is None:
            cls._default = cls()
        return cls._default

    def _load(self) -> dict:
        today = time.strftime("%Y-%m-%d")
        try:
            d = json.loads(self.state.read_text(encoding="utf-8"))
            if d.get("day") == today:
                return d
        except Exception:
            pass
        return {"day": today, "used": 0}

    def allow(self) -> bool:
        """EN: True and count one call if under the daily cap, else False. / UA: True і +1, якщо не вичерпано."""
        d = self._load()
        if d["used"] >= self.limit:
            return False
        d["used"] += 1
        try:
            self.state.parent.mkdir(parents=True, exist_ok=True)
            self.state.write_text(json.dumps(d), encoding="utf-8")
        except Exception:
            pass  # EN: budgeting must never crash a run / UA: облік не має валити прогін
        return True

    def remaining(self) -> int:
        return max(0, self.limit - self._load()["used"])


def should_escalate(attempts: int, max_attempts: int) -> bool:
    """EN: after `max_attempts` failed tries, a human decides. / UA: після N невдач — людина."""
    return attempts >= max_attempts
