"""Diagnostics: why git commits fail in temp dirs on this PC / Діагностика: чому git не комітить у тимчасових теках."""
import subprocess, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, r"C:\DANTE\dante")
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
