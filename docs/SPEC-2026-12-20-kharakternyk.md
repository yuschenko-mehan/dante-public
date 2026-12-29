# Spec 2026-12-20: Kharakternyk, distributor and bookkeeper of a finished project
# Специфікація 20.12.2026: Характерник — розповсюджувач і бухгалтер готового проєкту

Asked by Mykola on 2026-12-20: "a character who analyses a finished project, places it on market platforms, watches it
from time to time, proposes improvements, a distributor; but everything paid only with my consent, because the money is
mine; and all bookkeeping and business calculation is delegated to him".
Попросив Микола 20.12.2026: «персонаж, який аналізуватиме готовий проєкт, розміщатиме його на маркет-платформах,
слідкуватиме час від часу, даватиме пропозиції покращення, розповсюджувач; але все платне тільки за моєї згоди, бо кошти
мої; і вся бухгалтерія та бізнес-розрахунок на ньому». Назва — Характерник: козак, що знав більше за інших і сам вів
свої справи.

Order of work: spec -> tests -> code. Old tests are not changed. Standard library only; the model, the link checker,
the HTTP calls and the exchange-rate source are passed in, so the tests run without network.
Порядок: специфікація -> тести -> код. Старі тести не змінюються. Лише стандартна бібліотека; модель, перевірку
посилань, HTTP і курс валют передають ззовні, тож тести працюють без мережі.

## 1. Division of work / Поділ роботи

| | Chumak / Чумак | Kharakternyk / Характерник |
|---|---|---|
| Question / Питання | WHERE to realise and the plan / КУДИ і план | HOW: prepare, place, watch, count money / ЯК: підготувати, розмістити, супроводжувати, рахувати гроші |
| Output / Результат | business plan with places / бізнес-план із місцями | readiness check, listing packages, publishing (with gates), watch reports, ledger, tax estimate, unit economics |

Kharakternyk reads Chumak's report (`outbox\chumak\<slug>.md`): store-type places (direction 4) become placement
targets. Grants and programmes stay with Chumak. Характерник читає звіт Чумака: місця напрямку 4 (магазини й канали
продажу) стають цілями розміщення; гранти й програми лишаються Чумаку.

"With the help of Claude": in DANTE only free means are used, so Kharakternyk works with DANTE's free models
(`publicist._default_say`). A paid API (for example Anthropic's) is Mykola's decision and is not wired in.
«За допомогою Claude»: у Данте лише безкоштовне, тож Характерник працює з безкоштовними моделями Данте. Платний API — рішення
Миколи, у код не вбудовано.

## 2. Hard limits / Межі (must be in code and tests / мають бути в коді й тестах)

1. **Anything paid stops for Mykola.** A fee, subscription, paid placement, advertising or a platform commission is
   allowed only after Mykola confirms TWICE, each time seeing: what, the amount and currency, to whom, whether it repeats.
   Same rule as `wallet.py`. An unknown amount is never confirmed ("суму не знаю — не платимо"). With no one to ask
   (scheduled run, no console) it always stops and writes the stop into `outbox\kharakternyk\waiting.md`.
   DANTE has no card: even after "yes" Mykola pays himself; Kharakternyk only records the approval.
   **Усе платне — зупинка для Миколи:** два окремі підтвердження з сумою, валютою, отримувачем і повторюваністю;
   невідома сума не погоджується; без людини — завжди зупинка й запис у waiting.md. Платить сам Микола.
2. **Free publishing** to an account Mykola already has needs one confirmation; with no one to ask it stops.
   Безкоштовна публікація в уже наявний акаунт — одне підтвердження; без людини — зупинка.
3. **Mykola's own steps, never automated:** creating an account, accepting platform terms, signing anything,
   submitting tax reports or declarations. Kharakternyk prepares everything and writes "what to press" in `steps.md`;
   no confirmation can turn these into automatic actions.
   **Кроки самого Миколи:** створення акаунта, прийняття умов, підписання, подача податкових звітів. Характерник лише
   готує і пише, що натиснути; жодне «так» не робить їх автоматичними.
4. **Keys only from environment variables** (`DANTE_GITHUB_TOKEN` and the like), never from files in the repository,
   never in journals or reports: every line written to a journal or report passes `redact()`.
   **Ключі — лише зі змінних середовища**, ніколи в журналах і звітах (`redact()`).
5. **Nothing invented.** Prices, commissions and tax rates come from the tables below with the date and source they
   were checked; the model never sets a price; numbers in model text that are not in the facts are listed under
   "Check"; a missing exchange rate is shown as missing, not guessed.
   **Нічого не вигадувати:** ставки й комісії — з таблиць із датою й джерелом; ціну модель не ставить; цифри моделі без
   підтвердження — у «Перевірити»; немає курсу — так і пишемо.

## 3. Analysis of a finished project / Аналіз готового проєкту

`analyze(root, name) -> dict`: project folder `root\projects\<name>` (the same name rules as Chumak: `..`, `/`, `\`,
`:` refused); empty name or `dante` -> `root\dante` (the code of DANTE). Checks, each `ok` with a fix:
README, LICENSE, description of at least 200 characters, version, screenshots, icon, tests, a build to give people
(`dist\*.exe|*.zip|*.msi` or `*.exe|*.zip|*.msi` in the folder), privacy note (`PRIVACY*`), changelog, **no secrets**
(token patterns in text files; a found secret is a blocker and only the file name and the kind are shown).
Result: `checks`, `passed`, `total`, `blockers`. Перевірки готовності з порадою, як виправити; секрет — блокер.

## 4. Platforms / Платформи (checked by Claude on 2026-12-20)

| key | name | to start | commission | Dante publishes? |
|---|---|---|---|---|
| github | GitHub Releases | free | none | yes, through the API, token `DANTE_GITHUB_TOKEN` |
| itch | itch.io | free | the seller sets the share, 0% allowed (itch.io/docs) | no: package + steps |
| msstore | Microsoft Store (individual developer) | free since 2025-09-10 (Chumak's check); Ukraine market: check | check | no: package + steps |
| winget | Windows Package Manager (winget-pkgs) | free | none | no: manifest draft + steps |
| gumroad | Gumroad | free | 10% + $0.50 per direct sale plus card processing, 30% via Discover (checkoutpage.com, 2026) | no: package + steps |
| googleplay | Google Play | one-time registration fee, amount to check | check | no: paid -> stop |

A platform with a start fee or a commission is a paid action (§2.1). Платформа з платою чи комісією — платна дія.

`targets(root, title) -> (keys, unmatched)`: GitHub always first; Chumak's direction 4 places matched by name to the
table; Chumak places without a card go to `unmatched` ("розмісти вручну").

## 5. Listing package / Пакет розміщення

`listing(say, title, facts, platform) -> dict`: the model (JSON, up to 2 attempts) writes `name`, `short` (<= 80
chars), `description`, `tags` (<= 10), `whats_new`. Too long fields are cut at a word. Price is never from the model:
"вирішує Микола". Numbers not in the facts -> `check`. No model answer -> fallback from the first README paragraph,
marked. `prepare(root, name, platform, say)` writes `outbox\kharakternyk\<slug>\<platform>\listing.md` and `steps.md`
(Mykola's steps: account, terms, upload, price) and returns the actions of that platform.

## 6. Gate / Ворота

`Action(kind, platform, what, amount=None, currency="", to="", recurring="", commission="")`, kinds: `publish`,
`pay`, `account`, `terms`, `sign`, `tax_submit`. `gate(action, confirm=None, root=None) -> Decision(status, text)`:
- `account`, `terms`, `sign`, `tax_submit` -> `mykola` (confirm is not even called);
- paid (`pay`, an amount > 0, `recurring` or `commission`) -> unknown amount: `stopped`; no confirm: `stopped`;
  two confirms, both yes -> `allowed`; any no -> `stopped`. Each question shows what, amount, currency, to whom,
  repeats; the second says "(2 з 2)";
- free `publish` -> one confirm; none -> `stopped`.
Every `stopped` and `mykola` is written into `waiting.md` (no duplicates); every decision into `journal.jsonl`
(through `redact`). Approvals of paid actions go to `approvals.jsonl`.

## 7. Publishing / Публікація

`publish(root, name, platform, confirm=None, http=None, say=None)`: prepare the package, then the gate. Only
`github` is automatic: repository from `kharakternyk.json` in the project folder (`{"github_repo": "owner/name"}`),
token from `os.environ["DANTE_GITHUB_TOKEN"]`; no repository or no token -> `stopped` with what to set. HTTP is
`http(method, url, headers, body) -> (status, json)`, passed in by tests. Success writes `published.json` (platform,
url, repo, tag). Other platforms -> `manual` with `steps.md`. Лише GitHub — автоматично; решта — пакет і кроки.

## 8. Watch and improvements / Супровід і пропозиції

`watch(root, name, fetch=check_url, http=None, say=None)`: for every record in `published.json`: link status; for
GitHub the sum of asset downloads (public API). Snapshot appended to `watch.jsonl`, compared with the previous one
(delta). Improvements: deterministic ones from readiness gaps and stats (dead link, no downloads in two snapshots,
missing screenshots...) plus up to 3 from the model marked "пропозиція моделі"; model numbers not in the data are
dropped into "Check". Runs as `kharakternyk.bat watch [проєкт]` (Windows Task Scheduler, weekly — Mykola's choice).

## 9. Bookkeeping and business calculation / Бухгалтерія і бізнес-розрахунок (`dante/kharakternyk_money.py`)

- Ledger `C:\DANTE\money\ledger.jsonl`: `add_entry(root, kind, amount, currency, source, project, note, day, doc)`;
  kind `дохід`/`витрата` (also `income`/`expense`), amount > 0 with at most 2 decimals (Decimal), currency UAH, USD,
  EUR, date not in the future. Wrong input -> `ValueError` with a Ukrainian message. Notes pass `redact`.
- `entries(root)` also reads `wallet.jsonl` (paid model spends, USD) as expenses: nothing paid is hidden.
- Exchange rate: the official NBU rate on the day of receipt (`nbu_rate(currency, day, fetch)`), cached in
  `money\rates.json`; no rate -> the entry is listed as "курс не знайдено" and is not counted in UAH totals.
- Taxes for FOP group 3, 2026 (checked by Claude on 2026-12-20, buhplatforma.com.ua citing DPS, 29.12.2025):
  single tax 5% (3% with VAT), military levy 1% of income, minimum ESV 1902.34 UAH per month (22% of the minimum
  wage 8647 UAH), income limit 10 091 049 UAH. `money\tax-rates.json` can replace them for a new year. Other groups:
  no calculation, "ставки не внесено — звір із бухгалтером". The FOP group comes from `money\settings.json`; if it is
  not set, the estimate is for group 3 and says so. Every tax figure is labelled "ОЦІНКА — звір із чинними ставками".
- `quarter_summary`, `tax_estimate`, `unit_economics(price, commission_pct, fixed_fee, processing_pct,
  processing_fixed, tax_pct)` (net per sale), `breakeven(monthly_costs, net_per_sale)` (sales per month, rounded up).
- `money_report(root, year, quarter, rate)` -> `outbox\kharakternyk-money.md`: summary first (voice of DANTE), income
  and expenses by project, tax estimate, a declaration draft with the numbers and deadlines to check (quarterly
  declaration within 40 days after the quarter — check), and Mykola's steps in the taxpayer's electronic cabinet
  (he signs and submits).

## 11. FOP: opening, reports, full tax tracking / ФОП: відкриття, звіти, повне стеження за податками (`dante/kharakternyk_fop.py`)

Mykola's clarification on 2026-12-20: "FOP reports and opening, and full tracking of taxes, in Ukraine and in the
whole world, entirely on him". Уточнення Миколи 20.12.2026: «звіти як ФОП і відкриття, а також повне стеження за
податками повністю на ньому, і в Україні, і в цілому світі».

The law requires Mykola's own signature (Diia.Pidpys or a qualified e-signature) for registering a FOP and for every
declaration, so Kharakternyk does everything up to the signature and stops with "what to sign and where".
Закон вимагає підпису самого Миколи (Дія.Підпис або КЕП), тож Характерник робить усе до підпису і зупиняється з
описом, що підписати й де.

- `opening_plan(about="")` -> steps to open a FOP through Diia (free state registration; the single-tax application
  can be filed together; KVED proposals for software, e.g. 62.01 and 58.29, to check in the classifier; a business
  account and a currency account for income from abroad). Each step says who does it: `Характерник` (prepared) or
  `Микола` (signs, submits). `prepare_opening(root, about)` writes `outbox\kharakternyk\fop\opening.md`.
  No personal data is stored: name, tax number and passport stay blank placeholders that Mykola fills in Diia.
- `tax_calendar(year, group=3)` -> deadlines with the source: quarterly declaration within 40 days after the quarter,
  single tax and military levy within 10 days after that (DPS Kherson leaflet, checked 2026-12-20), ESV for oneself
  by the 20th of the month after the quarter (to check). A deadline on Saturday or Sunday moves to Monday (to check:
  public holidays). Every item: `date`, `what`, `who` (`Микола` signs and submits), `source`, `check=True`.
- `upcoming(today, days=45, group=3)` -> deadlines in the window, sorted, with days left: used by the report, the chat
  and the daily run as reminders.
- `declaration_draft(root, year, quarter, rate)` -> `outbox\kharakternyk\fop\declaration-<year>-Q<q>.md`: income
  with the cumulative total since the start of the year (the declaration is cumulative), tax estimate, the boxes to
  fill, deadlines, and Mykola's steps in the taxpayer's electronic cabinet (he signs and submits).
- `WORLD` -> notes for income from abroad, each marked "звірити": foreign currency income counts at the NBU rate on
  the day it arrives; foreign platforms may ask for a tax form (for example W-8BEN for US platforms), signing it is
  Mykola's step; who pays the buyer's VAT or sales tax depends on the platform, check on its page.
- `watch_sources(root, fetch_text)` -> official sources (Tax Code on zakon.rada.gov.ua, tax.gov.ua) are opened and
  their fingerprint compared with the previous run (`money\tax-watch.json`); a change is a signal "звір ставки й
  строки", never a new rate by itself.

## 12. Own window and conversation / Окреме вікно й розмова (`dante/kharakternyk_chat.py`)

Mykola: "he is part of DANTE and must have a separate window like Chumak; both must talk as well as you do".
Микола: «він частина Данте і має мати окреме вікно, як і Чумак; обоє мають спілкуватися як і ти, не гірше».

- The shared role-window engine built with Chumak (spec chumak §6) is reused: `dante/role_chat.py`,
  `webform.ROLE_WINDOWS["kharakternyk"]`, page `/role/kharakternyk`, `/api/role/kharakternyk/history|report|ask|run`,
  the dashboard's token, Origin and Host checks. The "build a report" button calls `kharakternyk.run(project, about)`.
- `kharakternyk_chat.evidence(root)`: FRESH facts computed by code in front of every question — the report, the money
  report, the apps report, what waits for Mykola and the next tax deadlines. The model explains numbers and never
  computes taxes itself; `RULES` say so, and that everything paid, signed, submitted or published is Mykola's.
- The chat never acts. It may suggest a command, which asks for confirmation itself.
- Honest limit: free models talk worse than Claude; what is done to come closer is listed in the handoff.

## 14. App maintenance / Супровід застосунків (`dante/kharakternyk_apps.py`)

Mykola on 2026-12-20: "maintenance of these three and of all next apps" (Poruch, PolyChat, ЖДУН 1).
Микола 20.12.2026: «супровід і цих трьох, і всіх наступних застосунків».

- List `C:\DANTE\apps\apps.json` (key, name, store, package, version, last_update); the first run writes the three
  known apps; `add_app(root, name, package)` adds the next one without duplicates (package checked by its form).
- Data only from free exports Mykola downloads from Play Console into `apps\<key>\reviews|crashes|stats` (CSV,
  UTF-16 or UTF-8). No data -> the report says what to download and where; nothing is invented.
- Reviews: count, average, stars, unanswered low reviews; reply DRAFTS by the model (up to 350 characters — to
  check), numbers or dates not in the review are flagged. Mykola publishes them.
- Crashes: grouped by a normalised signature; every NEW group becomes one Master fix ticket in `master\fixes`
  (same format as `master.submit_fix`), once; optionally a Railway task text.
- Installs from the statistics export. Update plan per app (crashes, reviews, missing package name, last update
  older than 60 days) and "what to press in Play Console" (signing key, release, rollout are Mykola's).
- Every app that needs a store action puts a `store_publish` action through the gate -> Mykola's step in waiting.md.
- `kharakternyk.bat застосунки`, `kharakternyk.bat застосунок-додати назва [пакет]`,
  `daily_agents main kharakternyk-apps`.

## 13. Files and entry points / Файли й запуск

- `dante/kharakternyk.py`, `dante/kharakternyk_money.py`, `dante/kharakternyk_cabinet.py`, `dante/kharakternyk_cabinet_sim.py` (§16); `kharakternyk.bat` at the repository root.
- `python -m dante.kharakternyk [проєкт]` (report: analysis, targets, packages, stops, money summary);
  `publish <проєкт> <платформа>`; `watch [проєкт]`; `дохід|витрата <сума> <валюта> <джерело> [--project] [--note]
  [--date]`; `гроші [рік] [квартал]`; `ціна <ціна> <платформа> [--costs N] [--tax P]`.
- `dante.daily_agents main kharakternyk [проєкт]` and `kharakternyk-watch [проєкт]` (not part of the daily `all`).
- Web dashboard: card "Характерник" (`reports_data()["kharakternyk"]`), role row.
- `kharakternyk.bat fop` (opening plan), `kharakternyk.bat календар`, `kharakternyk.bat декларація [рік] [квартал]`,
  `kharakternyk.bat податки-стеження`.
- Window `/role/kharakternyk` (spec §12); `dante/kharakternyk_apps.py` (spec §14).
- `voice.ROLES["kharakternyk"]`; `dante/kermanych_knowledge.md` mentions Kharakternyk (still within 3000 characters).

## 15. Brought to working order, 2026-12-29 / Доведено до робочого стану, 29.12.2026

Mykola: "bring the Kharakternyk to the ideal". What did not work and is fixed (tests: `tests/test_kharakternyk_ideal.py`):
Микола: «характерника до ідеала». Що не працювало і виправлено:

1. **False "secrets" in real code.** The scan matched code like `token = os.environ.get(...)`, so the readiness check
   of DANTE itself always had 10 blockers and publishing DANTE always stopped. `SCAN_RE` counts a name=value pair only
   when the value looks like a key (12+ chars, a digit and a letter, one line); key-like strings in test files are a
   warning to check, not a blocker; tool caches (`.pytest_cache` and the like) are skipped. `redact()` stays broad.
   **Хибні «секрети»:** власний код Данте більше не блокує публікацію; ключі в тестах — «перевірити», не блокер.
2. **Tiny paid spends were hidden.** Each wallet call (fractions of a cent) was rounded to 0.00 and dropped; now they
   are summed exactly per day and provider and rounded UP to a cent, with the exact sum in the note.
   **Дрібні платні витрати** тепер підсумовуються за день і не зникають.
3. **2027 rates.** From 2027-01-01 every tax estimate would stop. The 2027 table (minimum wage 9546, subsistence 3691,
   ESV 2100.12, limits 1 594 182 / 7 961 364 / 11 140 182) is checked by Claude on 2026-12-29 in two sources and by
   the table's own formulas, but it is a PROPOSAL: it is used only after Mykola confirms it in the console with
   `kharakternyk.bat ставки 2027`, which writes `money\tax-rates-2027.json` with the date of his check. Tables are
   per year now, so the 2026 declaration (due February 2027) keeps the 2026 rates. The same command clears a stop
   caused by a changed official source once Mykola has checked the rates.
   **Ставки 2027** підготовлено; діють лише після підтвердження Миколи командою `ставки 2027`.
4. **Robot pages are not law changes.** If a law page had "Редакція від …" and now does not (a robot check, half a page),
   it counts as "did not open", not as a change that stops the estimates.
5. **Fresh money in the chat.** Before every question the window gets the ledger totals computed by code right now
   (quarter and year, no network: exchange rates only from the cache) and the apps list, not only an old report.
6. **Clear publishing result:** HTTP 401/403/404/422 from GitHub are explained (422: the tag exists, raise VERSION);
   the result says how many build files were uploaded and which failed, or that there was no build.
7. `kharakternyk.bat` opens the report in the real DANTE root (`DANTE_ROOT` or the folder above the repository), not
   always `C:\DANTE`.

Not changed here (shared with Chumak): `webform.py`, `daily_agents.py`, `voice.py`, `role_chat.py`.
Тут не змінено спільних із Чумаком файлів.

## 16. Electronic Cabinet SIMULATOR, 2026-12-29 / СИМУЛЯТОР Електронного кабінету, 29.12.2026

Mykola: "let him file in the simulator already, and when he is ideal he will file with the tax service and keep the
books"; "high control over him, because it is money and he will see my cards". Tests: `tests/test_kharakternyk_cabinet.py`.
Микола: «Хай подає в симуляторі уже, а як буде ідеальним то подаватиме в податковій і робитеме облік»; «Контроль
високий над ним, бо то кошти, і він бачитиме мої карти».

- `dante/kharakternyk_cabinet_sim.py` — a local simulator of the Electronic Cabinet, no network, no signature. It takes
  the FOP single tax declaration (form F0103309, Minfin order No 578 of 19.06.2015 as amended by order No 57 of
  31.01.2025; source and row formulas in the module docstring) for group 3, checks it like the cabinet would
  (form code, simulator mark, type, period ended, RNOKPP control digit if given, rows 05-25 arithmetic in whole kopecks
  computed independently, rows 13/24 against the previous registered declaration of the year, the running total does
  not go down, the group 3 limit (excess only in row 07), annex 1 (ESV) only and always with the year declaration with
  bases not below the minimum wage, a repeated "звітна", "звітна нова" only before the deadline, a late filing noted)
  and answers with receipt No 1 and receipt No 2 (registered / not accepted with reasons). Journal:
  `money\cabinet-sim\journal.jsonl`, receipts `money\cabinet-sim\receipts\`. Every receipt, journal line and report
  says SIMULATOR. Not yet: groups 1-2, the amending declaration, annex 2, holidays; the XML schema of F0103309 is not
  reproduced, only the form's rows and checks.
- `dante/kharakternyk_cabinet.py` — builds the declaration from the ledger (running total, NBU rate, VAT -> row 05 at
  3%, otherwise row 06 at 5%, over the limit -> row 07 at 15%, annex 1 at the minimum base for each month since
  `fop_registered` in `money\settings.json`), cross-checks rows 12 and 23 with `tax_estimate` (two ways), asks Mykola's
  yes, files to the simulator, reads receipt No 2, reconciles the receipt with what was sent and with the books now,
  writes `outbox\kharakternyk\fop\simulator-<рік>-Q<квартал>.md` and the journal. A missing rate, unconfirmed rates
  of the year or a mismatch -> nothing is filed.
- Real filing is only DESIGNED: `RealCabinetTransport` is the place for an F0103309 file signed with Mykola's KEP and
  sent to cabinet.tax.gov.ua; its `submit()` always refuses, and `file()` with any real transport only prepares the
  declaration and says "sign and submit it yourself". Signing and submitting are always Mykola's.
- Control: every filing, even to the simulator, needs Mykola's "так" in the console (`kharakternyk.bat симулятор
  подати [рік] [квартал] [--нова]`; journal: `kharakternyk.bat симулятор`); `redact()` now also masks card data
  everywhere it is used (ledger, journals, receipts, reports): a card number (13-19 digits passing Luhn) keeps its last
  4 digits, an IBAN the country and the last 4, CVV/CVC/PIN values become `***`; RNOKPP in the simulator journal keeps
  only the last 4 digits. No transport has a way to pay, move money or write to a bank; a test checks that no
  Kharakternyk module holds a card-like number.
- Керування: кожне подання, навіть у симулятор, — лише з «так» Миколи в консолі; картки масковано до 4 останніх цифр,
  CVV/PIN — `***`; справжнє подання лише спроєктовано, підпис КЕП і подання — завжди Микола.
