# Spec 2026-12-20: Testers and Master with evidence, reproduction and green-test closing
# Специфікація 20.12.2026: Тестувальники й Майстер — докази, відтворення, закриття лише зеленим тестом

Order of work: spec -> tests -> code. Old tests are not changed; new tests sit next to them.
Порядок: специфікація -> тести -> код. Старі тести не змінюються, нові — поруч.

Request (Mykola, 20.12.2026): "improve the testers' crew and the Master as much as possible".
Прохання Миколи 20.12.2026: «покращи максимально команду тестувальників і Майстра».

## 0. Weak spots found in the code (c0f1d02) / Слабкі місця в коді

- Master `seen.json` keys by FILE NAME: the same failure in another file = a new ticket; a new failure in the same
  file = never ticketed. Майстер пам'ятає назву файлу, а не саму помилку.
- `merge_diagnoses` takes the LONGEST opinion; nothing checks that the diagnosis talks about this log.
  Найдовша думка ≠ найкраща; діагноз може бути вигаданим.
- Master never reproduces the failure: a log that was overwritten by a later success still becomes a ticket.
  Майстер не повторює помилку.
- A ticket has no log excerpt, no reproduction steps, no test. Квиток без доказів, кроків і тесту.
- Testers accept a defect without a quote from the artifact; two votes count even about different things; one
  severity>=4 decides alone. Тестувальник може вигадати брак.
- A web anomaly becomes a ticket from the first try (one timeout = ticket) and the grouped web ticket is filed
  again every light cycle (every 15 min). Аномалія веба — квиток з першої спроби, і щоциклу знову.
- The ticket closer closes "verified resolved" by a heuristic; nothing needs a green test.
- Neither the Master nor the testers write a report in DANTE's voice (conclusion first, honest state).

## 1. Tickets / Квитки (`dante/tickets.py`, new)

- `error_signature(text)`: the last exception line (`XxxError: ...`) + the last traceback frame (file base name and
  function), digits, hex, dates and temp paths removed. Fallback: the last non-empty line, normalized.
  Підпис помилки: остання строка винятку + останній кадр, без чисел, дат і тимчасових шляхів.
- `fingerprint(*parts)`: 12 hex chars of sha1 over normalized parts. Same failure -> same fingerprint.
- `evidence_lines(log, limit=15)`: lines with errors/traceback frames/FAILED; never more than `limit`; secrets
  (`gsk_`, `sk-`, `AIza`, `ghp_`, `Bearer ...`, `key=...`) are masked. Докази — рядки з журналу, секрети приховано.
- `render(...)`: ticket markdown. Keeps the old lines `# Квиток-виправлення <tid>` and `**Джерело:** <name> (<kind>)`
  (brigade_close and autofix read them). New sections: `**Відбиток:**`, `**Стан діагнозу:**`, `**Повтор:**`,
  `## Що зламалось`, `## Докази`, `## Кроки відтворення`, `## Діагноз Майстра`, `## Тест, що має позеленіти` with
  `**Тест:** <pytest node ids>` or `**Тест:** —`, and the rule line.
- `sanitize_llm(text)`: text from a model can't forge the machine lines: `**Тест:**`, `**Відбиток:**`,
  `**Джерело:**`, `**Повтор:**`, `**Стан діагнозу:**` lose their bold marks inside model text.
  Текст моделі не може підробити службові рядки квитка.
- `find_open(fp, folders)`: an open ticket (fixes, brigade-todo, needs-claude) with this fingerprint, or None.
- `note_repeat(path)`: appends `- повтор: <time>` to that ticket instead of a new ticket.
- `parse_tests(text)`: pytest node ids from `**Тест:**` lines only. A node must look like
  `tests/x.py::name` or `dante/test_x.py::name` (relative, no `..`, no spaces, no options). Anything else is ignored.
- `add_test(path, node)` + CLI `python -m dante.tickets add-test <ticket.md> <node>`: how a brigade records the test
  that proves its fix.
- `run_tests(nodes, root, runner=None, timeout=600)` -> `(green: bool, output_tail: str)`. Default runner =
  `python -m pytest -q -p no:cacheprovider <nodes>` in the repository root. No nodes -> not green. Exit 0 only = green.

## 2. Master / Майстер (`dante/master.py`)

`find_errors()`, `diagnose()`, `merge_diagnoses()`, `submit_fix(name, kind, diagnosis)` keep their signatures.

- Dedup by fingerprint of the error signature (not the file name). A known fingerprint with an open ticket ->
  `note_repeat`, no new ticket. State: `master\seen-fp.json`.
  Повтор тієї самої помилки дописується в старий квиток.
- `reproduce(name, kind, context, root, runner)` BEFORE any ticket -> `{status, steps, how, tests_red}`:
  * `stuck`: the `.running` file is still there and still older than 2 h -> `seen_again`; gone -> `not_reproduced`.
  * `log`: re-read the log now; if the signature is no longer in its tail -> `not_reproduced` (a later run passed).
  * pytest nodes in the log (`FAILED tests/x.py::name`, up to 3) are run again: any red -> `reproduced`
    (`tests_red` = the red ones); all green -> `not_reproduced`.
  * `ImportError`/`ModuleNotFoundError`/`SyntaxError` naming a `dante.<module>` -> `python -c "import dante.<module>"`:
    fails -> `reproduced`; works -> `not_reproduced`.
  * otherwise -> `seen_again` (still in the latest log, could not be re-run safely).
  Nothing else is ever executed: no commands from the log, only pytest node ids and `import dante.<name>`.
  Нічого з журналу не виконується, лише вузли pytest і імпорт модуля Данте.
- `not_reproduced` -> no ticket; the report says so. Не повторилось — квитка немає.
- Diagnosis format asked from every model (prompt = `voice.system_prompt("master")` + format):
  `Причина:`, `Доказ:` (one line copied from the log), `Виправлення:`, `Тест:`. `parse_diagnosis(text)` reads it.
- `check_diagnosis(d, log, root)`: `quote_ok` = the `Доказ` line (>= 8 chars) is in the log (whitespace and quotes
  ignored); `unknown_files` = `*.py` names in cause/fix that are neither in the log nor in `dante/` or `tests/`;
  `test_node` = the `Тест` node if valid and its file exists; `verified` = quote_ok and a cause and no unknown files
  and the cause is not "потрібен Claude".
- `pick_diagnosis(checked)`: verified first, then score (quote, known files), then agreement (how many opinions name
  the same file), then length. Returns the chosen one + `agree`.
- If the chosen diagnosis names a test: it is run; red -> it goes to `**Тест:**` (it catches the failure); green ->
  it is shown as "запропонований тест не ловить помилку" and NOT put in `**Тест:**`. Red tests from reproduction go
  to `**Тест:**` too. Тест у квитку — лише той, що зараз червоний.
- No verified diagnosis -> the ticket is still filed (evidence and steps exist) with
  `**Стан діагнозу:** не підтверджено — потрібен Claude` (brigade_close sends it to needs-claude).
- `outbox\master-report.md` in DANTE's voice: the first sentence is the conclusion (found / reproduced / tickets /
  repeats / not reproduced), then one line per failure, then `voice.result_block`. No word "готово".
  Звіт голосом Данте: висновок першим.
- `evidence\master.csv` keeps its 4 columns; `needs_claude` = the diagnosis is not verified.

## 3. Testers / Тестувальники (`dante/testers.py`)

Old functions (`probe_web`, `_judge`, `_panel`, `web_tour`, `_subjects`, `run`, `main`) stay; old tests stay green.

- `_judge` also asks for `evidence`: a quote copied verbatim from the artifact (<= 200 chars). Old JSON without it
  still parses (`evidence` = "").
- `quote_in(quote, content)`: the quote (>= 8 chars, quotes/whitespace ignored) is in the content and is not the
  tester's own cut marker. Цитата має дослівно бути в тексті.
- `panel_checked(subject, crew)`: a vote counts only with a verified quote. Real defect = at least `AGREE_MIN`
  verified votes, OR one verified vote with severity >= `HARD_SEVERITY` that another tester confirms
  (`_confirm`, JSON `{"confirm": true/false}`). Then the defect is REPRODUCED: the subject is read again
  (`refetch`) and the quote must still be there. Unverified votes are listed as rejected.
  Голос рахується лише з цитатою; брак підтверджується другим тестувальником і повторним читанням.
- `probe_checks(base)` -> list of dicts `{check, method, path, steps, expected, got}` for failing checks; every
  failing check is tried again after `RETRY_WAIT_S` (5 s); only a failure on both tries is reproduced; others are
  "flaky" in the report, without a ticket.
- Each reproduced web failure is its own ticket with fingerprint `tester:web:<path>`; each confirmed defect has
  fingerprint `tester:<title class>:<quote>`. Repeats are appended to the open ticket (`note_repeat`), so the light
  cycle no longer files the same ticket every 15 minutes.
- Every tester ticket has evidence (the quote or HTTP status/answer) and steps to reproduce (where to open, what to
  send, what was expected, what came).
- `testers-report.md`: the first sentence is the conclusion in DANTE's voice. Only confirmed defects use `❌ БРАК` or
  `- ❌` (autofix turns those lines into tasks); rejected and flaky ones use `⚪` and never the word `БРАК`.

## 4. Ticket closer / Закривач (`dante/brigade_close.py`)

- `verify_close(ticket, root, runner)`: a ticket is closed as FIXED only if its `**Тест:**` nodes run green now.
  No nodes -> stays open with a note "немає тесту" (once). Red -> stays, note "тест ще червоний" (only when the
  result changes; state in `master\verify-state.json`). Green -> `fixes\closed` with the note and the output tail.
  Закрити як виправлене — лише зеленим тестом.
- `main()` runs `verify_close` on fixes, brigade-todo and needs-claude first, then the old `classify` on what is left.
  `classify` keeps its behaviour; its "verified resolved" note now says that the training run (a test run) is green.

## 5. Not in scope / Поза межами

- No change to the live engine, `voice.py`, `webform.py` (the Chumak branch changes them), `autofix.py`.
- No paid models; the crew rules for models are unchanged.
