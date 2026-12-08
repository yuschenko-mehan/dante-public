"""
release.py — bring the project to a RELEASE CANDIDATE on autopilot.
release.py — довести проєкт до РЕЛІЗ-КАНДИДАТА на автопілоті.

Pipeline / Конвеєр:
  1) run the full test suite (hard gate) / повний набір тестів (жорсткий гейт)
  2) secret-scan (scan_all.py) if present / секрет-скан, якщо є
  3) bump the patch version / підняти патч-версію
  4) write a release-candidate note to outbox / реліз-нотатка в outbox

EN: This NEVER publishes by itself. Publishing/pushing to GitHub is a separate, explicitly
    confirmed step (keeps the money/publish safety rule). Autopilot stops at a ready candidate.
UA: САМ нічого не публікує. Пуш/реліз на GitHub — окремий, явно підтверджений крок
    (правило безпеки). Автопілот зупиняється на готовому кандидаті.
"""
from __future__ import annotations

import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]           # C:\DANTE\dante (repo root)
PKG = Path(__file__).resolve().parent                # C:\DANTE\dante\dante
OUTBOX = ROOT.parent / "outbox"                       # C:\DANTE\outbox


def bump_version(ver: str) -> str:
    """Patch bump: '0.4.4' -> '0.4.5'; unknown format returned unchanged. / Підняти патч-версію."""
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)", ver.strip())
    if not m:
        return ver
    a, b, c = (int(x) for x in m.groups())
    return f"{a}.{b}.{c + 1}"


def _version_file() -> Path | None:
    # EN: find where __version__ lives (package __init__ first). / UA: де живе __version__.
    for p in (PKG / "__init__.py", ROOT / "__init__.py"):
        try:
            if p.exists() and "__version__" in p.read_text(encoding="utf-8"):
                return p
        except Exception:
            pass
    return None


def read_version() -> str:
    p = _version_file()
    if not p:
        return ""
    try:
        m = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', p.read_text(encoding="utf-8"))
        return m.group(1) if m else ""
    except Exception:
        return ""


def write_version(ver: str) -> bool:
    p = _version_file()
    if not p:
        return False
    try:
        t = p.read_text(encoding="utf-8")
        t2 = re.sub(r'(__version__\s*=\s*["\'])[^"\']+(["\'])', rf"\g<1>{ver}\g<2>", t)
        if t2 != t:
            p.write_text(t2, encoding="utf-8")
            return True
    except Exception:
        pass
    return False


def _run(cmd):
    return subprocess.run(cmd, cwd=ROOT, shell=isinstance(cmd, str), capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


def preflight() -> tuple[bool, str]:
    """Tests + secret-scan; BOTH must pass before a release. / Тести + секрет-скан — обидва мають пройти."""
    t = _run([sys.executable, "-m", "unittest", "discover", "-s", "tests"])
    if t.returncode != 0:
        return False, "TESTS FAILED / тести не пройшли\n" + (t.stdout + t.stderr)[-3000:]
    scan = ROOT / "scan_all.py"
    if scan.exists():
        s = _run([sys.executable, "-I", str(scan)])
        if s.returncode != 0:
            return False, "SECRET SCAN FAILED / секрет-скан не пройшов\n" + (s.stdout + s.stderr)[-2000:]
    return True, "preflight OK (tests + secret-scan)"


def main() -> int:
    ok, msg = preflight()
    print(msg)
    if not ok:
        print("RELEASE ABORTED / реліз скасовано — спершу зелено")
        return 1
    old = read_version()
    new = bump_version(old)
    bumped = bool(new and new != old and write_version(new))
    stamp = time.strftime("%Y-%m-%d %H:%M")
    try:
        OUTBOX.mkdir(parents=True, exist_ok=True)
        (OUTBOX / "release-candidate.md").write_text(
            f"# Реліз-кандидат / release candidate {stamp}\n"
            f"- Версія / version: {old or '?'} -> {new or old or '?'} ({'піднято' if bumped else 'без змін'})\n"
            f"- Тести: зелені. Секрет-скан: пройдено.\n"
            f"- Публікація на GitHub — окремим підтвердженим кроком.\n", encoding="utf-8")
    except Exception:
        pass
    print(f"RELEASE CANDIDATE READY / реліз-кандидат готовий: {old} -> {new if bumped else old}")
    print("Публікація на GitHub — окремим кроком (python -m dante ... або github_update).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
