"""Pisar bridge: a queue between DANTE and the "Писар" extension in the author's OWN Chrome (with his logins).
Міст Писаря: черга між Данте і розширенням «Писар» у ВЛАСНОМУ Chrome автора (з його входами).

EN: DANTE puts a prompt (enqueue) -> the extension takes it (next_task), opens a NEW chat in a background tab, sends
    the prompt marked «⟦від ДАНТЕ⟧», waits for the answer, returns it (put_result) with the chat URL. Every chat
    DANTE made is recorded; after `keep_days` the Cleaner asks the extension to ARCHIVE it (reversible; never delete).
    The extension never sees or types passwords: the author is already signed in.
UA: Данте ставить запит -> розширення бере його, відкриває НОВИЙ чат у фоновій вкладці, надсилає запит з клеймом
    «⟦від ДАНТЕ⟧», чекає відповідь і повертає її з адресою чату. Кожен чат Данте записується; через `keep_days`
    Прибиральник просить розширення його АРХІВУВАТИ (можна повернути; ніколи не видаляти). Паролів розширення не бачить.
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path
from dante.paths import ROOT

DIR = ROOT / "outbox" / "pisar"
TASKS = DIR / "tasks.json"
CHATS = DIR / "chats.json"
MARK = "⟦від ДАНТЕ⟧"
SITES = ("chatgpt", "gemini", "qwen", "deepseek", "mistral")
_LOCK = threading.Lock()


def _load(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def _save(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def enqueue(site: str, prompt: str) -> str:
    """EN: put a prompt for a site; returns task id. / UA: поставити запит для сайту; повертає id."""
    if site not in SITES:
        raise ValueError(f"unknown site {site}")
    tid = uuid.uuid4().hex[:12]
    with _LOCK:
        t = _load(TASKS, {})
        t[tid] = {"site": site, "prompt": prompt, "state": "new", "created": time.time()}
        _save(TASKS, t)
    return tid


def next_task(site: str) -> dict:
    """EN: for the extension — the oldest new task of this site (marked taken). / UA: для розширення — найстаріша задача."""
    with _LOCK:
        t = _load(TASKS, {})
        now = time.time()
        for tid, v in sorted(t.items(), key=lambda kv: kv[1]["created"]):
            stale = v["state"] == "taken" and now - v.get("taken", now) > 600     # EN: retry after 10 min
            if v["site"] == site and (v["state"] == "new" or stale):
                v["state"], v["taken"] = "taken", now
                _save(TASKS, t)
                return {"id": tid, "site": site, "prompt": f"{MARK} {v['prompt']}"}
    return {}


def put_result(tid: str, text: str, url: str = "", error: str = "") -> bool:
    with _LOCK:
        t = _load(TASKS, {})
        if tid not in t:
            return False
        t[tid].update({"state": "error" if error else "done", "answer": text, "url": url, "error": error,
                       "done": time.time()})
        _save(TASKS, t)
        if url:
            c = _load(CHATS, {})
            c.setdefault(url, {"site": t[tid]["site"], "created": time.time(), "archived": False})
            _save(CHATS, c)
    return True


def wait(tid: str, timeout: float = 300.0, poll: float = 2.0) -> dict:
    """EN: block until the extension answers (or timeout). / UA: чекати відповідь розширення (або таймаут)."""
    end = time.time() + timeout
    while time.time() < end:
        v = _load(TASKS, {}).get(tid, {})
        if v.get("state") in ("done", "error"):
            return v
        time.sleep(poll)
    return {"state": "timeout", "error": "розширення «Писар» не відповіло (відкритий Chrome з розширенням?)"}


def ask(site: str, prompt: str, timeout: float = 300.0) -> str:
    """EN: one call for the Railway/any role. / UA: один виклик для Залізниці чи будь-якої ролі."""
    v = wait(enqueue(site, prompt), timeout)
    if v.get("state") != "done":
        raise RuntimeError(v.get("error") or v.get("state"))
    return v.get("answer", "")


def due_for_cleanup(keep_days: float = 3.0) -> list[dict]:
    """EN: DANTE's chats older than keep_days, not archived yet. / UA: чати Данте, старші за keep_days, ще не в архіві."""
    c = _load(CHATS, {})
    lim = time.time() - keep_days * 86400
    return [{"url": u, "site": v["site"]} for u, v in c.items() if not v.get("archived") and v["created"] < lim]


def mark_archived(url: str, ok: bool = True, note: str = "") -> None:
    with _LOCK:
        c = _load(CHATS, {})
        if url in c:
            c[url]["archived"] = bool(ok)
            c[url]["cleanup_note"] = note
            c[url]["cleanup_at"] = time.time()
            _save(CHATS, c)


def stats() -> dict:
    t, c = _load(TASKS, {}), _load(CHATS, {})
    return {"tasks": len(t), "waiting": sum(1 for v in t.values() if v["state"] in ("new", "taken")),
            "done": sum(1 for v in t.values() if v["state"] == "done"),
            "chats": len(c), "archived": sum(1 for v in c.values() if v.get("archived")),
            "last_seen": _load(DIR / "ext-seen.json", {}).get("at", 0)}


def seen(sites: list[str]) -> None:
    """EN: the extension checked in. / UA: розширення вийшло на зв'язок."""
    _save(DIR / "ext-seen.json", {"at": time.time(), "sites": sites})
