"""Diagnostics: why git commits fail in temp dirs on this PC / Діагностика: чому git не комітить у тимчасових теках."""
import subprocess, sys, tempfile, time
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
sys.path.insert(0, str(ROOT / "dante"))
from dante import gitutil as g

orig = subprocess.run
def logged(cmd, *a, **kw):
    t = time.time()
    r = orig(cmd, *a, **kw)
    if isinstance(cmd, list) and cmd and cmd[0] == "git":
        print(f"{' '.join(cmd)[:70]:70} rc={r.returncode} {time.time()-t:5.2f}s err={(r.stderr or '').strip()[:200]!r}")
    return r
subprocess.run = logged
g.subprocess.run = logged
with tempfile.TemporaryDirectory() as t:
    root = Path(t)
    (root / "calc.py").write_text("x = 1\n", encoding="utf-8")
    print("ensure_repo:", g.ensure_repo(root))
    (root / "calc.py").write_text("x = 2\n", encoding="utf-8")
    print("commit:", g.commit(root, "step 1"))
    print("history:", g.history(root))
