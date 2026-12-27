"""
railway.py — the "railway": pick an OPEN track (free models with quota left) for the train.
railway.py — «залізниця»: обрати ВІЛЬНУ колію (безкоштовні моделі з лишком квоти) для потяга.

EN: when a free model returns 429/402 (quota / rate limit), it is put on a cooldown and skipped;
    the train then runs on the next open track. State persists in master\\railway.json, so a
    quota window that closed stays closed until it is likely to have reset.
UA: коли безкоштовна модель віддає 429/402, її ставлять на кулдаун і пропускають; потяг їде
    наступною вільною колією. Стан у master\\railway.json — вичерпана квота лишається закритою,
    доки ймовірно не скинеться.

Pure functions (now/path injectable) so the logic is fully testable without network.
Чисті функції (now/path можна підставити) — логіка повністю тестована без мережі.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from dante.paths import ROOT

STATE = ROOT / "master" / "railway.json"
COOLDOWN_S = 3600   # EN: skip a rate-limited model for 1 hour / UA: пропускати на годину


def _load(path=STATE) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save(d: dict, path=STATE) -> None:
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(d), encoding="utf-8")
    except Exception:
        pass  # EN: railway bookkeeping must never break a run / UA: облік не валить прогін


def mark_exhausted(name: str, now: float | None = None, cooldown_s: int = COOLDOWN_S, path=STATE) -> None:
    """EN: put a model on cooldown after a quota / rate-limit error. / UA: кулдаун після 429/402."""
    now = time.time() if now is None else now
    d = _load(path)
    d[str(name)] = now + cooldown_s
    _save(d, path)


def is_open(name: str, now: float | None = None, path=STATE) -> bool:
    """EN: True if the model is NOT on cooldown (track is open). / UA: True, якщо колія вільна."""
    now = time.time() if now is None else now
    return _load(path).get(str(name), 0) <= now


def open_tracks(names, k: int = 3, now: float | None = None, path=STATE) -> list[str]:
    """EN: up to k model names whose track is open, order preserved. / UA: до k вільних колій, порядок збережено."""
    now = time.time() if now is None else now
    d = _load(path)
    return [n for n in names if d.get(str(n), 0) <= now][:k]
