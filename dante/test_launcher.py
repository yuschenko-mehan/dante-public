"""
test_launcher.py — launch-control logic without touching real processes.
test_launcher.py — логіка пульта запуску без реальних процесів.
"""
from dante import launcher


def test_ensure_keeps_alive_daemon(monkeypatch):
    # EN: a daemon already alive must NOT be respawned. / UA: живого демона не перезапускати.
    monkeypatch.setattr(launcher, "_alive", lambda pid: pid == 111)
    spawned = []
    monkeypatch.setattr(launcher, "_spawn", lambda argv: spawned.append(argv) or 999)
    reg = {"pult": {"pid": 111}}
    msg = launcher.ensure("pult", reg)
    assert "вже працює" in msg and spawned == [] and reg["pult"]["pid"] == 111


def test_ensure_restarts_dead_daemon(monkeypatch):
    # EN: a dead daemon with nothing running is killed (stale pid) then started fresh. / UA: мертвого — підняти.
    monkeypatch.setattr(launcher, "_alive", lambda pid: False)
    monkeypatch.setattr(launcher, "_find_by_cmd", lambda needle: None)  # EN: nothing to adopt / UA: нема що підхопити
    killed = []
    monkeypatch.setattr(launcher, "_kill", lambda pid: killed.append(pid) or True)
    monkeypatch.setattr(launcher, "_spawn", lambda argv: 777)
    reg = {"web": {"pid": 222}}
    msg = launcher.ensure("web", reg)
    assert 222 in killed            # EN: stale pid killed first / UA: старий pid вбито
    assert reg["web"]["pid"] == 777 and "запущено" in msg


def test_ensure_adopts_running_instance(monkeypatch):
    # EN: a daemon already running (but untracked) is ADOPTED, not doubled. / UA: наявного — підхопити, не дублювати.
    monkeypatch.setattr(launcher, "_alive", lambda pid: False)
    monkeypatch.setattr(launcher, "_find_by_cmd", lambda needle: 1234)
    spawned = []
    monkeypatch.setattr(launcher, "_spawn", lambda argv: spawned.append(argv) or 1)
    reg = {}
    msg = launcher.ensure("pult", reg)
    assert reg["pult"]["pid"] == 1234 and reg["pult"].get("adopted") and spawned == []
    assert "підхоплено" in msg


def test_reap_skips_our_web_kills_zombie(monkeypatch):
    # EN: reaper must spare the tracked web pid and kill a squatter. / UA: наш веб-pid не чіпати, зомбі вбити.
    monkeypatch.setattr(launcher, "WEB_PORTS", [48100, 48080])
    monkeypatch.setattr(launcher, "_listeners", lambda port: {48100: [333], 48080: [444]}.get(port, []))
    killed = []
    monkeypatch.setattr(launcher, "_kill", lambda pid: killed.append(pid) or True)
    reg = {"web": {"pid": 333}}
    stuck = launcher.reap_zombies(reg)
    assert killed == [444] and stuck == []   # EN: 333 (our web) spared, 444 killed / UA: наш збережено


def test_reap_reports_unkillable(monkeypatch):
    # EN: a zombie that won't die is reported as stuck (-> ticket). / UA: незнищенний -> у звіт -> квиток.
    monkeypatch.setattr(launcher, "WEB_PORTS", [48080])
    monkeypatch.setattr(launcher, "_listeners", lambda port: [12196] if port == 48080 else [])
    monkeypatch.setattr(launcher, "_kill", lambda pid: False)   # EN: access denied / UA: не вбити
    reg = {"web": {"pid": 333}}
    stuck = launcher.reap_zombies(reg)
    assert len(stuck) == 1 and "12196" in stuck[0]


if __name__ == "__main__":
    import sys
    # EN: tiny monkeypatch shim so this runs without pytest. / UA: мікро-shim, щоб бігло без pytest.
    class MP:
        def __init__(self): self.saved = []
        def setattr(self, obj, name, val):
            self.saved.append((obj, name, getattr(obj, name)))
            setattr(obj, name, val)
        def undo(self):
            for obj, name, val in reversed(self.saved):
                setattr(obj, name, val)
    fails = 0
    for nm, fn in sorted(globals().items()):
        if nm.startswith("test_") and callable(fn):
            mp = MP()
            try:
                fn(mp)
                print("PASS", nm)
            except AssertionError as e:
                fails += 1
                print("FAIL", nm, e)
            finally:
                mp.undo()
    print("DONE", "all green" if not fails else f"{fails} failed")
    sys.exit(1 if fails else 0)
