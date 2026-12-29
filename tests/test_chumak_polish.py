# EN: tests for Chumak's polish of 2026-12-29 (spec docs/SPEC-2026-12-20-chumak.md §7): honesty guards (project
#     limits, words that promise more than the facts), passed deadlines and old hints, an honest note when the models
#     give no places, the activity line, Publicist repeats by link, Ukraine by country, the conversation. No network.
# UA: тести доробки Чумака 29.12.2026: запобіжники чесності (обмеження проєкту, слова, що обіцяють більше за факти),
#     минулі дедлайни й старі підказки, чесна примітка, коли моделі не дали місць, рядок активності, повтор
#     Публіциста за посиланням, Україна за країною, розмова. Без мережі.
import datetime
import json
from pathlib import Path
from unittest import mock

import pytest

import test_chumak as T
from dante import chumak as C
from dante import chumak_chat as CC
from dante import publicist as P

TERRA = ("TerraCode — дослідницький інструмент, що перевіряє безпеку рослинних рецептів за таблицею взаємодій. "
         "TerraCode не є медичним засобом і не замінює лікаря. Користувачів поки немає.")
DAY = datetime.date(2026, 12, 29)


@pytest.fixture
def root(tmp_path):
    (tmp_path / "outbox").mkdir()
    (tmp_path / "outbox" / "publicist-report.md").write_text(
        "# Публіцист\n\n## 1. «Хабр Медіа» (Україна)\n**Куди:** ...\n**Посилання:** https://p20.example.org "
        "(✅ відкривається)\n## 2. «Show HN» (США)\n", encoding="utf-8")
    return tmp_path


class ClaimModel(T.FakeModel):
    """EN: the first profile promises medicine, the second keeps to the facts. / UA: перший профіль обіцяє медицину."""

    def __init__(self, fix=True, **kw):
        super().__init__(**kw)
        self.fix, self.profiles = fix, 0

    def __call__(self, system, user, max_tokens=600, avoid="", who=None):
        if '"ways"' in user and '"places"' not in user:
            self.calls.append((system, user))
            self.profiles += 1
            what = ("рушій персоналізованих фітотерапевтичних протоколів" if self.profiles == 1 or not self.fix
                    else "дослідницький інструмент перевірки рослинних рецептів")
            return json.dumps({"what": what, "who": "дослідники", "problem": "небезпечні поєднання трав",
                               "stage": "прототип", "ways": [{"way": "грант", "how": "заявка", "plus": "гроші",
                                                              "minus": "довго"}], "unknown": []}, ensure_ascii=False)
        return super().__call__(system, user, max_tokens, avoid, who)


# ---------------------------------------------------------------- honesty / чесність

def test_limits_come_from_the_facts():
    lim = C.limits(TERRA)
    assert any("не є медичним" in x for x in lim) and any("поки немає" in x for x in lim)
    assert not any("перевіряє безпеку" in x for x in lim)
    assert C.limits("") == [] and C._limits_block("Просто текст.") == ""


def test_overclaims_finds_the_terracode_case():
    got = C.overclaims("TerraCode — рушій персоналізованих фітотерапевтичних протоколів, гарантує результат.", TERRA)
    assert {"персоналізованих", "фітотерапевтичних", "протоколів", "гарантує"} <= set(got)
    assert C.overclaims("не є медичним засобом", TERRA) == []        # EN/UA: the word is in the facts / є у фактах
    assert C.overclaims("простий інструмент для дослідників", TERRA) == []


def test_profile_asks_again_and_keeps_the_honest_one():
    m = ClaimModel()
    prof = C.profile(m, TERRA, "terracode")
    assert m.profiles == 2 and prof["claims"] == []
    assert "дослідницький" in prof["what"]
    second = [u for _, u in m.calls if '"ways"' in u][1]
    assert "«персоналізованих»" in second and "ОБМЕЖЕННЯ З ФАКТІВ" in second


def test_profile_keeps_claims_visible_when_the_model_insists():
    prof = C.profile(ClaimModel(fix=False), TERRA, "terracode")
    assert "фітотерапевтичних" in prof["claims"]


def test_report_warns_about_claims_and_shows_limits(root):
    folder = root / "projects" / "terracode"
    folder.mkdir(parents=True)
    (folder / "README.md").write_text(TERRA, encoding="utf-8")
    m = ClaimModel(fix=False)
    st = C.report(project="terracode", say=m, fetch=T.fetch, root=root, today=DAY)
    assert st["places"] == C.TOTAL
    out = (root / "outbox" / "chumak" / "terracode.md").read_text(encoding="utf-8")
    assert "**Чим проєкт не є (з фактів):**" in out and "не є медичним засобом" in out
    assert "⚠️ Опис обіцяє більше за факти" in out and "«фітотерапевтичних»" in out
    assert "Слова, яких немає у фактах про проєкт" in out
    for _, u in m.calls:                                              # EN/UA: every prompt carries the limits
        assert "ОБМЕЖЕННЯ З ФАКТІВ" in u, u[:80]
    d = json.loads((root / "outbox" / "chumak" / "terracode.json").read_text(encoding="utf-8"))
    assert d["version"] == 1 and "фітотерапевтичних" in d["claims_not_in_facts"]
    assert any("не є медичним" in x for x in d["limits"])


# ---------------------------------------------------------------- dates / дати

def test_past_dates_and_deadline_context():
    assert C.past_dates("дедлайн 20.03.2026, наступна хвиля 2027-05-01", DAY) == ["20.03.2026"]
    assert C.past_dates("до 15 березня 2026 або до March 3, 2026", DAY) == ["15 березня 2026", "March 3, 2026"]
    assert C.past_dates("з 01.01.2026 до 100 тис. грн", DAY, context=True) == []
    assert C.past_dates("друга хвиля мала дедлайн 20.03.2026", DAY, context=True) == ["20.03.2026"]
    assert C.past_dates("31.02.2026 і 99.99.2026", DAY) == []           # EN/UA: not real dates / не дати


def test_known_notes_age_and_passed_deadlines():
    nl = next(k for k in C.KNOWN if k["name"].startswith("NLnet"))
    assert "[ПЕРЕВІРИТИ" not in C.known_note(nl, DAY)                  # EN/UA: 03.01.2027 is ahead / ще попереду
    later = C.known_note(nl, datetime.date(2027, 1, 10))
    assert "03.01.2027 уже минула" in later and "днів" not in later
    assert "умови могли змінитися" in C.known_note(nl, datetime.date(2027, 3, 1))
    diia = next(k for k in C.KNOWN if k["country"] == "Україна" and k["url"])
    assert "уже минула" not in C.known_note(diia, DAY)                  # EN/UA: "з 01.01.2026" is a start / початок
    edge = next(k for k in C.KNOWN if "EDGE" in k["name"])
    assert "20.03.2026 уже минула" in C.known_note(edge, DAY)


class OldDeadline(T.FakeModel):
    def __call__(self, system, user, max_tokens=600, avoid="", who=None):
        ans = super().__call__(system, user, max_tokens, avoid, who)
        if "Опиши РІВНО ці місця" in user:
            ans = ans.replace("**Дедлайн:** текст дедлайн", "**Дедлайн:** 01.10.2026", 1)
        return ans


def test_passed_deadline_is_marked_everywhere(root):
    with mock.patch.object(P, "facts", return_value=T.FACTS):
        C.report(say=OldDeadline(), fetch=T.fetch, root=root, today=DAY)
    out = (root / "outbox" / "chumak-report.md").read_text(encoding="utf-8")
    assert "**⚠️ Дедлайн, схоже, минув:** 01.10.2026" in out and "Дедлайн, схоже, минув: " in out
    d = json.loads((root / "outbox" / "chumak" / "dante.json").read_text(encoding="utf-8"))
    passed = [p["n"] for p in d["places"] if p["deadline_passed"] == ["01.10.2026"]]
    assert 1 in passed and len(passed) == out.count("**⚠️ Дедлайн, схоже, минув:**")
    assert all(p["deadline_passed"] in ([], ["01.10.2026"]) for p in d["places"])


def test_old_hints_in_the_places_prompt():
    ask = C._places_prompt("Данте", T.FACTS, None, 10, [], datetime.date(2027, 1, 10))
    assert "03.01.2027 уже минула" in ask


# ---------------------------------------------------------------- no places, activity / немає місць, активність

def test_no_places_leaves_an_honest_note_and_keeps_the_old_report(root):
    latest = root / "outbox" / "chumak-report.md"
    latest.write_text("# Чумак — Данте\nСтарий добрий звіт.\n", encoding="utf-8")
    with mock.patch.object(P, "facts", return_value=T.FACTS):
        assert C.report(say=T.FakeModel(places=False), fetch=T.fetch, root=root) is None
        assert C.report(say=T.FakeModel(places=False), fetch=T.fetch, root=root) is None
    txt = latest.read_text(encoding="utf-8")
    assert txt.startswith("> ⚠️ ") and "не вийшов" in txt and "Старий добрий звіт." in txt
    assert txt.count("> ⚠️ ") == 1                                    # EN/UA: notes do not stack / не накопичуються
    assert "не дали місць" in (root / "outbox" / "activity" / "chumak.txt").read_text(encoding="utf-8")
    assert not (root / "outbox" / "chumak" / "dante.md").exists()


def test_activity_line_on_success(root):
    with mock.patch.object(P, "facts", return_value=T.FACTS):
        C.report(say=T.FakeModel(), fetch=T.fetch, root=root)
    assert (root / "outbox" / "activity" / "chumak.txt").read_text(encoding="utf-8") == "звіт готовий: 20 місць"


def test_main_says_when_nothing_came():
    with mock.patch.object(C, "report", return_value=None):
        assert C.main(["kalkulator"]) == 1


# ---------------------------------------------------------------- selection / відбір

def test_publicist_repeat_by_link(root):
    assert C.publicist_urls(root) == {"p20.example.org"}
    cands = C.clean_places(T.places())
    links = {c["url"]: "ok" for c in cands}
    chosen, rejected = C.select_places(cands, links, C.publicist_names(root), pub_urls=C.publicist_urls(root))
    assert ("Місце 2-0", "уже є у звіті Публіциста (там — щоб розповісти про проєкт)") in rejected
    assert all(c["name"] != "Місце 2-0" for c in chosen)


def test_ukraine_counted_by_country_too():
    chosen = [{"name": "А", "direction": 1, "country": "Україна", "link": "ok"},
              {"name": "Б", "direction": 3, "country": "Україна", "link": "ok"},
              {"name": "В", "direction": 2, "country": "Німеччина", "link": "ok"}]
    assert "в Україні 2, у світі 1" in C.summary("X", chosen, [])


# ---------------------------------------------------------------- conversation, launcher / розмова, запуск

def test_conversation_knows_kharakternyk_and_projects(root):
    (root / "projects" / "terracode").mkdir(parents=True)
    (root / "projects" / ".git").mkdir()
    ev = CC.evidence(root)
    assert "ПРОЄКТИ в projects" in ev and "terracode" in ev and ".git" not in ev
    assert "/role/kharakternyk" in CC.RULES and "якщо його ще немає" not in CC.RULES
    assert "медичним" in CC.RULES and "минули" in CC.RULES


def test_chumak_bat_finds_the_report_through_dante_paths():
    bat = (Path(__file__).resolve().parent.parent / "chumak.bat").read_text(encoding="utf-8")
    assert "dante.paths" in bat and 'notepad "C:\\DANTE' not in bat
