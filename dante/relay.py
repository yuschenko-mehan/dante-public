"""
relay.py — a RELAY of trains ("естафета потягів"). When the active train's AIs run out of quota, an
ADDITIONAL train (a fresh group of AIs) picks up ALL previous results from a checkpoint and carries the
project onward FROM THE STOPPING POINT — a baton pass, not a restart — until the whole project is done.

relay.py — ЕСТАФЕТА потягів. Коли в активного потяга вичерпались ліміти ШІ, ДОДАТКОВИЙ потяг (свіжа
група ШІ) підхоплює ВСІ попередні результати з контрольної точки й веде проєкт далі З МІСЦЯ ЗУПИНКИ —
передача естафети, а не перезапуск — доки весь проєкт не завершено.

Design / Будова:
  EN: every completed step is saved to a checkpoint (relay\\<project>\\checkpoint.json) immediately, so no
      work is ever lost. A "leg" is one train run by one crew. When a crew hits a quota error (429/402)
      its tracks go on cooldown via railway and it is dropped; the next leg starts with a DIFFERENT crew
      (railway's open tracks minus the exhausted ones) and resumes the remaining steps. If no crew is
      open at all, the project is parked as "waiting" (all results saved) until a cooldown frees a track
      or the author steps in — nothing is thrown away.
  UA: кожен виконаний крок одразу пишеться в контрольну точку — робота не губиться. «Етап» (leg) — один
      потяг однієї групи. Коли група впирається в 429/402, її колії йдуть на кулдаун (railway), і її
      знімають; наступний етап стартує ІНШОЮ групою (вільні колії мінус вичерпані) й доробляє решту
      кроків. Якщо вільних колій немає — проєкт паркується як «waiting» (усе збережено), доки кулдаун не
      звільнить колію або не втрутиться автор. Нічого не викидається.

Pure + injectable (path/now) so the relay logic is fully testable without network or real models.
Чисте + ін'єктоване (path/now) — логіка естафети повністю тестована без мережі й реальних моделей.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from dante.paths import ROOT

from dante import railway

RELAY_DIR = ROOT / "relay"


class QuotaExhausted(Exception):
    """EN: raise from a worker when its crew hit a quota / rate limit. / UA: кинути, коли група вичерпала квоту."""


def is_quota_error(text) -> bool:
    """EN: does this error look like a quota / rate-limit (429/402)? / UA: схоже на 429/402?"""
    t = str(text).lower()
    return any(s in t for s in ("429", "402", "quota", "rate limit", "rate-limit",
                                "insufficient", "too many requests", "exhaust"))


# ─────────────────────────── checkpoint / контрольна точка ───────────────────────────

def _cp_path(project: str, base: Path = RELAY_DIR) -> Path:
    safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in str(project))[:60] or "project"
    return Path(base) / safe / "checkpoint.json"


def init_checkpoint(project: str, steps: list[str]) -> dict:
    return {"project": project, "leg": 0, "created": time.strftime("%Y-%m-%d %H:%M:%S"),
            "updated": time.strftime("%Y-%m-%d %H:%M:%S"), "done": {}, "pending": list(steps),
            "exhausted": [], "status": "running"}


def load(project: str, base: Path = RELAY_DIR) -> dict | None:
    try:
        return json.loads(_cp_path(project, base).read_text(encoding="utf-8"))
    except Exception:
        return None


def save(cp: dict, base: Path = RELAY_DIR) -> None:
    try:
        p = _cp_path(cp["project"], base)
        p.parent.mkdir(parents=True, exist_ok=True)
        cp["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
        p.write_text(json.dumps(cp, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass  # EN: checkpoint bookkeeping must never break a run / UA: облік не валить прогін


# ─────────────────────────── crew selection / вибір групи ───────────────────────────

def next_crew(all_tracks, exhausted, k: int = 3, now: float | None = None,
              railway_path=railway.STATE) -> list[str]:
    """EN: a NEW group — open tracks (not on cooldown) minus the ones already exhausted this project.
       UA: НОВА група — вільні колії (не на кулдауні) мінус уже вичерпані в цьому проєкті."""
    remaining = [t for t in all_tracks if t not in set(exhausted)]
    return railway.open_tracks(remaining, k=k, now=now, path=railway_path)


# ─────────────────────────── the relay / естафета ───────────────────────────

def run_relay(project: str, steps: list[str], worker, all_tracks, k: int = 3,
              max_legs: int = 20, base: Path = RELAY_DIR, now: float | None = None,
              railway_path=railway.STATE) -> dict:
    """
    EN: run the project to the end across as many train legs as needed. `worker(step, crew) -> result`
        does one step with the given crew; it should raise QuotaExhausted (or an error that
        is_quota_error recognises) when the crew's quota is gone. Returns the final checkpoint.
    UA: довести проєкт до кінця через стільки етапів-потягів, скільки треба. `worker(step, crew)` робить
        один крок заданою групою; має кинути QuotaExhausted (або помилку, яку впізнає is_quota_error),
        коли квота групи скінчилась. Повертає фінальну контрольну точку.
    """
    cp = load(project, base) or init_checkpoint(project, steps)
    # EN: resume FROM THE STOPPING POINT: tracks whose railway cooldown has expired come back into
    #     service, so an additional train can start again later instead of the project staying parked.
    # UA: відновлення З МІСЦЯ ЗУПИНКИ: колії, у яких минув кулдаун, повертаються в роботу — тож
    #     додатковий потяг може рушити знову, а не стояти вічно на паркуванні.
    cp["exhausted"] = [t for t in cp.get("exhausted", [])
                       if not railway.is_open(t, now=now, path=railway_path)]
    # EN: adopt any newly added steps (resume keeps old results). / UA: додати нові кроки, старе лишити.
    for s in steps:
        if s not in cp["done"] and s not in cp["pending"]:
            cp["pending"].append(s)

    legs = 0
    while cp["pending"] and legs < max_legs:
        crew = next_crew(all_tracks, cp["exhausted"], k=k, now=now, railway_path=railway_path)
        if not crew:
            # EN: every group is exhausted — park the project, keep all results. / UA: усі групи вичерпані.
            cp["status"] = "waiting"
            save(cp, base)
            return cp
        cp["leg"] += 1
        legs += 1
        cp["status"] = "running"
        save(cp, base)
        # EN: this leg's train runs the remaining steps until its crew runs out. / UA: етап до вичерпання групи.
        for step in list(cp["pending"]):
            try:
                result = worker(step, crew)
            except QuotaExhausted:
                _retire(cp, crew, now, railway_path)
                break
            except Exception as e:
                if is_quota_error(e):
                    _retire(cp, crew, now, railway_path)
                    break
                # EN: a real (non-quota) failure stays pending for the next leg to retry. / UA: інша помилка — лишити.
                cp["done"].setdefault("_errors", {})[step] = str(e)[:200]
                save(cp, base)
                continue
            # EN: success — checkpoint immediately so the baton carries it forward. / UA: успіх — одразу в точку.
            cp["done"][step] = result
            if step in cp["pending"]:
                cp["pending"].remove(step)
            save(cp, base)

    cp["status"] = "done" if not cp["pending"] else cp["status"]
    save(cp, base)
    return cp


def _retire(cp: dict, crew, now, railway_path) -> None:
    """EN: put the spent crew's tracks on cooldown and mark them exhausted for this project.
       UA: колії вичерпаної групи — на кулдаун і в список вичерпаних цього проєкту."""
    for t in crew:
        railway.mark_exhausted(t, now=now, path=railway_path)
        if t not in cp["exhausted"]:
            cp["exhausted"].append(t)


def status_line(project: str, base: Path = RELAY_DIR) -> str:
    """EN: a one-line human summary for the dashboard. / UA: однорядковий підсумок для дашборда."""
    cp = load(project, base)
    if not cp:
        return f"Естафета «{project}»: ще не стартувала."
    done, pend = len(cp.get("done", {})), len(cp.get("pending", []))
    return (f"Естафета «{project}»: етап {cp.get('leg')}, зроблено {done}, лишилось {pend}, "
            f"стан {cp.get('status')}, вичерпано груп-колій {len(cp.get('exhausted', []))}.")


def main(argv=None) -> int:
    import sys
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "status" and len(argv) > 1:
        print(status_line(argv[1]))
    else:
        print("usage: relay status <project>")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
