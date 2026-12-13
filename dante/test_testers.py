"""
test_testers.py — the testers' decision logic without network or models.
test_testers.py — логіка рішень тестувальників без мережі й моделей.
"""
from types import SimpleNamespace

from dante import testers


class FakeLLM:
    """EN: a model that always returns one canned answer. / UA: модель, що завжди дає одну відповідь."""
    def __init__(self, content: str):
        self._c = content

    def complete(self, system, user, **kw):
        return SimpleNamespace(content=self._c)


def _crew(*answers):
    return [(f"fake{i}", FakeLLM(a)) for i, a in enumerate(answers)]


def test_judge_parses_clean_json():
    v = testers._judge(FakeLLM('{"works": false, "defect": "обірвано", "severity": 4, "improvement": "дописати"}'),
                       "t", "c")
    assert v["works"] is False and v["defect"] == "обірвано" and v["severity"] == 4 and v["improvement"] == "дописати"


def test_judge_defensive_on_prose():
    # EN: no JSON, but prose says it's broken -> flagged. / UA: без JSON, але текст каже «не працює» -> брак.
    v = testers._judge(FakeLLM("Це не працює, результат обірваний."), "t", "c")
    assert v["works"] is False and v["severity"] >= 1 and v["defect"]


def test_judge_defensive_clean_prose_is_ok():
    v = testers._judge(FakeLLM("Виглядає добре, все на місці."), "t", "c")
    assert v["works"] is True and not v["defect"]


def test_panel_two_votes_is_real_defect():
    crew = _crew(
        '{"works": false, "defect": "порожньо", "severity": 2, "improvement": "x"}',
        '{"works": false, "defect": "беззмістовно і неповно", "severity": 3, "improvement": "y"}',
        '{"works": true, "defect": "", "severity": 0, "improvement": ""}',
    )
    p = testers._panel("навчання", "...", crew)
    assert p["real_defect"] is True
    assert p["defect"] == "беззмістовно і неповно"  # EN: longest defect wins / UA: найдокладніший
    assert "x" in p["improvements"] and "y" in p["improvements"]


def test_panel_one_soft_vote_is_not_real():
    crew = _crew(
        '{"works": false, "defect": "дрібниця", "severity": 2, "improvement": "z"}',
        '{"works": true, "defect": "", "severity": 0, "improvement": ""}',
        '{"works": true, "defect": "", "severity": 1, "improvement": ""}',
    )
    p = testers._panel("звіт", "...", crew)
    assert p["real_defect"] is False


def test_panel_one_hard_vote_is_real():
    # EN: a single severity>=4 is enough (a serious defect one careful tester caught). / UA: одна серйозність>=4 — досить.
    crew = _crew(
        '{"works": false, "defect": "критично: відповідь порожня", "severity": 5, "improvement": "fix"}',
        '{"works": true, "defect": "", "severity": 0, "improvement": ""}',
        '{"works": true, "defect": "", "severity": 0, "improvement": ""}',
    )
    p = testers._panel("веб", "...", crew)
    assert p["real_defect"] is True


if __name__ == "__main__":
    import sys
    f = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS", name)
            except AssertionError as e:
                f += 1
                print("FAIL", name, e)
    print("DONE", "all green" if not f else f"{f} failed")
    sys.exit(1 if f else 0)
