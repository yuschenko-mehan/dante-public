"""
archant.py — one ON/OFF switch for a node's support of the Archant (central orchestrator).
archant.py — один вимикач підтримки Арханта (центрального оркестратора) для вузла.

EN: When a node (Князь on a laptop, a phone, any ant) is PAUSED, it stops giving its resources to the
    Archant: the keepalive layer then does not start the heavy background workers (Майстер, бригади,
    автоскейл) and stops the running ones, so the battery stops draining. The pult and the web form stay
    up, so the human can still use DANTE directly and flip the switch back on. The state is a single flag
    file, so every part (web button, launchers, ants) reads the same truth.
UA: Коли вузол (Князь на ноуті, смартфон, будь-яка мураха) на ПАУЗІ — він припиняє віддавати ресурси
    Арханту: шар keepalive не запускає важкі фонові процеси (Майстер, бригади, автоскейл) і зупиняє вже
    запущені, тож батарея не сідає. Пульт і веб-форма лишаються, щоб людина могла користуватись Данте й
    повернути вимикач. Стан — один файл-прапорець, тож усі частини (кнопка в вебі, запускачі, мурахи)
    читають одну правду.

Safety / Безпека: pausing never touches money, keys, email or files — it only idles this node's own
    background compute. Resuming only re-enables what keepalive already manages.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from dante.paths import ROOT

D = ROOT
FLAG = D / "outbox" / "archant-paused.flag"   # EN: present = paused / UA: є файл = пауза


def paused() -> bool:
    """EN: is this node currently withholding support? / UA: чи вузол зараз на паузі?"""
    return FLAG.exists()


def pause(reason: str = "") -> dict:
    """EN: stop giving resources to the Archant. / UA: припинити віддавати ресурси Арханту."""
    try:
        FLAG.parent.mkdir(parents=True, exist_ok=True)
        FLAG.write_text(json.dumps({"since": time.strftime("%Y-%m-%d %H:%M:%S"),
                                    "reason": reason or "ручна пауза / manual"}, ensure_ascii=False),
                        encoding="utf-8")
    except Exception:
        pass
    return status()


def resume() -> dict:
    """EN: resume giving resources. / UA: відновити віддачу ресурсів."""
    try:
        FLAG.unlink()
    except FileNotFoundError:
        pass
    except Exception:
        pass
    return status()


def set_paused(on: bool, reason: str = "") -> dict:
    return pause(reason) if on else resume()


def status() -> dict:
    info = {"paused": paused(), "since": None, "reason": None}
    if info["paused"]:
        try:
            d = json.loads(FLAG.read_text(encoding="utf-8"))
            info["since"] = d.get("since")
            info["reason"] = d.get("reason")
        except Exception:
            pass
    return info


def main(argv=None) -> int:
    import sys
    argv = sys.argv[1:] if argv is None else argv
    cmd = argv[0] if argv else "status"
    if cmd == "pause":
        print(pause(" ".join(argv[1:])))
    elif cmd == "resume":
        print(resume())
    else:
        print(status())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
