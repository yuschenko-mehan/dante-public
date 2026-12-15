"""
webform.py — DANTE's single friendly web dashboard (Win11): chat + status + reports + file drop.
webform.py — єдиний дружній веб-дашборд Данте (Win11): чат + стан + звіти + закидання файлів.
"""
from __future__ import annotations

import base64
import json
import re
import time
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST = "127.0.0.1"
PORTS = [48100, 48101, 48102, 48103, 48104, 48105, 48106, 48107, 48108, 48109]
D = Path(r"C:\DANTE")
INBOX, OUTBOX, FIXES = D / "inbox", D / "outbox", D / "master" / "fixes"
UPLOAD_DIR = INBOX / "files"
REPO_URL = "https://github.com/yuschenko-mehan/dante-public"
MAX_UPLOAD = 12 * 1024 * 1024

def _read(p: Path, limit: int = 4000) -> str:
    try: return p.read_text(encoding="utf-8", errors="replace")[-limit:]
    except Exception: return ""

def _first(paths, limit=4000) -> str:
    for p in paths:
        t = _read(p, limit)
        if t.strip(): return t
    return ""

def _count(folder: Path, suffix: str) -> int:
    try: return sum(1 for _ in folder.glob(f"*{suffix}"))
    except Exception: return 0

def _age(path: Path) -> str:
    try: secs = time.time() - path.stat().st_mtime
    except Exception: return "—"
    if secs < 90: return f"{int(secs)} с тому"
    if secs < 5400: return f"{int(secs // 60)} хв тому"
    return f"{int(secs // 3600)} год тому"

def _archant_paused() -> bool:
    try:
        from dante import archant
        return archant.paused()
    except Exception: return False

def status_data() -> dict:
    hb = OUTBOX / "pult.heartbeat"
    try: alive = (time.time() - hb.stat().st_mtime) < 180
    except Exception: alive = False
    tr = sorted(OUTBOX.glob("zz-train-*.txt"), key=lambda x: x.stat().st_mtime) if OUTBOX.exists() else []
    activity = {
        "Навчання": _age(tr[-1]) if tr else "—",
        "Публіцист": _age(OUTBOX / "publicist-report.md") if (OUTBOX / "publicist-report.md").exists() else "—",
        "Комендант": _age(OUTBOX / "commandant-report.md") if (OUTBOX / "commandant-report.md").exists() else "—",
        "Майстер": _age(FIXES.parent / "seen.json") if (FIXES.parent / "seen.json").exists() else "—",
        "Keepalive": _age(OUTBOX / "keepalive.log") if (OUTBOX / "keepalive.log").exists() else "—",
    }
    return {
        "engine": "живий" if alive else "мовчить",
        "net": (_read(OUTBOX / "net.status", 40).strip() or "?"),
        "queued": _count(INBOX, ".json"),
        "running": _count(OUTBOX, ".running"),
        "tickets_open": _count(FIXES, ".md"),
        "tickets_closed": _count(FIXES / "closed", ".md"),
        "released": (OUTBOX / "release-published.flag").exists(),
        "heartbeat": _age(hb),
        "activity": activity,
        "archant_paused": _archant_paused(),
        "is_archant": (D / "is-archant.flag").exists(),
    }

def _age_s(p) -> float | None:
    try: return time.time() - Path(p).stat().st_mtime
    except Exception: return None

def _fmt_age(sec) -> str:
    if sec is None: return ""
    sec = int(sec)
    if sec < 90: return f"{sec} с тому"
    if sec < 5400: return f"{sec // 60} хв тому"
    if sec < 172800: return f"{sec // 3600} год тому"
    return f"{sec // 86400} дн тому"

ACT = OUTBOX / "activity"

def report_activity(key: str, text: str) -> None:
    try:
        ACT.mkdir(parents=True, exist_ok=True)
        (ACT / f"{key}.txt").write_text(text[:200], encoding="utf-8")
    except Exception: pass

def _scan_files() -> list[tuple[str, str, float]]:
    import os
    files = []
    for base in (OUTBOX, ACT, D / "evidence", D / "master", D / "dante", D / "projects"):
        try:
            if base.exists():
                with os.scandir(base) as it:
                    for e in it:
                        if e.is_file(): files.append((e.name.lower(), base.name.lower(), e.stat().st_mtime))
        except Exception: pass
    return files

def monitors_data() -> dict:
    files = _scan_files()
    hb = _age_s(OUTBOX / "pult.heartbeat")
    rows = []
    try:
        pend = len(list(INBOX.glob("*.json"))) if INBOX.exists() else 0
        runn = len(list(OUTBOX.glob("*.running"))) if OUTBOX.exists() else 0
        pdoing = f"виконує {runn}, у черзі {pend}" if (runn or pend) else "очікує задач"
    except Exception: pdoing = ""
    rows.append({"key": "pult", "name": "Пульт (черга задач)", "running": (hb is not None and hb < 200), "doing": pdoing, "age": _fmt_age(hb)})
    return {"rows": rows}
