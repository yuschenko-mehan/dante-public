# Graph Report - dante  (2026-11-30)

## Corpus Check
- 139 files · ~85,358 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 49 file(s) not represented in the graph (top: .bat 25, .cmd 13, .toml 5)
- WARNING: 49 of 206 files seen (24%) have no supported extractor and are missing from this graph entirely. It may look complete while representing only part of the codebase.

## Summary
- 1885 nodes · 3933 edges · 140 communities (69 shown, 71 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 240 edges (avg confidence: 0.87)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `10fef9f5`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- ModelsWindow
- make_plan
- roles.py
- pathlib
- NetPulseTest
- LLMResponse
- FakeLLM
- test_smoke.py
- model_watch.py
- hardware.py
- ProgressWindow
- gui_logic.py
- Settings
- re
- subprocess
- critic.py
- time
- collector.py
- test_progress.py
- Clock
- screen_read.py
- fonts.py
- FakeLook
- AssignTest
- models_hub.py
- daily.py
- PlanTest
- GithubWindow
- _cmd_run
- eta.py
- test_mission_fast.py
- TestCli
- run_task
- panel.py
- models_ui.py
- updater.py
- argparse
- test_academy.py
- TestRelease
- progress_window.py
- DANTE 0.1 — етап 1 (скелет)
- contrast
- publish
- _run_one
- _cmd_collect
- FakeRun
- MultiLLM
- perf.py
- run_window_checks
- StoreTest
- cli.py
- Tooltip
- main
- test_screen_read.py
- ThemeModes
- progress.py
- look
- TextsTest
- PanelPost
- PlanTest
- .test_nobody_passed_root_unchanged
- FilesTest
- ReviewFindingsTest
- Contrast
- KeysTest
- ResumeTest
- _make_llm
- IdleSettingsTest
- .tick
- enable
- TestEta
- SecretsTest
- TestRolesFile
- WatchdogTest
- status_html
- FakePost
- e
- TestChoice
- RunTest
- TestKeys
- ReviewFindingsTest
- UseTest
- main
- watchdog_logic.py
- ModeTest
- FakeLLM
- TestPanel2
- shutil
- PaletteTest
- mission_plan.py
- json
- test_progress_window.py
- github_pub.py
- T
- capacity.py
- make_handler
- gui_github.py
- ui_theme.py
- test_hardware.py
- NamesTest
- TestRules
- MetricsTest
- RunTest
- SingleInstance
- time
- TestParseEdits
- dante_args
- FinishTest
- CriticTest
- Settings
- clamp_pos
- HubInSettingsTest
- SourcesTest
- Move
- BiosTest
- context_menu
- ParseTest
- DiffTest
- t
- edit_event

## God Nodes (most connected - your core abstractions)
1. `t()` - 77 edges
2. `Settings` - 56 edges
3. `run_task()` - 44 edges
4. `Workspace` - 38 edges
5. `AuditLog` - 34 edges
6. `load_settings()` - 33 edges
7. `e()` - 33 edges
8. `Wallet` - 25 edges
9. `LLMResponse` - 25 edges
10. `ModelsWindow` - 24 edges

## Surprising Connections (you probably didn't know these)
- `TestRouting` --uses--> `Settings`  [INFERRED]
  tests/test_routing_live.py → dante/config.py
- `LoopLessonsTest` --uses--> `AuditLog`  [INFERRED]
  tests/test_lessons_loop.py → dante/audit.py
- `TestLoopUsesMap` --uses--> `Settings`  [INFERRED]
  tests/test_codemap.py → dante/config.py
- `LoopLessonsTest` --uses--> `Settings`  [INFERRED]
  tests/test_lessons_loop.py → dante/config.py
- `ZeroTestsTest` --uses--> `Settings`  [INFERRED]
  tests/test_lessons_loop.py → dante/config.py

## Import Cycles
- 2-file cycle: `dante/config.py -> dante/models_hub.py -> dante/config.py`

## Communities (140 total, 71 thin omitted)

### Community 1 - "make_plan"
Cohesion: 0.24
Nodes (4): make_plan(), Plan, Step, WindowLogicTest

### Community 2 - "roles.py"
Cohesion: 0.09
Nodes (15): can_become(), components(), get_role(), _get_role_dict(), load_role(), load_roles(), menu_text(), name() (+7 more)

### Community 5 - "LLMResponse"
Cohesion: 0.06
Nodes (13): Provider, wallet_summary(), LLMResponse, BudgetError, build_llm_with_wallet(), call_cost_usd(), estimate_tokens(), PaidLLM (+5 more)

### Community 6 - "FakeLLM"
Cohesion: 0.16
Nodes (6): FakeLLM, execute_plan(), map_project(), block(), TestArchitect, TestLoop

### Community 7 - "test_smoke.py"
Cohesion: 0.08
Nodes (11): AgentRun, CodexAgent, GeminiAgent, make_agent(), _extract_json(), FakeAgent, GeminiAgentTest, ProtectedContextFileTest (+3 more)

### Community 8 - "model_watch.py"
Cohesion: 0.11
Nodes (11): build_prompt(), default_sources(), diff(), load_snapshot(), parse_openai_list(), parse_openrouter(), parse_reply(), run_watch() (+3 more)

### Community 10 - "hardware.py"
Cohesion: 0.31
Nodes (10): bios_power_guide(), collect(), collect_command(), forecast(), Forecast, Guide, report(), summarize() (+2 more)

### Community 12 - "gui_logic.py"
Cohesion: 0.14
Nodes (13): agent_id(), agent_labels(), help_text(), latest_audit(), load_state(), make_desktop_shortcut(), save_state(), set_contest() (+5 more)

### Community 13 - "Settings"
Cohesion: 0.13
Nodes (6): project_sources(), edit(), FakeLLM, LoopLessonsTest, StepContextTest, TimeoutTreeTest

### Community 14 - "re"
Cohesion: 0.14
Nodes (9): add(), _clean_text(), guess_tags(), load(), relevant(), render(), save(), _validate_date() (+1 more)

### Community 15 - "subprocess"
Cohesion: 0.18
Nodes (8): ask(), enable_autostart(), main(), make_shortcut(), gpu_temp(), _kill_tree(), fake_runner(), TestPultEta

### Community 16 - "critic.py"
Cohesion: 0.06
Nodes (10): pick_contestants(), should_contest(), best(), critic_prompt(), _extract_first_json(), parse_critic(), rank_solutions(), ContestTest (+2 more)

### Community 17 - "time"
Cohesion: 0.15
Nodes (10): acquire(), release(), log(), main(), mtime(), pid_alive(), read_pid(), restart_pult() (+2 more)

### Community 18 - "collector.py"
Cohesion: 0.16
Nodes (10): Block, collect(), extract_blocks(), _is_path(), name_from_context(), assemble(), default_check(), from_text() (+2 more)

### Community 19 - "test_progress.py"
Cohesion: 0.10
Nodes (5): LiveAuditTest, ParseTest, PultIndicatorTest, ResultTest, TextTest

### Community 21 - "screen_read.py"
Cohesion: 0.11
Nodes (14): is_clock_line(), is_filename(), is_prose_line(), parse(), _academy(), ask(), teacher_prompt(), capture_command() (+6 more)

### Community 22 - "fonts.py"
Cohesion: 0.27
Nodes (4): choose(), download_opengost(), load_private_fonts(), main()

### Community 23 - "FakeLook"
Cohesion: 0.27
Nodes (4): fake_capture(), FakeLook, ReadTest, cap()

### Community 25 - "models_hub.py"
Cohesion: 0.14
Nodes (8): has_key(), load(), remove(), save(), set_key(), upsert(), validate(), PresetsTest

### Community 26 - "daily.py"
Cohesion: 0.43
Nodes (3): _load(), _save(), tick()

### Community 28 - "GithubWindow"
Cohesion: 0.14
Nodes (3): confirm_new_repo(), GithubWindow, open_console()

### Community 29 - "_cmd_run"
Cohesion: 0.15
Nodes (6): _cmd_run(), _run_one(), available(), context(), refresh(), TestWiring

### Community 30 - "eta.py"
Cohesion: 0.36
Nodes (4): _d(), estimate(), typical(), worst()

### Community 31 - "test_mission_fast.py"
Cohesion: 0.31
Nodes (4): events(), mission(), MissionFast, project()

### Community 32 - "TestCli"
Cohesion: 0.17
Nodes (4): fb(), fj(), TestCli, TestRunUpdate

### Community 33 - "run_task"
Cohesion: 0.07
Nodes (12): AuditLog, apply_hunks(), FileEdit, parse_edits(), parse_hunks(), run_task(), UnsafePathError, Workspace (+4 more)

### Community 34 - "panel.py"
Cohesion: 0.17
Nodes (4): check_token(), load_or_make_token(), make_token(), start()

### Community 35 - "models_ui.py"
Cohesion: 0.15
Nodes (8): fetch_models(), ping(), preset(), Preset, _request(), Row, rows(), suggest_name()

### Community 36 - "updater.py"
Cohesion: 0.05
Nodes (24): from_flash(), key_from(), need_crypto(), pick_drive(), to_flash(), usb_drives(), check(), due() (+16 more)

### Community 37 - "argparse"
Cohesion: 0.31
Nodes (3): log(), main(), main()

### Community 38 - "test_academy.py"
Cohesion: 0.10
Nodes (7): TestBriefing, Fake, go(), TestAcademy, TestSoloAttempts, BigMissionTest, LoopTest

### Community 40 - "progress_window.py"
Cohesion: 0.18
Nodes (8): _audit_events(), _crash_log(), load_pos(), main(), _read(), _result(), save_pos(), _tail()

### Community 41 - "DANTE 0.1 — етап 1 (скелет)"
Cohesion: 0.17
Nodes (10): DANTE 0.1 — етап 1 (скелет), ДАНТЕ, Що він робить, Як запустити, Як запустити тести, Моделі: Qwen, Gemini, Claude, Обмеження етапу 1, Перевірити, що все працює (+2 more)

### Community 42 - "contrast"
Cohesion: 0.29
Nodes (3): contrast(), _hex_to_rgb(), luminance()

### Community 43 - "publish"
Cohesion: 0.18
Nodes (9): ensure_gitignore(), _fallback(), find_tool(), github_user(), history_leaks(), make_texts(), publish(), run() (+1 more)

### Community 44 - "_run_one"
Cohesion: 0.27
Nodes (7): load_job(), process_once(), run_job(), _run_one(), _settled(), _single_instance(), safe_run()

### Community 47 - "MultiLLM"
Cohesion: 0.23
Nodes (5): MultiLLM, QuotaExhausted, Broken, TestMultiModel, complete()

### Community 48 - "perf.py"
Cohesion: 0.33
Nodes (6): _cmd_perf(), compare(), load_runs(), report(), stats(), summarize_run()

### Community 49 - "run_window_checks"
Cohesion: 0.29
Nodes (6): main(), run_unit_tests(), run_window_checks(), pump(), wait_done(), contrast_ratio()

### Community 51 - "cli.py"
Cohesion: 0.14
Nodes (15): build_parser(), _cmd_approve(), _cmd_bench(), _cmd_check(), _cmd_gui(), _cmd_history(), _cmd_idle(), _cmd_lesson() (+7 more)

### Community 52 - "Tooltip"
Cohesion: 0.15
Nodes (3): tip(), _TkWindow, Tooltip

### Community 53 - "main"
Cohesion: 0.24
Nodes (5): _connect(), NetPulse, wait_for_network(), main(), resume_interrupted()

### Community 56 - "progress.py"
Cohesion: 0.27
Nodes (9): bar_text(), detail_lines(), human_time(), Job, live_lines(), pult_text(), Status, status_from_log() (+1 more)

### Community 57 - "look"
Cohesion: 0.21
Nodes (3): look(), main(), VisionDefaultModel

### Community 59 - "PanelPost"
Cohesion: 0.10
Nodes (4): HttpTest, PanelPost, PureTest, setup_base()

### Community 61 - ".test_nobody_passed_root_unchanged"
Cohesion: 0.47
Nodes (3): make_root(), TestContest, run_one()

### Community 68 - "_make_llm"
Cohesion: 0.25
Nodes (5): _ask_yes(), _cmd_do(), _cmd_plan(), _cmd_publish(), _make_llm()

### Community 70 - ".tick"
Cohesion: 0.18
Nodes (4): idle_seconds(), job_lane(), say(), Scheduler

### Community 71 - "enable"
Cohesion: 0.29
Nodes (3): enable(), got(), hook_window()

### Community 77 - "status_html"
Cohesion: 0.15
Nodes (5): contest_enabled(), critic_enabled(), collect_state(), job_for_task(), status_html()

### Community 79 - "e"
Cohesion: 0.05
Nodes (14): assign(), finish(), Part, PartResult, run_parts(), run_single(), split_conflicts(), find() (+6 more)

### Community 81 - "RunTest"
Cohesion: 0.31
Nodes (3): fake_sources(), RunTest, critic()

### Community 87 - "main"
Cohesion: 0.17
Nodes (3): main(), TestPerf, TestCli

### Community 88 - "watchdog_logic.py"
Cohesion: 0.25
Nodes (3): allow_restart(), check(), overdue_jobs()

### Community 90 - "FakeLLM"
Cohesion: 0.17
Nodes (6): LLM, LLMError, FakeLLM, project(), run(), TestCriticLoop

### Community 101 - "shutil"
Cohesion: 0.06
Nodes (29): _age(), apply(), ask_critic(), Candidate, _protected(), referenced(), restore(), run() (+21 more)

### Community 105 - "mission_plan.py"
Cohesion: 0.29
Nodes (8): get_or_make(), _key(), MissionPlan, parse_steps(), plan_prompt(), render(), save(), step_task()

### Community 108 - "json"
Cohesion: 0.09
Nodes (14): call(), main(), _get_free_name(), handle_drop(), load_settings(), plan_load(), save_settings(), should_train() (+6 more)

### Community 110 - "github_pub.py"
Cohesion: 0.13
Nodes (8): commit_message(), files_to_publish(), find_secrets(), _is_excluded(), publish_commands(), readme_files(), repo_name(), scan_project()

### Community 112 - "capacity.py"
Cohesion: 0.06
Nodes (14): claude_percent(), parse_headers(), probe(), _to_int(), write_report(), apply_routing(), rank_models(), reorder() (+6 more)

### Community 113 - "make_handler"
Cohesion: 0.31
Nodes (6): make_handler(), _check_token(), do_GET(), do_POST(), _send_zero_length_response(), parse_task()

### Community 114 - "gui_github.py"
Cohesion: 0.14
Nodes (6): _load(), note_use(), run_contest(), used_today(), TestCliWiring, PlanTest

### Community 115 - "ui_theme.py"
Cohesion: 0.07
Nodes (14): day_palette(), _mix(), palette(), palette_for(), step(), ttk_theme(), value_from_x(), windows_is_light() (+6 more)

### Community 128 - "time"
Cohesion: 0.08
Nodes (17): _changed_paths(), _find_cli(), _find_codex(), _is_protected(), _npm_entry(), _reset(), run_agent_task(), _learn() (+9 more)

### Community 129 - "TestParseEdits"
Cohesion: 0.17
Nodes (3): patch(), TestHunks, TestParseEdits

### Community 132 - "dante_args"
Cohesion: 0.38
Nodes (4): dante_args(), InputError, _need_project(), State

### Community 135 - "Settings"
Cohesion: 0.11
Nodes (8): load_tasks(), run_bench(), summarize(), Settings, build_llm(), OpenAICompatibleLLM, _retry_after(), TestRateLimit

### Community 138 - "HubInSettingsTest"
Cohesion: 0.17
Nodes (5): hub_providers(), load_settings(), _load_toml(), with_hub(), HubInSettingsTest

### Community 152 - "t"
Cohesion: 0.12
Nodes (7): t(), ReportTest, TestCollector, TestUsage, TestCriticSwitch, SnapshotTest, PrefsTest

## Knowledge Gaps
- **71 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `t()` connect `t` to `make_plan`, `dante_args`, `LLMResponse`, `NetPulseTest`, `test_smoke.py`, `gui_logic.py`, `subprocess`, `Move`, `FakeLook`, `PlanTest`, `i18n.py`, `test_mission_fast.py`, `run_task`, `test_academy.py`, `PanelPost`, `.test_nobody_passed_root_unchanged`, `FakePost`, `RunTest`, `FakeLLM`, `TestPanel2`?**
  _High betweenness centrality (0.044) - this node is a cross-community bridge._
- **Are the 64 inferred relationships involving `t()` (e.g. with `.test_lesson_asked_once_before_attempt_1_and_used_in_every_prompt()` and `.test_lesson_is_capped()`) actually correct?**
  _`t()` has 64 INFERRED edges - model-reasoned connections that need verification._
- **Should `roles.py` be split into smaller, more focused modules?**
  _Cohesion score 0.09274193548387097 - nodes in this community are weakly interconnected._
- **Why does `run_task()` connect `run_task` to `time`, `LLMResponse`, `FakeLLM`, `Settings`, `test_smoke.py`, `Settings`, `e`, `time`, `cli.py`, `screen_read.py`, `FakeLLM`, `_cmd_run`?**
  _High betweenness centrality (0.030) - this node is a cross-community bridge._
- **Are the 11 inferred relationships involving `Settings` (e.g. with `run_agent_task()` and `run_bench()`) actually correct?**
  _`Settings` has 11 INFERRED edges - model-reasoned connections that need verification._
- **Should `pathlib` be split into smaller, more focused modules?**
  _Cohesion score 0.06845238095238096 - nodes in this community are weakly interconnected._
- **Why does `e()` connect `e` to `time`, `run_task`, `make_plan`, `models_ui.py`, `_make_llm`, `pathlib`, `.tick`, `Settings`, `model_watch.py`, `publish`, `gui_logic.py`, `ProgressWindow`, `_run_one`, `time`, `cli.py`, `main`?**
  _High betweenness centrality (0.027) - this node is a cross-community bridge._