"""
launcher.py — the single, Master-governed launch control for DANTE. One source of truth for what runs.
launcher.py — єдиний, керований Майстром, пульт запуску ДАНТЕ. Одна правда про те, що працює.

Why it exists / Навіщо:
  EN: starting services ad-hoc (many Start-Process calls) left orphan + zombie pythonw processes that
      held ports with STALE code and resisted a normal kill — so the live web served old code. This
      launcher keeps a PID registry (outbox\\procs.json): before starting a daemon it kills the PID it
      started last time (by PID, with taskkill /F — reliable), so no stale copy survives and no orphans
      pile up. It also REAPS zombies holding DANTE ports and hands any truly stuck one to Майстер as a
      ticket (and to the author), instead of silently hopping to another port.
  UA: запуск «як вийде» лишав осиротілі й залиплі pythonw, що тримали порти зі СТАРИМ кодом і не
      вбивались — тому живий веб роздавав старе. Цей запускач веде реєстр PID (outbox\\procs.json): перед
      стартом демона вбиває свій же попередній PID (через taskkill /F — надійно), тож стара копія не
      виживає й сироти не копляться. Також ПРИБИРАЄ зомбі на портах ДАНТЕ, а справді залиплого передає
      Майстру квитком (і авторові), замість мовчки стрибати на інший порт.

Safety / Безпека: kills only processes it started (by tracked PID) or zombies squatting DANTE's own
  ports; never touches money/keys/email; honours the Archant pause (heavy passes idle on battery).
Fully defensive: never raises to the caller. / Повністю захищено: не кидає винятків нагору.
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from dante.paths import ROOT

D = ROOT
PKG = D / "dante"
OUT = D / "outbox"
REG = OUT / "procs.json"                 # EN: PID registry / UA: реєстр PID
PLOGS = OUT / "proc-logs"
HEALTH = OUT / "launch-health.md"

# EN: long-lived services — kept alive. / UA: довгоживучі служби — тримаємо живими.
DAEMONS = {
    "pult":     ["-m", "dante.pult"],
    "watchdog": ["-m", "dante.watchdog"],
    "web":      ["-m", "dante", "web"],
}
# EN: one-shot passes — run once per tick (fresh), skipped while paused. / UA: разові проходи за тік.
PASSES = {
    "master":  ["-m", "dante.master"],
    "brigade": ["-m", "dante.brigade_close"],
    "testers": ["-m", "dante.testers", "light"],
}
# EN: ports DANTE's web has ever used — scanned for zombies. / UA: порти веба — скануємо на зомбі.
WEB_PORTS = [47951] + list(range(48080, 48105))

# Windows: start detached so the child outlives this job. / Windows: старт відчеплено.
_DETACHED = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP


# ─────────────────────────── registry / реєстр ───────────────────────────

def _load() -> dict:
    try:
        return json.loads(REG.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save(reg: dict) -> None:
    try:
        OUT.mkdir(parents=True, exist_ok=True)
        REG.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


# ─────────────────────────── windows process helpers / помічники процесів ───────────────────────────

def _alive(pid) -> bool:
    if not pid:
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {int(pid)}", "/NH"],
                             capture_output=True, text=True, timeout=15).stdout
        return str(int(pid)) in out and "No tasks" not in out
    except Exception:
        return False


def _kill(pid) -> bool:
    """EN: hard kill by PID (taskkill /F is more reliable than Stop-Process). / UA: жорстке вбивство за PID."""
    if not pid:
        return True
    try:
        subprocess.run(["taskkill", "/F", "/PID", str(int(pid))], capture_output=True, text=True, timeout=15)
    except Exception:
        pass
    time.sleep(0.4)
    return not _alive(pid)


def _find_by_cmd(needle: str) -> int | None:
    """EN: PID of a running python whose command line contains needle (to ADOPT it, not double it).
       UA: PID живого python, у чиєму командному рядку є needle (щоб ПІДХОПИТИ, а не дублювати)."""
    try:
        out = subprocess.run(["wmic", "process", "where", "name like '%python%'",
                              "get", "ProcessId,CommandLine", "/format:csv"],
                             capture_output=True, text=True, timeout=20).stdout
        for line in out.splitlines():
            if needle in line:
                parts = line.strip().split(",")
                pid = next((int(p) for p in parts if p.strip().isdigit()), None)
                if pid:
                    return pid
    except Exception:
        pass
    return None


def _listeners(port: int) -> list[int]:
    """EN: PIDs listening on a TCP port (via netstat). / UA: PID, що слухають порт."""
    pids: list[int] = []
    try:
        out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, timeout=20).stdout
        for line in out.splitlines():
            if f":{port} " in line and "LISTENING" in line:
                parts = line.split()
                if parts and parts[-1].isdigit():
                    pids.append(int(parts[-1]))
    except Exception:
        pass
    return sorted(set(pids))


def _spawn(argv: list[str]) -> int | None:
    """EN: start `pythonw argv...` detached, logging to its own file. / UA: старт відчеплено з логом."""
    try:
        PLOGS.mkdir(parents=True, exist_ok=True)
        name = argv[-1] if argv[-1] not in ("web", "light") else argv[1].split(".")[-1]
        logf = open(PLOGS / f"{name}.log", "a", encoding="utf-8", errors="replace")
        p = subprocess.Popen(["pythonw", *argv], cwd=str(PKG), stdout=logf, stderr=logf,
                             creationflags=_DETACHED, close_fds=True)
        return p.pid
    except Exception:
        return None


# ─────────────────────────── daemon control / керування демонами ───────────────────────────

def ensure(service: str, reg: dict) -> str:
    """EN: keep a daemon alive; kill the stale tracked PID before starting fresh. / UA: тримати демона."""
    argv = DAEMONS[service]
    cur = reg.get(service, {}).get("pid")
    if _alive(cur):
        return f"{service}: вже працює (pid {cur})"
    # EN: not tracked-alive — ADOPT an already-running instance instead of starting a second one.
    # UA: не живий за реєстром — ПІДХОПИТИ вже запущену копію замість запуску другої.
    needle = {"pult": "dante.pult", "watchdog": "dante.watchdog", "web": "dante web"}[service]
    found = _find_by_cmd(needle)
    if found:
        reg[service] = {"pid": found, "started": time.strftime("%Y-%m-%d %H:%M:%S"), "argv": argv, "adopted": True}
        return f"{service}: підхоплено наявний (pid {found})"
    # EN: nothing running — clear any stale tracked pid, then start fresh. / UA: нічого немає — старт.
    if cur:
        _kill(cur)
    pid = _spawn(argv)
    reg[service] = {"pid": pid, "started": time.strftime("%Y-%m-%d %H:%M:%S"), "argv": argv}
    return f"{service}: запущено (pid {pid})" if pid else f"{service}: НЕ запустився"


def restart(service: str) -> str:
    """EN: force a clean restart (used after a code deploy). / UA: чистий перезапуск (після деплою коду)."""
    reg = _load()
    if service in reg and reg[service].get("pid"):
        _kill(reg[service]["pid"])
    # EN: also kill any other instance of this daemon by command line / UA: добити інші копії за cmdline
    if service == "web":
        _kill_web_others(keep_pid=None)
    reg.pop(service, None)
    msg = ensure(service, reg)
    _save(reg)
    return msg


def _kill_web_others(keep_pid) -> None:
    # EN: kill healthy 'dante web' pythons other than keep_pid (zombies w/ empty cmdline handled by reap).
    try:
        out = subprocess.run(["wmic", "process", "where",
                              "name like '%python%'", "get", "ProcessId,CommandLine", "/format:csv"],
                             capture_output=True, text=True, timeout=20).stdout
        for line in out.splitlines():
            if "dante web" in line:
                parts = line.strip().split(",")
                pid = next((int(p) for p in parts if p.strip().isdigit()), None)
                if pid and pid != keep_pid:
                    _kill(pid)
    except Exception:
        pass


# ─────────────────────────── zombie reaping / прибирання зомбі ───────────────────────────

def _healthy(port: int) -> bool:
    try:
        import urllib.request
        return urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status", timeout=4).status == 200
    except Exception:
        return False


def reap_zombies(reg: dict) -> list[str]:
    """EN: kill processes squatting DANTE web ports that are NOT the tracked web pid; report stuck ones.
       UA: вбити процеси на портах веба, що НЕ є нашим веб-pid; залиплих — у звіт."""
    web_pid = reg.get("web", {}).get("pid")
    stuck: list[str] = []
    for port in WEB_PORTS:
        pids = _listeners(port)
        if pids and _healthy(port):
            # EN: a port that answers /api/status is a LIVE web (maybe started by a restart script, not by us) —
            #     never kill it. Before: such a web was "reaped" every 15 min and ticketed as a zombie.
            # UA: порт, що відповідає /api/status, — ЖИВИЙ веб (можливо, запущений скриптом) — не чіпати.
            #     Раніше такий веб «прибирали» кожні 15 хв і слали квиток «зомбі».
            continue
        for pid in pids:
            if pid == web_pid:
                continue  # EN: our live web / UA: наш живий веб
            if not _kill(pid):
                stuck.append(f"port {port} pid {pid} — не вбивається (залиплий; потрібне перезавантаження ПК)")
    return stuck


# ─────────────────────────── tick / тік ───────────────────────────

def _paused() -> bool:
    try:
        from dante import archant
        return archant.paused()
    except Exception:
        return False


def tick() -> dict:
    """EN: one supervision cycle — reap, keep daemons, run passes (unless paused), report + ticket.
       UA: один цикл нагляду — прибрати, тримати демонів, пустити проходи (крім паузи), звіт + квиток."""
    reg = _load()
    lines: list[str] = []
    stuck = reap_zombies(reg)
    for svc in DAEMONS:
        lines.append(ensure(svc, reg))
    paused = _paused()
    if paused:
        # EN: withhold resources — do not run heavy passes. / UA: притримати ресурси — без важких проходів.
        lines.append("архант: ПАУЗА — важкі проходи пропущено / paused")
    else:
        for svc, argv in PASSES.items():
            pid = _spawn(argv)
            lines.append(f"{svc}: пуск (pid {pid})" if pid else f"{svc}: НЕ пустився")
    _save(reg)

    # EN: hand stuck zombies to Майстер as a ticket + surface to the author. / UA: залиплих — Майстру квитком.
    # EN: ticket a stuck zombie ONCE (not every 15 min). / UA: квиток на залиплого — ОДИН раз, не щочверть години.
    reported = set(reg.get("zombies_reported", []))
    fresh = [z for z in stuck if z not in reported]
    reg["zombies_reported"] = sorted(reported | set(stuck))[-50:]
    _save(reg)
    if fresh:
        try:
            from dante import master
            master.submit_fix("launcher:zombie", "launcher",
                              "Залиплі процеси тримають порти веба й не вбиваються:\n- " + "\n- ".join(fresh) +
                              "\n\nПричина зазвичай: pythonw із порожнім commandline у непереривному стані. "
                              "Виправлення: 1) launcher тепер вбиває свій PID перед новим стартом; "
                              "2) якщо лишилось — перезавантажити ПК, щоб звільнити порт.")
        except Exception:
            pass

    report = [f"# Пульт запуску / Launch control — {time.strftime('%Y-%m-%d %H:%M')}", ""]
    report.append(f"**Архант:** {'ПАУЗА (економія батареї)' if paused else 'підтримка увімкнена'}")
    report.append("")
    report.append("## Служби / services")
    report += [f"- {ln}" for ln in lines]
    if stuck:
        report.append("")
        report.append("## ⚠️ Залиплі (передано Майстру) / stuck (ticketed)")
        report += [f"- {s}" for s in stuck]
    try:
        HEALTH.write_text("\n".join(report) + "\n", encoding="utf-8")
    except Exception:
        pass
    print(f"launcher: демонів {len(DAEMONS)}, зомбі прибрано/залишилось {len(stuck)}, "
          f"проходи {'пропущено (пауза)' if paused else 'пущено'}")
    return {"stuck": stuck, "paused": paused, "lines": lines}


def main(argv=None) -> int:
    import sys
    argv = sys.argv[1:] if argv is None else argv
    cmd = argv[0] if argv else "tick"
    if cmd == "tick":
        tick()
    elif cmd == "restart" and len(argv) > 1:
        print(restart(argv[1]))
    elif cmd == "stop" and len(argv) > 1:
        reg = _load()
        ok = _kill(reg.get(argv[1], {}).get("pid"))
        reg.pop(argv[1], None); _save(reg)
        print(f"{argv[1]}: {'зупинено' if ok else 'не зупинено'}")
    elif cmd == "status":
        reg = _load()
        for svc, info in reg.items():
            print(f"{svc}: pid {info.get('pid')} alive={_alive(info.get('pid'))} since {info.get('started')}")
    else:
        print("usage: launcher [tick|restart <svc>|stop <svc>|status]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
