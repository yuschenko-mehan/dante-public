# EN: Task B of the 2026-12-20 plan: self-heal checks the same pytest set as CI, so a red pytest-style test
#     (a plain function, invisible to `unittest discover`) blocks integration.
# UA: Задача B плану 20.12.2026: самолікування перевіряє той самий набір pytest, що й CI, тож червоний тест у
#     стилі pytest (звичайна функція, невидима для `unittest discover`) зупиняє вбудовування.
from dante import autofix


def _engine(tmp_path, tests):
    eng = tmp_path / "engine"
    (eng / "tests").mkdir(parents=True)
    for name, text in tests.items():
        (eng / "tests" / name).write_text(text, encoding="utf-8")
    return eng


def test_red_pytest_function_blocks(monkeypatch, tmp_path):
    eng = _engine(tmp_path, {"test_ok.py": "def test_ok():\n    assert True\n",
                             "test_bad.py": "def test_pytest_style_red():\n    assert 1 == 2\n"})
    monkeypatch.setattr(autofix, "ENGINE", eng)
    ok, tail = autofix._suite()
    assert not ok
    assert "test_pytest_style_red" in tail


def test_green_set_passes(monkeypatch, tmp_path):
    eng = _engine(tmp_path, {"test_ok.py": "def test_ok():\n    assert True\n"})
    monkeypatch.setattr(autofix, "ENGINE", eng)
    assert autofix._suite()[0]


def test_only_known_old_failure_does_not_block(monkeypatch, tmp_path):
    eng = _engine(tmp_path, {"test_old.py": "def test_file_that_is_shown_and_protected_does_not_crash():\n"
                                            "    assert False\n"})
    monkeypatch.setattr(autofix, "ENGINE", eng)
    assert autofix._suite()[0]


def test_nothing_collected_is_not_green(monkeypatch, tmp_path):
    eng = _engine(tmp_path, {"helper.py": "X = 1\n"})
    monkeypatch.setattr(autofix, "ENGINE", eng)
    assert not autofix._suite()[0]


def test_command_matches_ci(tmp_path):
    eng = tmp_path / "e"
    (eng / "tests").mkdir(parents=True)
    (eng / "dante").mkdir()
    (eng / "dante" / "test_testers.py").write_text("", encoding="utf-8")
    cmd = autofix._suite_command(eng)
    assert cmd[1:3] == ["-m", "pytest"]
    assert "tests" in cmd and "dante/test_testers.py" in cmd
    assert "dante/test_kermanych_route.py" not in cmd          # missing here / тут немає
    assert cmd[cmd.index("--deselect") + 1].endswith("test_file_that_is_shown_and_protected_does_not_crash")
