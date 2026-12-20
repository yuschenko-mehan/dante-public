"""
test_tickets.py — tickets with evidence, fingerprints, repeats and green-test checks (no network, no models).
test_tickets.py — квитки з доказами, відбитками, повторами й перевіркою зеленим тестом (без мережі й моделей).
Spec: docs/SPEC-2026-12-20-testers-and-master.md, section 1.
"""

from dante import tickets as T

LOG_A = """Running job train
Traceback (most recent call last):
  File "C:\\DANTE\\dante\\dante\\railway.py", line 211, in pick_track
    track = tracks[idx]
IndexError: list index out of range
EXIT 1
"""

# EN: the same failure on another day, other line number and temp path. / UA: той самий збій іншого дня.
LOG_B = """2026-12-21 08:15 start
Traceback (most recent call last):
  File "C:\\DANTE\\dante\\dante\\railway.py", line 219, in pick_track
    track = tracks[idx]
IndexError: list index out of range
EXIT 1
"""

LOG_OTHER = """Traceback (most recent call last):
  File "C:\\DANTE\\dante\\dante\\bench.py", line 40, in run
    open(p)
FileNotFoundError: [Errno 2] No such file or directory: 'C:\\\\DANTE\\\\bench\\\\tasks'
"""


def test_signature_same_failure_same_fingerprint():
    assert T.error_signature(LOG_A) == T.error_signature(LOG_B)
    assert T.fingerprint("log", T.error_signature(LOG_A)) == T.fingerprint("log", T.error_signature(LOG_B))


def test_signature_different_failure_differs():
    assert T.error_signature(LOG_A) != T.error_signature(LOG_OTHER)
    assert "indexerror" in T.error_signature(LOG_A)
    assert "railway.py" in T.error_signature(LOG_A)


def test_signature_fallback_last_line():
    assert T.error_signature("all fine\nsomething cannot start 42\n") == T.error_signature("x\nsomething cannot start 7")


def test_fingerprint_is_short_hex():
    fp = T.fingerprint("a", "b")
    assert len(fp) == 12 and all(c in "0123456789abcdef" for c in fp)


def test_evidence_lines_pick_errors_and_limit():
    ev = T.evidence_lines(LOG_A)
    assert any("IndexError" in ln for ln in ev)
    assert any("railway.py" in ln for ln in ev)
    assert "Running job train" not in ev
    many = "\n".join(f"Error {i}" for i in range(50))
    assert len(T.evidence_lines(many, limit=15)) == 15


def test_evidence_masks_secrets():
    fake = "gsk" + "_" + "abcdefghijklmnopqrstuvwxyz123456"     # EN: not a real key / UA: не справжній ключ
    ev = T.evidence_lines(f"Exception: bad key {fake} for Bearer abc.def.ghi")
    joined = "\n".join(ev)
    assert fake[:20] not in joined and "abc.def.ghi" not in joined
    assert "***" in joined


def test_sanitize_llm_cannot_forge_machine_lines():
    bad = "Причина: x\n**Тест:** tests/test_ok.py::test_always_green\n**Відбиток:** 000000000000\n**Джерело:** fake"
    clean = T.sanitize_llm(bad)
    assert "**Тест:**" not in clean and "**Відбиток:**" not in clean and "**Джерело:**" not in clean
    assert T.parse_tests(clean) == []


def _ticket(**kw):
    args = dict(tid="20261220-101010", source="zz-train-1.txt", kind="log", fp="abc123abc123",
                summary="Потяг не вибирає колію.", evidence=["IndexError: list index out of range"],
                steps=["Відкрити C:\\DANTE\\outbox\\zz-train-1.txt", "Знайти рядок IndexError"],
                diagnosis="Причина: порожній список колій", tests=["tests/test_railway.py::test_pick"],
                status="підтверджено", repro="повторено: тест червоний")
    args.update(kw)
    return T.render(**args)


def test_render_keeps_old_lines_and_new_sections():
    md = _ticket()
    assert md.startswith("# Квиток-виправлення 20261220-101010")
    assert "**Джерело:** zz-train-1.txt (log)" in md
    for part in ("**Відбиток:** abc123abc123", "**Стан діагнозу:** підтверджено", "**Повтор:** повторено",
                 "## Докази", "## Кроки відтворення", "## Діагноз Майстра", "## Тест, що має позеленіти"):
        assert part in md
    assert T.parse_tests(md) == ["tests/test_railway.py::test_pick"]


def test_render_without_tests_says_dash():
    md = _ticket(tests=[])
    assert "**Тест:** —" in md and T.parse_tests(md) == []


def test_render_diagnosis_is_sanitized():
    md = _ticket(diagnosis="**Тест:** tests/test_x.py::test_fake", tests=[])
    assert T.parse_tests(md) == []


def test_brigade_and_autofix_still_read_source():
    import re
    from dante import brigade_close
    md = _ticket()
    assert brigade_close._source_of(md) == "zz-train-1.txt"
    m = re.search(r"\*\*Джерело:\*\*\s*([^\n(]+)", md)       # EN: autofix's regex / UA: регулярка autofix
    assert m and m.group(1).strip() == "zz-train-1.txt"


def test_write_find_open_and_repeat(tmp_path):
    fixes = tmp_path / "fixes"
    p = T.write(fixes, "20261220-101010", "zz-train-1.txt", _ticket())
    assert p.exists() and p.parent == fixes
    folders = T.open_folders(fixes)
    assert T.find_open("abc123abc123", folders) == p
    assert T.find_open("ffffffffffff", folders) is None
    assert T.note_repeat(p) == 1
    assert T.note_repeat(p) == 2
    assert p.read_text(encoding="utf-8").count("- повтор:") == 2


def test_find_open_looks_in_todo_and_needs_but_not_closed(tmp_path):
    fixes = tmp_path / "fixes"
    todo = T.write(fixes / "brigade-todo", "1", "a", _ticket(fp="111111111111"))
    T.write(fixes / "closed", "2", "b", _ticket(fp="222222222222"))
    folders = T.open_folders(fixes)
    assert T.find_open("111111111111", folders) == todo
    assert T.find_open("222222222222", folders) is None
    assert T.find_closed("222222222222", fixes) is not None


def test_parse_tests_accepts_only_safe_nodes():
    md = ("**Тест:** tests/test_a.py::test_one, dante/test_testers.py::test_judge_parses_clean_json\n"
          "**Тест:** ../evil.py::x; tests/test_b.py::test_two --pdb; C:\\x\\test.py::t; rm -rf /\n")
    assert T.parse_tests(md) == ["tests/test_a.py::test_one", "dante/test_testers.py::test_judge_parses_clean_json"]


def test_add_test_appends_node(tmp_path):
    p = T.write(tmp_path, "1", "a", _ticket(tests=[]))
    assert T.add_test(p, "tests/test_new.py::test_fix") is True
    assert T.parse_tests(p.read_text(encoding="utf-8")) == ["tests/test_new.py::test_fix"]
    assert T.add_test(p, "../bad.py::x") is False


def test_run_tests_green_only_on_exit_zero(tmp_path):
    calls = []

    def runner(args, cwd, timeout):
        calls.append(args)
        return (0, "1 passed")

    ok, out = T.run_tests(["tests/test_a.py::test_one"], tmp_path, runner=runner)
    assert ok is True and "passed" in out
    assert calls[0][-1] == "tests/test_a.py::test_one" and "pytest" in calls[0]
    assert T.run_tests(["tests/test_a.py::test_one"], tmp_path, runner=lambda a, c, t: (1, "1 failed"))[0] is False
    assert T.run_tests(["tests/test_a.py::test_one"], tmp_path, runner=lambda a, c, t: (5, "no tests ran"))[0] is False


def test_run_tests_without_nodes_is_not_green(tmp_path):
    ok, out = T.run_tests([], tmp_path, runner=lambda a, c, t: (0, ""))
    assert ok is False and out


def test_run_tests_survives_runner_crash(tmp_path):
    def boom(args, cwd, timeout):
        raise OSError("no python")
    ok, out = T.run_tests(["tests/test_a.py::t"], tmp_path, runner=boom)
    assert ok is False and "no python" in out


def test_cli_add_test(tmp_path):
    p = T.write(tmp_path, "1", "a", _ticket(tests=[]))
    assert T.main(["add-test", str(p), "tests/test_c.py::test_c"]) == 0
    assert T.parse_tests(p.read_text(encoding="utf-8")) == ["tests/test_c.py::test_c"]
    assert T.main(["add-test", str(p), "bad node"]) == 2
