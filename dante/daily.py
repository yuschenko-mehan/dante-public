"""Daily jobs for the pult: every *.json in C:\\DANTE\\daily is queued into the inbox ONCE per calendar day
(after `hour`, default 06:00). So the Publicist and the evidence collector are always on by default.
Щоденні завдання для пульту: кожен *.json із C:\\DANTE\\daily ставиться в чергу ОДИН раз на день (після 06:00).
Так Публіцист і збирач доказів працюють завжди за замовчуванням."""
import json, os, tempfile, time
from pathlib import Path


def _load(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save(p: Path, data: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent))
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def tick(daily_dir, inbox, state_path, now=None, say=print, hour=6) -> list:
    """Queue today's daily jobs; returns the new inbox file names. A job with "enabled": false is skipped;
    a broken template is reported once a day and skipped. / Поставити сьогоднішні щоденні завдання."""
    daily_dir, inbox, state_path = Path(daily_dir), Path(inbox), Path(state_path)
    now = time.time() if now is None else now
    lt = time.localtime(now)
    if lt.tm_hour < hour or not daily_dir.is_dir():
        return []
    day = time.strftime("%Y%m%d", lt)
    state = _load(state_path)
    queued = []
    for f in sorted(daily_dir.glob("*.json")):
        if state.get(f.stem) == day:
            continue
        state[f.stem] = day
        try:
            job = json.loads(f.read_text(encoding="utf-8"))
            if not isinstance(job, dict):
                raise ValueError("not an object")
        except Exception as e:
            say(f"daily: broken template {f.name}: {e} / зламаний шаблон")
            continue
        if job.get("enabled", True) is False:
            continue
        job.pop("enabled", None)
        inbox.mkdir(parents=True, exist_ok=True)
        name = f"d{day}-{f.stem}.json"
        (inbox / name).write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        queued.append(name)
        say(f"daily job queued / щоденне завдання: {name}")
    _save(state_path, state)
    return queued
