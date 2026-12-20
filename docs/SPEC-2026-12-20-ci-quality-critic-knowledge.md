# Spec 2026-12-20: CI on Windows, quality bench, Critic pass mark, Kermanych knowledge
# Специфікація 20.12.2026: автотести на Windows, вимірювання якості, поріг Критика, знання Керманича

Order of work: spec -> tests -> code. Old tests are not changed; new tests sit next to them.
Порядок: специфікація -> тести -> код. Старі тести не змінюються, нові — поруч.

## 1. CI / Автотести (`.github/workflows/tests.yml`)

- EN: runs on every push, pull request and by hand; jobs on `windows-latest` and `ubuntu-latest`, Python 3.13
  (the version DANTE needs). Free for a public repository. No secrets, no paid APIs, `permissions: contents: read`.
- UA: запускається після кожного push, PR і вручну; Windows і Ubuntu, Python 3.13. Безкоштовно для публічного
  репозиторію. Жодних секретів і платних API.
- The main step runs `tests`, `dante/test_kermanych_route.py`, `dante/test_testers.py` with ONE deselected test:
  `tests/test_smoke.py::ProtectedContextFileTest::test_file_that_is_shown_and_protected_does_not_crash` (it failed
  before all Claude branches). It runs in its own step with `continue-on-error: true`, so its state stays visible.
  Головний крок проганяє тести без одного старого падаючого тесту; той іде окремим кроком, що не валить збірку,
  тож його стан видно.
- Ubuntu ignores the two tkinter files (`tests/test_progress_move.py`, `tests/test_progress_window.py`); Windows runs them.
  На Ubuntu два файли з tkinter пропускаються; на Windows вони проганяються.
- A step checks the quality task set without models: `python -m dante.quality_bench check`.
  Окремий крок перевіряє набір задач без моделей.

## 2. Quality bench / Вимірювання якості (`bench/quality`, `dante/quality_bench.py`)

- 25 tasks from exercism/python (MIT, `bench/quality/LICENSE-EXERCISM`): 12 easy + 13 hard (the Python selection of
  the Aider polyglot benchmark). Built by `tools/build_quality_tasks.py`; `manifest.json` keeps source commit and tier.
  25 задач з exercism/python (MIT): 12 легких + 13 важких (добірка Aider polyglot).
- Task format = the existing `dante bench` format: `task.txt` + `tests/`; plus `reference/` (example solution),
  which the bench never copies to the model.
- `python -m dante.quality_bench check`: every task has task.txt, tests/test_*.py, reference; the reference passes its
  tests; the empty stub (no solution) fails them. Exit 0 only if all tasks are valid.
  Кожна задача ціла; зразкове рішення проходить тести, а без рішення тести падають.
- `python -m dante.quality_bench run --models a,b [--tier easy|hard] [--repeats N] [--team]`: runs the existing
  `dante.bench.run_bench` (it already refuses paid models), then writes `quality-<stamp>.json` next to the CSV:
  DANTE commit, branch, time, Python, models, per config: solved / measured / N/A, avg seconds, solved per tier.
  Default results folder `C:\DANTE\bench\quality-results` (NOT `bench\results`, so model routing is not changed).
  Записує підсумок: коміт Данте, моделі, скільки пройшло, час, по рівнях. Окрема папка, щоб не впливати на маршрутизацію.
- `python -m dante.quality_bench compare OLD.json NEW.json`: markdown table, per config: solved old -> new, delta.
  Порівняння двох версій.

## 3. Critic pass mark / Поріг Критика

- Decision by Mykola, 2026-12-20: only 10 out of 10. / Рішення Миколи 20.12.2026: лише 10 з 10.
- One place: `dante/config.py` `AUTHOR_CRITIC_PASS_SCORE = 10.0`; setting `critic_pass_score` (dante.toml) overrides it.
  Read through `config.critic_pass_mark(settings)`: `critic_pass_score` if set; else 10.0 for real runs (settings from
  `load_settings`, which always fills `planner_always`); else the old 8.0 for bare `Settings()` in old tests.
  `load_settings` itself adds no new field, because an old test compares its result field by field.
  Одне місце: константа в config.py; налаштування `critic_pass_score` у dante.toml її перекриває.
- Used by: `loop._review` (panel), `loop._critic_fix` (extra attempt below the mark), `train.critic_gate`.
- `critic_panel.THRESHOLD = 8.0` stays only as the fallback for callers without settings (old tests depend on it);
  the docstring no longer says "never 10".
- Panel rule unchanged: median >= mark OR 2 of 3 >= mark. With mark 10 both mean "at least 2 of 3 judges gave 10".

## 4. Kermanych knowledge / Файл знань Керманича

- `dante/kermanych_knowledge.md` (in git): rules, decisions, roles, what changed and why, sample good replies.
  No keys, tokens, addresses or private data. / Без ключів, токенів і приватних даних.
- Optional author notes outside git: `C:\DANTE\kermanych-knowledge.local.md` (appended after the main file).
- `kermanych.knowledge(max_chars=KNOWLEDGE_CHARS)` returns the text cut at whole lines to the budget
  (`KNOWLEDGE_CHARS = 3000`, fits a small local model next to the state snapshot); missing file -> "".
- `kermanych._prompt` puts `ЗНАННЯ ПРО ДАНТЕ` before `СТАН СИСТЕМИ`; the state snapshot stays the source of truth for
  what is happening now.
