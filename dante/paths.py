"""EN: One place that says where Dante's working folder (the "root", today C:\\DANTE) is.
UA: Одне місце, яке каже, де робоча тека Данте («корінь», зараз C:\\DANTE).

Order / порядок:
  1. environment variable DANTE_ROOT, if set and not empty;
     змінна середовища DANTE_ROOT, якщо задана й не порожня;
  2. otherwise walk up from this repository and take the first folder that has an
     ``outbox`` or ``inbox`` subfolder (so a worktree in <root>\\_wt\\x still finds <root>);
     інакше йдемо вгору від репозиторію й беремо першу теку з підтекою ``outbox`` чи ``inbox``
     (тож і робоча копія в <root>\\_wt\\x знаходить <root>);
  3. otherwise the folder that holds the repository (C:\\DANTE\\dante -> C:\\DANTE).
     інакше теку, у якій лежить репозиторій.

So moving C:\\DANTE to E:\\DANTE needs no code change: the root follows the repo,
and DANTE_ROOT overrides it when the layout is unusual.
Тож перенесення C:\\DANTE на E:\\DANTE не потребує правок коду."""
from __future__ import annotations

import os
from pathlib import Path

PKG = Path(__file__).resolve().parent      # <root>\dante\dante
REPO = PKG.parent                          # <root>\dante
MARKERS = ("outbox", "inbox")


def find_root(repo: Path | None = None, env: dict | None = None) -> Path:
    """EN: the Dante root for a repo folder. UA: корінь Данте для теки репозиторію."""
    env = os.environ if env is None else env
    value = (env.get("DANTE_ROOT") or "").strip().strip('"')
    if value:
        return Path(value)
    repo = REPO if repo is None else Path(repo)
    for parent in repo.parents:
        if any((parent / m).is_dir() for m in MARKERS):
            return parent
    return repo.parent


def root_for_script(script: str | Path, env: dict | None = None) -> Path:
    """EN: root for a helper script that may sit either in the root itself (copied there,
    like knyaz_guard.py) or in the repo folder. UA: корінь для скрипта, що лежить або в самому
    корені (скопійований туди), або в теці репозиторію."""
    env = os.environ if env is None else env
    value = (env.get("DANTE_ROOT") or "").strip().strip('"')
    if value:
        return Path(value)
    here = Path(script).resolve().parent
    if (here / "dante" / "dante" / "__init__.py").is_file():
        return here                       # script sits in <root>, next to <root>\dante
    return find_root(here, env)           # script sits in the repo, next to the package


ROOT = find_root()
