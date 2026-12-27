"""Secret-scan GATE for the public folder. Exit 1 on any likely key. / Ворота сканера ключів.
Claude, 2026-12-03. Fails closed: a single real hit aborts the whole push."""
import re, sys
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
PUB = ROOT / "public" / "dante-public"
PATTERNS = [
    r"sk-[A-Za-z0-9]{20,}", r"AIza[0-9A-Za-z_\-]{30,}",
    r"gh[pousr]_[A-Za-z0-9]{30,}", r"xox[baprs]-[A-Za-z0-9-]{10,}",
    r"AKIA[0-9A-Z]{16}", r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----",
    r"(?i)(?:api[_-]?key|secret|token|password)\s*[:=]\s*['\"][^'\"]{12,}['\"]",
]
RX = [re.compile(p) for p in PATTERNS]
ALLOW = re.compile(r"panel-token", re.I)  # public panel-token placeholder is not a secret
SKIP = {".png",".jpg",".jpeg",".ico",".gif",".pdf",".zip",".exe",".dll",".bin",".woff",".woff2",".ttf",".mp4",".mp3",".pyc"}
hits = scanned = 0
if not PUB.exists():
    print("public folder missing / публічної теки немає"); sys.exit(1)
for p in PUB.rglob("*"):
    if not p.is_file() or ".git" in p.parts or "__pycache__" in p.parts or p.suffix.lower() in SKIP:
        continue
    try:
        text = p.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        continue
    scanned += 1
    for r in RX:
        for m in r.finditer(text):
            s = m.group(0)
            if ALLOW.search(s):
                print(f"note (not secret?): {p.relative_to(PUB)} panel-token"); continue
            print(f"HIT: {p.relative_to(PUB)} :: {s[:30]}"); hits += 1
print(f"files scanned: {scanned} | hits: {hits}")
sys.exit(1 if hits else 0)
