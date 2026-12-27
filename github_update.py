"""GitHub update with a secret-scan GATE: refresh public folder -> scan -> push ONLY if clean.
Оновлення GitHub з ВОРОТАМИ сканера ключів. Claude, 2026-12-03. Ключі ніколи не заливаються."""
import subprocess, sys, time
from pathlib import Path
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
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
D = ROOT; SRC = D / "dante"; PUB = D / "public" / "dante-public"
def run(cmd, timeout=1800, cwd=SRC):
    r = subprocess.run(cmd, shell=True, cwd=str(cwd), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        print(f"$ {cmd[:110]}\n{(r.stdout + r.stderr)[-1000:]}\n-> exit {r.returncode}")
    except Exception:
        print("-> exit", r.returncode)
    return r.returncode
def main():
    PUB.mkdir(parents=True, exist_ok=True)
    # 1) refresh public from source, NEVER copying secrets / оновити публічну теку, без ключів
    run(f'robocopy "{SRC}" "{PUB}" /MIR /NFL /NDL /NJH /NJS /NP '
        '/XD .git .dante audit __pycache__ target node_modules .venv venv fonts '
        '/XF keys.txt .env *.key *.pem panel-token.txt load.json *.log', 900, cwd=D)
    # robocopy 0-7 = ok; we do not gate on it
    # drop compiled caches so the public repo stays clean / прибрати кеші
    import shutil
    for pc in PUB.rglob("__pycache__"):
        shutil.rmtree(pc, ignore_errors=True)
    # 2) GATE / ворота
    if run(f'python "{Path(__file__).with_name("scan_all.py")}"', 300, cwd=D) != 0:
        print("ABORTED: secret scan / ЗУПИНЕНО — не заливаю"); return 1
    # 3) publish only if clean / заливка лише якщо чисто
    msg = f"DANTE {time.strftime('%Y-%m-%d %H:%M')}: самолiкування, посилений критик, 75% / self-heal, stronger critic"
    ok = run(f'python -m dante publish --project "{PUB}" --public --task "{msg}"', 1800) == 0
    print("GitHub updated" if ok else "publish failed")
    return 0 if ok else 1
sys.exit(main())
