"""Restart the hidden DANTE pult on its newest code (run as a pult job).
Перезапустити прихований пульт Данте на новій версії (як завдання пульта).

Python from the Microsoft Store closes child processes together with their parent, so the helper is started
by Windows Explorer (explorer.exe), which keeps it alive. / Python із Microsoft Store закриває дочірні процеси
разом із батьківським, тому помічника запускає Провідник (explorer.exe) — так він живе окремо.
"""
import argparse
import shutil
import subprocess
from pathlib import Path

BASE = Path(r"C:\DANTE")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    stem = ap.parse_args().job
    inbox, outbox = BASE / "inbox", BASE / "outbox"
    (inbox / "done").mkdir(parents=True, exist_ok=True)
    job = inbox / f"{stem}.json"
    if job.exists():
        shutil.move(str(job), str(inbox / "done" / job.name))   # never run twice / не виконати двічі
    (outbox / f"{stem}.running").unlink(missing_ok=True)
    # wait until no other job runs (a restart would stop them) / чекати, доки інші завдання завершаться
    import time
    pause = outbox / "pause-dispatch"        # dispatcher queues nothing while we wait / диспетчер чекає
    pause.write_text(stem, encoding="utf-8")
    end = time.time() + 3600
    while time.time() < end and any(p.stem != stem for p in outbox.glob("*.running")):
        time.sleep(10)
    (outbox / f"{stem}.txt").write_text("EXIT 0\nrestart started via explorer / перезапуск розпочато\n", encoding="utf-8")
    pause.unlink(missing_ok=True)            # new pult may fill the queue again / новий пульт знову наповнює
    subprocess.run(["explorer.exe", str(BASE / "dante" / "restart-helper.cmd")])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
