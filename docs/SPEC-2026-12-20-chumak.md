# Spec 2026-12-20: Chumak, where to realise a project and how to earn from it
# Специфікація 20.12.2026: Чумак — де реалізувати проєкт і як на ньому заробити

Asked by Mykola on 2026-12-20: "a finder of where to realise the project you work on, a business manager and planner,
both worldwide and in Ukraine". Name: Chumak (chumaks carried goods across Ukraine and sold them where they paid best).
Попросив Микола 20.12.2026: «пошуковець, де реалізувати проєкт, над яким працюєш, бізнес-розпорядник і планувальник,
як по світу, так і по Україні». Назва — Чумак: чумаки возили товар і продавали там, де за нього давали найкраще.

Order of work: spec -> tests -> code. Old tests are not changed. Standard library only; the model and the link
checker are passed in, so the tests run without network.
Порядок: специфікація -> тести -> код. Старі тести не змінюються. Лише стандартна бібліотека; модель і перевірку
посилань передають ззовні, тож тести працюють без мережі.

## 1. Chumak and the Publicist do different jobs / Чумак і Публіцист роблять різне

| | Publicist / Публіцист | Chumak / Чумак |
|---|---|---|
| Question / Питання | where to TELL about DANTE / де РОЗПОВІСТИ про Данте | where to REALISE a project and get money, buyers, partners / де РЕАЛІЗУВАТИ проєкт і отримати гроші, покупців, партнерів |
| Project / Проєкт | DANTE only / лише Данте | DANTE or any project in `C:\DANTE\projects\<name>` / Данте або будь-який проєкт |
| Places / Місця | journals, media, communities, conferences, grants for open source / журнали, медіа, спільноти | support programmes and grants with money (Ukraine, world), accelerators, stores and sales channels, customers, prize contests / програми підтримки й гранти з грошима, акселератори, магазини й канали продажу, замовники, конкурси з призами |
| Output / Результат | report + articles / звіт + статті | business plan: who it is for, ways to earn, places, step-by-step plan, risks / бізнес-план: для кого, як заробити, місця, план кроків, ризики |

Reused from `dante/publicist.py` (no copies): `check_url`, `check_links`, `mark_dead_links`, `norm_name`, `_url_key`,
`is_closed`, `facts`, `_json`, `parse_blocks`, `missing_fields`, `numbers_not_in_facts`, `URL_RE`, `LINK_MARK`.
From `dante/voice.py`: `system_prompt("chumak")`, `plural`, `find_russianisms`.
Перевикористано з publicist.py і voice.py, без копій.
`publicist.parse_blocks(md, fields=None)` and `publicist.missing_fields(item, fields=None)` get an optional `fields`
argument; with no argument they work exactly as before. / Отримують необов'язковий аргумент `fields`; без нього — як раніше.

Not repeating the Publicist: a place whose name is already in `outbox\publicist-report.md` is not offered again; it is
listed under "Rejected" as "already in the Publicist report".
Не повторювати Публіциста: місце, що вже є у звіті Публіциста, не пропонується ще раз і йде у «Відкинуто».

## 2. The project / Проєкт

- `project_facts(root, name, about="") -> (title, facts)`.
  - no name, `dante` or `данте`: title "Данте", facts = `publicist.facts(root)`.
  - otherwise `root\projects\<name>`: README*, *.md, task*.txt, spec* (first 9000 characters together).
    A name with `..`, `/` or `\` is refused (stays inside `projects`). / Назва з `..`, `/`, `\` не приймається.
  - missing folder and no `about`: facts are empty and the report says so honestly; no model is called.
    Немає теки і немає опису — звіт чесно каже про це, модель не викликається.
  - `about` (the author's own words) is appended to the facts as "Опис автора".

## 3. Steps / Кроки

1. Profile (model, JSON): what it is in one sentence, who buys or uses it, which problem it solves, stage
   (`ідея`, `прототип`, `працює`, `є користувачі`, `є продажі`), 2-5 ways to earn (way, how, plus, minus), unknowns.
   A stage with users or sales that the facts do not support is shown as `[ПЕРЕВІРИТИ: стадію]`.
   Numbers in the profile that are not in the facts are listed under "Check" (`numbers_not_in_facts`).
   Профіль: що це, для кого, яку проблему розв'язує, стадія, 2-5 способів заробітку, невідоме. Стадію з
   користувачами чи продажами без підтвердження у фактах позначено. Цифри, яких немає у фактах, — у «Перевірити».
2. Places (model, JSON, up to 2 attempts, one more round if fewer than 15): five directions
   1) Україна: державні й міжнародні програми підтримки, гранти, конкурси для українців;
   2) світ: гранти й фонди з грошима, доступні заявникам з України;
   3) акселератори й інкубатори без плати за участь;
   4) магазини й канали продажу, де можна почати безкоштовно;
   5) замовники, партнери, конкурси й хакатони з призами.
   Each place: name, country, direction, kind, what it gives, url, `upfront_fee`, `equity`.
   Known places checked by Claude on 2026-12-20 (`KNOWN`) are offered to the model as hints with their real links;
   the model takes only those that fit the project.
3. Selection: remove repeats (name or link), known-closed, dead links, places with a fee to apply or to start
   (`upfront_fee`, the author's rule "only free"), places already in the Publicist report. First up to 4 per
   direction, then filled up to 20 from the rest (as the Publicist does); working links first; places that take a share of the project (`equity`) stay, with that risk shown.
   Відбір: прибрати повтори, закриті, мертві посилання, платні на старті, наявні у Публіциста. Спершу до 4 на напрямок,
   потім добір до 20; спершу з робочими посиланнями; ті, що беруть частку, лишаються з позначкою ризику.
4. Blocks (model, groups of five, missing points asked once more): Куди, Що дає, Хто може подаватись,
   Скільки коштує участь, Дедлайн, Чому підходить цьому проєкту, Ризики, Наступний крок.
   What the model does not know is "перевірити". Every place shows its link and the link status.
5. Plan (model, JSON): 3-7 steps, each with an action, the place number (or 0) and "done when". Wrong place
   numbers become 0. With fewer than 3 valid steps the plan is built from the "next step" of the first places.
   План: 3-7 кроків; хибні номери місць — 0; якщо кроків менше 3, план збирається з «Наступний крок» місць.
6. Report: summary first (1-3 honest sentences: how many places in Ukraine and in the world, how many links open,
   the first step, that sums and deadlines come from the model), then profile, ways to earn, places, plan, risks,
   "Check before acting", rejected. Dead links in any text are marked. Nothing is submitted or paid anywhere.
   Звіт: спершу підсумок, далі профіль, способи заробітку, місця, план, ризики, «Перевірити», відкинуто.

## 4. Files and entry points / Файли й запуск

- `dante/chumak.py`: `report(project="", about="", say=None, fetch=check_url, root=D) -> dict | None`
  (None when the model gave no places); `main(argv)`: `python -m dante.chumak [проєкт] [--about "опис"]`.
- Output: `C:\DANTE\outbox\chumak\<slug>.md` and the latest copy `C:\DANTE\outbox\chumak-report.md`.
- `chumak.bat` at the repository root.
- `dante.daily_agents main chumak [проєкт]` runs it too (not part of the daily `all`).
- Web dashboard: card "Чумак" with the latest report (`reports_data()["chumak"]`), role row in the agents list.
- `voice.ROLES["chumak"]`; `dante/kermanych_knowledge.md` mentions Chumak (still within 3000 characters).

## 5. Hand-over to Kharakternyk / Передача Характернику

- Mykola asked on 2026-12-20 for another role, Kharakternyk: placing a finished project on market platforms,
  watching it, suggesting improvements, bookkeeping and business calculations; anything paid only with his yes.
  Chumak therefore does no deep money calculations: it finds places and makes the plan.
  Микола 20.12.2026 попросив ще роль Характерника: розміщення на платформах, супровід, бухгалтерія й розрахунки;
  усе платне — лише за його згодою. Тому Чумак не рахує гроші глибоко: знаходить місця й складає план.
- Next to the report Chumak writes `outbox\chumak\<slug>.json`: `version` 1, `made_by` "chumak", `made_at`,
  `project`, `title`, `profile`, `places` (n, name, country, direction, kind, url, link status, equity, known_note,
  fields, `checked: false`), `steps`, `next_role` "kharakternyk", `note`. Only the link status is checked; the rest
  is the model's proposal. The report ends with a "Далі" section that names the file.
  Поруч зі звітом — JSON для наступної ролі; перевірено лише стан посилань, решта — пропозиції моделі.

## 6. Chumak's own window and conversation / Окреме вікно Чумака і розмова з ним

Mykola, 2026-12-20: Chumak (and later Kharakternyk) is part of DANTE, has its own window like the others, and talks
as well as Claude does. With free models "as well as Claude" means the same rules Claude follows: the voice of
DANTE, long memory, answers from files, honest about what is not checked.
Микола 20.12.2026: Чумак (а потім і Характерник) — частина Данте, має окреме вікно і розмовляє не гірше за Claude.
На безкоштовних моделях це означає ті самі правила, що в Claude: голос Данте, довга пам'ять, відповіді з файлів,
чесно про неперевірене.

- Shared engine `dante/role_chat.py` (for Chumak now, Kharakternyk next): `ask(q, complete, root, hist_path, role,
  rules, speaker, long_re=None, ...)` and `load(hist_path)`. It reuses `publicist_chat` (history format, masking of
  secrets, `[READ: path]` file reading inside C:\DANTE only and never key files, check of cited paths, language
  rewrite) and adds only the role, the rules and the speaker name. `publicist_chat` itself is not changed.
  Спільний рушій розмови для Чумака й наступних ролей; перевикористовує publicist_chat, сам publicist_chat не змінено.
- `dante/chumak_chat.py`: rules of the conversation (answers from the latest report and project files; sums,
  deadlines and conditions are "перевірити"; nothing is submitted or paid; placement, follow-up, bookkeeping and money
  calculations belong to Kharakternyk), `evidence(root)` (start of `chumak-report.md`, list of
  `outbox\chumak\*.md`), history `outbox\chumak-chat.jsonl`.
- Web: registry `webform.ROLE_WINDOWS` (one entry per role window: title, icon, chat module, history, report,
  run function). Generic routes for any entry:
  `GET /role/<key>` (the window: its report, a conversation, a form "build a new report" with project and
  description), `GET /api/role/<key>/history`, `GET /api/role/<key>/report`, `POST /api/role/<key>/ask`,
  `POST /api/role/<key>/run` (starts the report in the background; a second press while it runs only says so).
  Unknown key -> 404. The main page links the window from the Chumak card.
- Security is the dashboard's own: the window page carries the token in `<meta name="dante-token">` and adds
  `X-Dante-Token` to its fetch calls; every POST needs the token and the own Origin and Host (`request_allowed`).
  Безпека та сама, що й у веб-панелі: токен, Origin, Host.

## 7. Polish of 2026-12-29 / Доробка 29.12.2026

Mykola, 2026-12-29: "bring Chumak to the ideal". What did not work or was missing, and what was done.
Микола 29.12.2026: «довести Чумака до ідеалу». Що не працювало або бракувало, і що зроблено.

1. Honesty about the project / Чесність про проєкт. On the PC (21.12) Chumak described TerraCode, a research tool, as an
   engine of "personalised phytotherapy protocols". New module `dante/chumak_guard.py` (standard library only):
   `limits(fx)` — up to 6 sentences of the facts that say what the project is not or has not yet ("не є", "не
   замінює", "лише для досліджень", "поки немає", "not intended" ...); they go into every prompt (profile, places,
   blocks, plan) as "ОБМЕЖЕННЯ З ФАКТІВ". `overclaims(text, fx)` — words with a risky stem (medicine, therapy,
   protocol, personalised, guarantee, certified, approved, profit, million ...) that no word of the facts has.
   The profile gets one more attempt that names such words; the profile with fewer of them wins; the rest stays in
   `profile["claims"]`. The report shows "Чим проєкт не є (з фактів)" and "⚠️ Опис обіцяє більше за факти", and
   "Перевірити" lists the risky words of everything the model wrote (profile, "Що дає", "Чому підходить",
   "Наступний крок", plan).
   Обмеження з фактів ідуть у кожне питання до моделі; слова, що обіцяють більше за факти, — ще одна спроба профілю
   і позначки у звіті.
2. Dates / Дати. `past_dates(text, today, context=False)` reads "03.01.2027", "2027-01-03", "3 січня 2027",
   "January 3, 2027". A passed date in a place's "Дедлайн" gives "⚠️ Дедлайн, схоже, минув" and a line in
   "Перевірити". `known_note(k, today)` marks a KNOWN hint whose deadline (a date after a deadline word, so "з
   01.01.2026" is not one) has passed, and every hint older than 60 days after `KNOWN_DATE`; both in the prompt and
   in the report. `report(..., today=None)` takes the day for tests.
   Минулі дедлайни й застарілі підказки позначено.
3. No places / Немає місць. `report()` still returns None, and now puts a dated note "> ⚠️ … новий звіт … не вийшов"
   on top of `chumak-report.md`, keeping the previous report below it (notes do not stack); before, nothing was
   written and the window showed the old report as new. `main()` returns 1 then and prints where the report is.
   Чесна примітка над попереднім звітом.
4. Activity / Активність. `report()` writes `outbox\activity\chumak.txt` (searching, report ready with the count,
   or no places) — also when started from `chumak.bat` or `daily_agents`, not only from the web window.
5. Publicist repeats by link too (`publicist_urls`, `select_places(..., pub_urls=)`). / Повтор Публіциста — і за
   посиланням.
6. Ukraine is counted by direction 1 or by country "Україна" (a Ukrainian accelerator is not "world").
   Україна рахується за напрямком 1 або за країною.
7. Hand-over JSON, additive, version stays 1: `limits`, `claims_not_in_facts`, per place `deadline_passed`, and
   `known_note` with the marks. / Нові поля в JSON передачі, версія та сама.
8. Conversation / Розмова: the rules point to Kharakternyk's own window `/role/kharakternyk` (it exists now), forbid
   medical, certified or profit claims and passed deadlines; `evidence()` lists the folders in `projects`.
9. `chumak.bat` opens the report under the Dante root from `dante.paths`, not a fixed `C:\DANTE`.

Not changed / Не змінено: Chumak still runs only on request (not in the daily `all`), as in §4; shared files
(`webform.py`, `voice.py`, `publicist.py`, `kharakternyk*.py`) are not touched. Tests: `tests/test_chumak_polish.py`.

## Google Play readiness (29.12.2026) / Готовність до Google Play

Mykola, 29.12.2026: «кожен реліз готуй додатково як на плеймаркет за умови що воно вже готово» і «цю підготовку має
координувати і контролювати Чумак». `python -m dante.chumak --play <проєкт|шлях>` (`chumak.bat --play …`) runs
`dante/chumak_play.py`: it reads `play-store/` of the project and writes `outbox\chumak\play-<project>.md/.json`
with «що є / чого бракує» (10 items: AAB release build, signing only on the PC, listing uk and en, phone screenshots,
icon, feature graphic, privacy policy, Data safety, content rating). Only what is found in files; «ЗАПОВНИТИ» counts
as a draft; no model, no network, nothing is uploaded to Play Console. Template and list:
`docs/play-store-template/README.md`. Tests: `tests/test_chumak_play.py`.
