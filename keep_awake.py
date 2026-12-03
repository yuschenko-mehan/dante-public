"""Keep the PC awake while DANTE works (no settings are changed).
Не давати ПК засинати, поки працює Данте (налаштування Windows не змінюються).

It asks Windows "system required" like a video player does; when this program ends,
normal sleep comes back by itself. The monitor may still switch off — that is fine.
Просить Windows «система потрібна», як відеоплеєр; коли програма завершиться,
звичайний сон повертається сам. Монітор може гаснути — це нормально.

    pythonw keep_awake.py --until 2026-11-20T08:00
Stop early / зупинити раніше: create the file C:\\DANTE\\stop-awake.txt
"""
import argparse
import ctypes
import datetime as dt
import time
from pathlib import Path

ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
BASE = Path(__file__).resolve().parents[1]          # C:\DANTE
LOG = BASE / "outbox" / "keep-awake.log"
STOP = BASE / "stop-awake.txt"


def log(msg: str) -> None:
    # One line per event / Один рядок на подію
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now():%Y-%m-%dT%H:%M:%S}  {msg}\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--until", required=True, help="local time, e.g. 2026-11-20T08:00")
    end = dt.datetime.fromisoformat(ap.parse_args().until)
    STOP.unlink(missing_ok=True)
    k32 = ctypes.windll.kernel32
    log(f"awake ON until {end:%Y-%m-%d %H:%M} / не засинати до {end:%H:%M}")
    try:
        while dt.datetime.now() < end and not STOP.exists():
            k32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)  # renew / поновити
            time.sleep(60)
    finally:
        k32.SetThreadExecutionState(ES_CONTINUOUS)  # normal sleep again / знову звичайний сон
        log("awake OFF / звичайний режим сну")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
