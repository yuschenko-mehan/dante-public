# -*- coding: utf-8 -*-
"""Knyaz-ant guard (every 15 min + at logon, runs ON BATTERY too).
Сторож Князя-мурахи (кожні 15 хв і при вході; працює й від батареї).

EN: 1) pult/web down -> start (pythonw; python.exe from the scheduler is denied on this laptop)
    2) battery saver: on battery -> 2 parallel jobs, no idle training, archant support paused (reason "battery");
       back on AC -> previous settings restored, support resumed only if WE paused it
    3) once a day: newer version on GitHub -> self-update via knyaz_update4.py (pure Python, with rollback)
UA: 1) пульт/веб упали -> підняти; 2) від батареї -> 2 паралельні завдання, без навчання, підтримку арханта
    призупинено (причина «battery»); від мережі -> як було, підтримку відновлено, лише якщо призупиняли ми;
    3) раз на добу: на GitHub новіша версія -> самооновлення knyaz_update4.py (з відкатом)."""
import ctypes, json, os, re, subprocess, sys, time, urllib.request
# EN: Dante root (today C:\DANTE): DANTE_ROOT, or the folder of this script if it sits next to
#     <root>\dante, or the folder above the repo. UA: корінь Данте: DANTE_ROOT, або тека цього скрипта,
#     якщо він лежить поруч із <root>\dante, або тека над репозиторієм. Див. dante/paths.py.
def _dante_root():
    import os as _o
    from pathlib import Path as _P
    v = (_o.environ.get("DANTE_ROOT") or "").strip().strip('"')
    if v:
        return _P(v)
    here = _P(__file__).resolve().parent
    return here if (here / "dante" / "dante" / "__init__.py").is_file() else here.parent


ROOT = _dante_root()

PKG = str(ROOT / 'dante')
OUT = str(ROOT / 'outbox')
IDLE = PKG + r'\idle.json'
IDLE_AC = PKG + r'\idle-ac.json'
STATE = OUT + r'\knyaz-guard-state.json'
os.environ['PYTHONPATH'] = PKG
sys.path.insert(0, PKG)
notes = []


def log(m):
    notes.append(m)


def pult_ok():
    try:
        hb = open(OUT + r'\pult.heartbeat', encoding='utf-8', errors='ignore').read().strip()
        return (time.time() - time.mktime(time.strptime(hb, '%Y-%m-%d %H:%M:%S'))) < 200
    except Exception:
        return False


def web_ok():
    try:
        return urllib.request.urlopen('http://127.0.0.1:48100/api/status', timeout=5).status == 200
    except Exception:
        return False


def on_battery():
    class S(ctypes.Structure):
        _fields_ = [('ACLineStatus', ctypes.c_byte), ('BatteryFlag', ctypes.c_byte), ('BatteryLifePercent', ctypes.c_byte),
                    ('SystemStatusFlag', ctypes.c_byte), ('BatteryLifeTime', ctypes.c_ulong), ('BatteryFullLifeTime', ctypes.c_ulong)]
    s = S()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
        return False, -1
    return s.ACLineStatus == 0, s.BatteryLifePercent & 0xFF


def jload(p, d):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return d


def jsave(p, o):
    json.dump(o, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def cycle():
    global notes
    notes = []
    st = jload(STATE, {})
    # 1) self-heal
    if not pult_ok():
        subprocess.Popen('start "" pythonw -m dante.pult', shell=True, cwd=PKG); log('pult started')
    if not web_ok():
        subprocess.Popen('start "" pythonw -m dante web', shell=True, cwd=PKG); log('web started')
    # 2) battery saver
    bat, pct = on_battery()
    try:
        from dante import archant
    except Exception:
        archant = None
    if bat and not st.get('battery'):
        cur = jload(IDLE, {})
        if cur:
            jsave(IDLE_AC, cur)
        jsave(IDLE, {**cur, 'enabled': False, 'busy_parallel': 2, 'train_every_minutes': 1440})
        if archant and not archant.paused():
            archant.set_paused(True, reason='battery')
            st['paused_by_guard'] = True
        st['battery'] = True
        log(f'battery {pct}% -> saver ON (2 jobs, no training, archant support paused)')
    elif not bat and st.get('battery'):
        ac = jload(IDLE_AC, None)
        if ac:
            jsave(IDLE, ac)
        if archant and st.get('paused_by_guard'):
            archant.set_paused(False, reason='ac power')
        st['battery'] = False
        st['paused_by_guard'] = False
        log('AC power -> saver OFF, settings restored')
    # 3) daily self-update from GitHub
    if time.time() - st.get('upd_check', 0) > 86400 and not (bat and 0 <= pct < 30):
        st['upd_check'] = time.time()
        try:
            raw = urllib.request.urlopen('https://raw.githubusercontent.com/yuschenko-mehan/dante-public/main/dante/__init__.py',
                                         timeout=30).read().decode('utf-8')
            new = re.search(r'__version__ = "([^"]+)"', raw).group(1)
            cur = re.search(r'__version__ = "([^"]+)"', open(PKG + r'\dante\__init__.py', encoding='utf-8').read()).group(1)
            if tuple(map(int, new.split('.'))) > tuple(map(int, cur.split('.'))):
                # EN: the installer may not have put the updater next to the guard -> use the repo copy.
                # UA: інсталятор міг не покласти оновлювач поруч зі сторожем -> беремо копію з репозиторію.
                upd = str(ROOT / 'knyaz_update4.py')
                if not os.path.isfile(upd):
                    upd = PKG + r'\knyaz_update4.py'
                subprocess.Popen(f'start "" pythonw "{upd}"', shell=True, cwd=str(ROOT))
                log(f'update {cur} -> {new} started')
            else:
                log(f'version {cur} is current')
        except Exception as e:
            log(f'update check failed: {type(e).__name__}')
    jsave(STATE, st)
    try:
        open(OUT + r'\knyaz-guard.log', 'a', encoding='utf-8').write(
            time.strftime('%Y-%m-%d %H:%M') + ' ' + ('; '.join(notes) if notes else 'ok') + '\n')
        os.makedirs(OUT + r'\activity', exist_ok=True)
        open(OUT + r'\activity\keepalive.txt', 'w', encoding='utf-8').write(
            ('від батареї %d%% — ощадний режим' % pct if bat else 'від мережі') + ('; ' + '; '.join(notes) if notes else ''))
    except Exception:
        pass


LOCK = OUT + r'\knyaz-guard.pid'


def _alive(pid):
    try:
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(h)
        return code.value == 259                                        # STILL_ACTIVE
    except Exception:
        return False


if __name__ == '__main__':
    # EN: resident mode (default): one instance, a cycle every 15 min — works on battery, no Task Scheduler needed
    #     (the scheduler on this laptop refuses battery runs and our task can't be re-registered: Access denied).
    # UA: постійний режим (типово): один екземпляр, цикл кожні 15 хв — працює від батареї без планувальника.
    if '--once' in sys.argv:
        cycle()
        sys.exit(0)
    try:
        old = int(open(LOCK).read().strip())
        if old != os.getpid() and _alive(old):
            sys.exit(0)
    except Exception:
        pass
    open(LOCK, 'w').write(str(os.getpid()))
    while True:
        try:
            cycle()
        except Exception as e:
            try:
                open(OUT + r'\knyaz-guard.log', 'a', encoding='utf-8').write(time.strftime('%Y-%m-%d %H:%M') + f' cycle error {e!r}\n')
            except Exception:
                pass
        time.sleep(900)
