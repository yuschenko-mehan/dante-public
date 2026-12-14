"""Knyaz-ant self-heal guard: keeps the pult and the web panel alive on a node (laptop).
Сторож Князя-мурахи: тримає живими пульт і веб-панель на вузлі (ноуті).

EN: run by the scheduled task DANTE-Knyaz-guard every 15 min and at logon, via pythonw (no windows;
    some laptops forbid python.exe from Task Scheduler with 0x80070005, pythonw works).
UA: запускає завдання DANTE-Knyaz-guard кожні 15 хв і при вході, через pythonw (без вікон;
    на деяких ноутах python.exe з планувальника заборонений 0x80070005, а pythonw працює).
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BASE = Path(r"C:\DANTE")
PKG = BASE / "dante"
OUT = BASE / "outbox"
LOG = OUT / "knyaz-guard.log"
WEB = "http://127.0.0.1:48100/api/status"


def log(msg: str) -> None:
    try:
        OUT.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    except Exception:
        pass


def pythonw() -> str:
    # EN: pythonw next to the running interpreter, else plain name. / UA: pythonw поруч із поточним python.
    p = Path(sys.executable).with_name("pythonw.exe")
    return str(p) if p.exists() else "pythonw"


def start(args: list[str]) -> None:
    env = dict(os.environ, PYTHONPATH=str(PKG), PYTHONIOENCODING="utf-8")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    subprocess.Popen([pythonw(), *args], cwd=str(PKG), env=env, creationflags=flags,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)


def pult_alive() -> bool:
    hb = OUT / "pult.heartbeat"
    try:
        return time.time() - hb.stat().st_mtime < 200
    except OSError:
        return False


def web_alive() -> bool:
    try:
        urllib.request.urlopen(WEB, timeout=5).read(64)
        return True
    except Exception:
        return False


def main() -> int:
    if not pult_alive():
        log("pult down -> start / пульт впав -> піднімаю")
        start(["-m", "dante.pult"])
    if not web_alive():
        log("web down -> start / веб впав -> піднімаю")
        start(["-m", "dante", "web"])
    else:
        log("ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
