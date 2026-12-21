# EN: Shared test setup. Tests must not depend on the author's switches in the repository root and must not
#     write into it. contest.json (contest of models) is committed with "enabled": true, and the live PC keeps
#     its own critic.json and contest-usage.json there. With the contest switched on, `dante run` skipped the
#     model it was given and ran a contest of real models instead, so the old smoke test
#     test_file_that_is_shown_and_protected_does_not_crash failed ("winner None") and every run wrote a line
#     into contest-usage.json. Here every test sees the defaults (contest off, critic on) and writes the
#     contest usage into its own temporary folder. A test that passes its own path still gets that path.
#     Second: on the PC a pytest run started as administrator left %TEMP%\pytest-of-<user> owned by the
#     administrator, and every later tmp_path test failed. Unless --basetemp is given, the temporary folders go
#     to .pytest-tmp next to the repository (ignored by git). DANTE_PYTEST_BASETEMP=off keeps pytest's default.
# UA: Спільне налаштування тестів. Тести не залежать від перемикачів автора в корені репозиторію і нічого туди
#     не пишуть. contest.json (конкурс моделей) закомічено з "enabled": true, а живий ПК тримає там свої
#     critic.json і contest-usage.json. З увімкненим конкурсом `dante run` пропускав дану модель і запускав
#     конкурс справжніх моделей, тому старий димовий тест падав («winner None»), а кожен прогін дописував
#     рядок у contest-usage.json. Тут кожен тест бачить типові значення (конкурс вимкнено, Критик увімкнено) і
#     пише облік конкурсу у свою тимчасову теку. Тест, що передає свій шлях, отримує саме його.
#     Друге: на ПК прогін pytest від адміністратора лишив %TEMP%\pytest-of-<user> у власності адміністратора, і
#     всі наступні тести з tmp_path падали. Якщо --basetemp не задано, тимчасові теки йдуть у .pytest-tmp поруч
#     із репозиторієм (git їх ігнорує). DANTE_PYTEST_BASETEMP=off лишає типову поведінку pytest.
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent


def pytest_configure(config):
    if os.environ.get("DANTE_PYTEST_BASETEMP", "").strip().lower() == "off":
        return
    if getattr(config.option, "basetemp", None):
        return
    if hasattr(config, "workerinput"):  # pytest-xdist worker: the controller already chose / вже вибрано
        return
    parent = ROOT / ".pytest-tmp"
    parent.mkdir(exist_ok=True)  # pytest creates only the last folder / pytest створює лише останню теку
    config.option.basetemp = str(parent / "run")


@pytest.fixture(autouse=True)
def _isolate_author_switches(tmp_path_factory, monkeypatch):
    from dante import contest_run, gui_logic

    state = tmp_path_factory.mktemp("author-switches")
    monkeypatch.setattr(gui_logic, "CONTEST_FILE", state / "contest.json")
    monkeypatch.setattr(gui_logic, "CRITIC_FILE", state / "critic.json")
    monkeypatch.setattr(contest_run, "USAGE_FILE", state / "contest-usage.json")
    yield
