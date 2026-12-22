# EN: Railway answers (PC check 2026-12-22): ``` wrappers never reach files, a cut-off answer is rejected,
#     non-Python files are accepted, and a big engine file is shown WHOLE and changed by SEARCH/REPLACE hunks
#     (before, the model saw only the first 24 000 characters and rewrote the file from them).
# UA: Відповіді Залізниці (перевірка на ПК 22.12.2026): обгортки ``` не потрапляють у файли, обірвана відповідь
#     відкидається, файли не на Python приймаються, а великий файл рушія модель бачить ЦІЛКОМ і змінює шматками
#     SEARCH/REPLACE (раніше бачила лише перші 24 000 символів і переписувала файл з них).
from types import SimpleNamespace

import pytest

from dante import relay, train

F = "`" * 3


@pytest.mark.parametrize("answer", [
    f"{F}python\nimport os\nX = 1\n{F}",
    f"Ось код:\n{F}Python3\nimport os\nX = 1\n{F}\nГотово.",
    f"{F}\nimport os\nX = 1\n{F}",
    f"{F}py\r\nimport os\r\nX = 1\r\n{F}\r\n",
    "import os\nX = 1\n",
    f"import os\nX = 1\n{F}\n",
])
def test_fences_never_reach_the_file(answer):
    code, problem = train._code_from_answer(answer, "m.py")
    assert problem == ""
    assert F not in code
    assert code == "import os\nX = 1\n"


def test_cut_off_answer_is_rejected():
    code, problem = train._code_from_answer(f"{F}python\nimport os\ndef f(:\n    re", "m.py")
    assert code == "" and "обірвана" in problem


def test_block_in_the_file_language_wins():
    answer = f"{F}bash\ncargo test\n{F}\n{F}rust\npub fn add(a: i32, b: i32) -> i32 {{ a + b }}\n{F}"
    code, _ = train._code_from_answer(answer, "src/lib.rs")
    assert code.startswith("pub fn add")


def test_non_python_code_is_code():
    assert train._looks_like_code("pub fn add(a: i32, b: i32) -> i32 { a + b }\n", "lib.rs")
    assert not train._looks_like_code("Ось ваш код, будь ласка, перевірте його\n", "m.py")


class _FakeLLM:
    answers: list = []
    prompts: list = []

    def __init__(self, p, s):
        pass

    def complete(self, system, user, **kw):
        _FakeLLM.prompts.append(user)
        return SimpleNamespace(content=_FakeLLM.answers.pop(0), latency_s=0.1)


@pytest.fixture
def rail(monkeypatch, tmp_path):
    monkeypatch.setattr(train, "PROJ", tmp_path / "projects")
    monkeypatch.setattr(train, "OUT", tmp_path / "outbox")
    monkeypatch.setattr(train, "OpenAICompatibleLLM", _FakeLLM)
    _FakeLLM.answers, _FakeLLM.prompts = [], []
    s = SimpleNamespace(providers=[SimpleNamespace(name="t1", base_url="https://example.invalid/v1")])
    return s, tmp_path


def test_worker_saves_clean_code(rail):
    s, tmp = rail
    _FakeLLM.answers = [f"{F}python\nimport os\n\n\ndef separator():\n    return os.sep\n{F}"]
    task = {"id": "w1", "steps": [{"id": "code", "out": "m.py", "user": "зроби"}]}
    train.make_worker(s, task)("code", ["t1"])
    assert F not in (tmp / "projects" / "w1" / "m.py").read_text(encoding="utf-8")


def test_worker_refuses_cut_off_answer(rail):
    s, tmp = rail
    _FakeLLM.answers = [f"{F}python\nimport os\n\ndef f():\n    return os.s"]
    task = {"id": "w2", "steps": [{"id": "code", "out": "m.py", "user": "зроби"}]}
    with pytest.raises(relay.QuotaExhausted):
        train.make_worker(s, task)("code", ["t1"])
    assert not (tmp / "projects" / "w2" / "m.py").exists()


def test_big_engine_file_is_shown_whole_and_patched(rail):
    s, tmp = rail
    body = "".join(f"def f{i}():\n    return {i}\n\n\n" for i in range(1500))   # ~40 000 characters
    src = tmp / "engine.py"
    src.write_text(body + "def last_one():\n    return 'old'\n", encoding="utf-8")
    assert len(src.read_text(encoding="utf-8")) > 24000
    _FakeLLM.answers = ["<<<<<<< SEARCH\ndef last_one():\n    return 'old'\n=======\n"
                        "def last_one():\n    return 'new'\n>>>>>>> REPLACE\n"]
    task = {"id": "w3", "src": str(src), "target": str(src),
            "steps": [{"id": "code", "out": "engine.py", "user": "заміни old на new"}]}
    train.make_worker(s, task)("code", ["t1"])
    assert "return 'old'" in _FakeLLM.prompts[0]            # EN: the end of the file was shown / UA: кінець показано
    out = (tmp / "projects" / "w3" / "engine.py").read_text(encoding="utf-8")
    assert out == body + "def last_one():\n    return 'new'\n"   # EN: nothing lost / UA: нічого не втрачено


def test_patch_that_does_not_apply_is_rejected(rail):
    s, tmp = rail
    src = tmp / "engine.py"
    src.write_text("def g():\n    return 1\n" * 1000, encoding="utf-8")
    _FakeLLM.answers = ["<<<<<<< SEARCH\nnot in the file\n=======\nx = 1\n>>>>>>> REPLACE\n"]
    task = {"id": "w4", "src": str(src), "steps": [{"id": "code", "out": "engine.py", "user": "зміни"}]}
    with pytest.raises(relay.QuotaExhausted):
        train.make_worker(s, task)("code", ["t1"])
    assert not (tmp / "projects" / "w4" / "engine.py").exists()


def test_small_engine_file_still_rewritten_whole(rail):
    s, tmp = rail
    src = tmp / "small.py"
    src.write_text("def g():\n    return 1\n", encoding="utf-8")
    _FakeLLM.answers = [f"{F}python\ndef g():\n    return 2\n\n\ndef h():\n    return 3\n{F}"]
    task = {"id": "w5", "src": str(src), "steps": [{"id": "code", "out": "small.py", "user": "зміни"}]}
    train.make_worker(s, task)("code", ["t1"])
    assert "SEARCH" not in _FakeLLM.prompts[0].split("```")[-1]
    assert (tmp / "projects" / "w5" / "small.py").read_text(encoding="utf-8").startswith("def g():\n    return 2")
