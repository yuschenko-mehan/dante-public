"""Build DANTE's quality task set from a local checkout of exercism/python (MIT licence).
Збирає набір задач для вимірювання якості Данте з локальної копії exercism/python (ліцензія MIT).

Usage / Запуск:
    git clone --depth 1 https://github.com/exercism/python exercism-python
    python tools/build_quality_tasks.py exercism-python bench/quality

EN: each task becomes <slug>/task.txt (instructions + starting stub), <slug>/tests/test_<module>.py (the Exercism
    tests, renamed so `unittest discover` finds them) and <slug>/reference/<module>.py (Exercism's example solution,
    used only by `python -m dante.quality_bench check`; the bench copies ONLY tests/ to the model's folder).
UA: кожна задача — task.txt (умова + заготовка), tests/test_<модуль>.py (тести Exercism під ім'ям, яке знаходить
    `unittest discover`) і reference/<модуль>.py (зразкове рішення Exercism лише для перевірки набору;
    бенч копіює моделі ТІЛЬКИ tests/).

Easy tier: common Exercism exercises, so a small local model still shows a signal.
Hard tier: Python exercises from the Aider polyglot benchmark selection (the exercises themselves come from
exercism/python; the polyglot repository has no licence file, so nothing is copied from it).
Легкий рівень — звичайні вправи Exercism (щоб мала локальна модель теж давала сигнал).
Важкий рівень — вправи з добірки Aider polyglot (самі вправи беремо з exercism/python; у репозиторії polyglot
немає файлу ліцензії, тому з нього нічого не копіюємо).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

EASY = ["acronym", "anagram", "isogram", "luhn", "matrix", "pangram", "raindrops", "roman-numerals",
        "run-length-encoding", "series", "sublist", "word-count"]
HARD = ["affine-cipher", "book-store", "bowling", "dominoes", "forth", "list-ops", "phone-number", "pig-latin",
        "poker", "transpose", "two-bucket", "variable-length-quantity", "wordy"]


def task_text(ex: Path, module: str) -> str:
    docs = ex / ".docs"
    parts = [(docs / "instructions.md").read_text(encoding="utf-8").strip()]
    extra = docs / "instructions.append.md"
    if extra.exists():
        parts.append(extra.read_text(encoding="utf-8").strip())
    stub = (ex / f"{module}.py").read_text(encoding="utf-8").rstrip()
    parts.append(
        f"## Where to write / Куди писати\n\n"
        f"Write the solution in `{module}.py` in the project root (Python 3, standard library only). "
        f"The tests in `tests/` are read-only. Starting stub:\n"
        f"Напиши рішення у `{module}.py` у корені проєкту (Python 3, лише стандартна бібліотека). "
        f"Тести в `tests/` змінювати не можна. Заготовка:\n\n```python\n{stub}\n```"
    )
    return "\n\n".join(parts) + "\n"


def build(src: Path, dst: Path) -> list[dict]:
    practice = src / "exercises" / "practice"
    try:
        commit = subprocess.run(["git", "-C", str(src), "rev-parse", "HEAD"], capture_output=True, text=True,
                                check=True).stdout.strip()
    except Exception:
        commit = "unknown"
    tasks_dir = dst / "tasks"
    if tasks_dir.exists():
        shutil.rmtree(tasks_dir)
    manifest = []
    for tier, slugs in (("easy", EASY), ("hard", HARD)):
        for slug in slugs:
            ex = practice / slug
            module = slug.replace("-", "_")
            out = tasks_dir / slug
            (out / "tests").mkdir(parents=True)
            (out / "reference").mkdir()
            (out / "task.txt").write_text(task_text(ex, module), encoding="utf-8")
            shutil.copyfile(ex / f"{module}_test.py", out / "tests" / f"test_{module}.py")
            shutil.copyfile(ex / ".meta" / "example.py", out / "reference" / f"{module}.py")
            manifest.append({"task": slug, "module": module, "tier": tier})
    (dst / "manifest.json").write_text(json.dumps({
        "source": "https://github.com/exercism/python",
        "source_commit": commit,
        "license": "MIT (see LICENSE-EXERCISM)",
        "hard_tier_selection": "Python exercises of the Aider polyglot benchmark (https://github.com/Aider-AI/polyglot-benchmark)",
        "tasks": manifest,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    shutil.copyfile(src / "LICENSE", dst / "LICENSE-EXERCISM")
    return manifest


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    m = build(Path(sys.argv[1]), Path(sys.argv[2]))
    print(f"{len(m)} tasks -> {sys.argv[2]}")
