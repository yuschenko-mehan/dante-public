# EN: tests for Chumak (spec docs/SPEC-2026-12-20-chumak.md): where to realise a project, ways to earn, plan.
#     No network: the model and the link checker are fakes.
# UA: тести Чумака (специфікація docs/SPEC-2026-12-20-chumak.md): де реалізувати проєкт, як заробити, план.
#     Без мережі: модель і перевірка посилань підмінені.
import json
import re
from pathlib import Path
from unittest import mock

import pytest

from dante import chumak as C
from dante import publicist as P
from dante import voice

FACTS = "ДАНТЕ — безкоштовний оркестратор для Windows, керує багатьма безкоштовними ШІ. Тестів: 604."


def places():
    rows = []
    for d in range(1, 6):
        for i in range(6):
            rows.append({"name": f"Місце {d}-{i}", "country": "Україна" if d == 1 else "міжнародне", "direction": d,
                         "kind": "грант", "gives": "гроші", "url": f"https://p{d}{i}.example.org",
                         "upfront_fee": False, "equity": False})
    rows[1]["url"] = "https://dead.example.org"            # EN/UA: dead link / мертве посилання
    rows[2]["upfront_fee"] = True                           # EN/UA: paid to start / платне на старті
    rows[3]["name"] = "«місце 1-0»"                         # EN/UA: repeat / повтор
    rows[4]["name"] = "Хабр Медіа"                          # EN/UA: already in the Publicist report / уже в Публіциста
    rows[7]["equity"] = True                                # EN/UA: takes a share, stays / бере частку, лишається
    rows[8]["url"] = "https://slow.example.org"             # EN/UA: unknown link status / не вдалося перевірити
    return rows


def fetch(url):
    if "dead" in url:
        return "dead"
    return "unknown" if "slow" in url else "ok"


class FakeModel:
    """EN: answers by what is asked, not by call order. / UA: відповідає за змістом питання, а не за порядком."""

    def __init__(self, places=True, drop_once=2, steps=None, stage="прототип"):
        self.places, self.drop_once, self.steps, self.stage, self.calls = places, drop_once, steps, stage, []

    def __call__(self, system, user, max_tokens=600, avoid="", who=None):
        self.calls.append((system, user))
        if '"places"' in user:                              # EN/UA: first: it also carries the profile / першим
            return json.dumps({"places": places()}, ensure_ascii=False) if self.places else "нічого"
        if '"ways"' in user:
            return json.dumps({"what": "оркестратор безкоштовних ШІ", "who": "розробники-одинаки",
                               "problem": "платні ШІ дорогі", "stage": self.stage,
                               "ways": [{"way": "пожертви", "how": "GitHub Sponsors", "plus": "просто",
                                         "minus": "мало грошей, 500 доларів на місяць"},
                                        {"way": "грант", "how": "заявка у фонд", "plus": "гроші без частки",
                                         "minus": "довго"}],
                               "unknown": ["чи є попит"]}, ensure_ascii=False)
        if "Опиши РІВНО ці місця" in user:
            out = []
            for n, name in re.findall(r"^(\d+)\. «([^»]+)»", user.split("Для кожного")[0], re.M):
                n = int(n)
                out.append(f"## {n}. «{name}» (Україна)")
                for key, label in C.FIELDS:
                    if n == self.drop_once and key == "deadline" and "Попередня спроба" not in user:
                        continue
                    val = "див. https://dead.example.org/rules" if (n == 3 and key == "who") else f"текст {label.lower()}"
                    out.append(f"**{label}:** {val}")
            return "Вступ.\n\n" + "\n".join(out)
        if '"steps"' in user:
            steps = self.steps if self.steps is not None else [
                {"do": "Подати заявку", "place": 1, "done_when": "заявку прийнято"},
                {"do": "Зареєструватись у магазині", "place": 99, "done_when": "акаунт є"},
                {"do": "Скласти опис проєкту", "place": 0, "done_when": "опис готовий"}]
            return json.dumps({"steps": steps}, ensure_ascii=False)
        return ""


@pytest.fixture
def root(tmp_path):
    (tmp_path / "outbox").mkdir()
    (tmp_path / "outbox" / "publicist-report.md").write_text(
        "# Публіцист\n\n## 1. «Хабр Медіа» (Україна)\n**Куди:** ...\n## 2. «Show HN» (США)\n", encoding="utf-8")
    return tmp_path


# ---------------------------------------------------------------- project / проєкт

def test_dante_is_the_default_project(root):
    with mock.patch.object(P, "facts", return_value=FACTS) as f:
        title, fx = C.project_facts(root, "")
    assert title == "Данте" and fx == FACTS and f.called
    with mock.patch.object(P, "facts", return_value=FACTS):
        assert C.project_facts(root, "данте")[0] == "Данте"


def test_project_folder_is_read(root):
    p = root / "projects" / "kalkulator"
    p.mkdir(parents=True)
    (p / "README.md").write_text("Калькулятор податків для ФОП.", encoding="utf-8")
    (p / "task.txt").write_text("Порахувати єдиний податок.", encoding="utf-8")
    title, fx = C.project_facts(root, "kalkulator", about="Хочу продавати бухгалтерам.")
    assert title == "kalkulator"
    assert "Калькулятор податків" in fx and "єдиний податок" in fx
    assert "Опис автора" in fx and "бухгалтерам" in fx


def test_bad_or_missing_project(root):
    assert C.project_facts(root, "../secret") == ("", "")
    assert C.project_facts(root, "a/b") == ("", "")
    assert C.project_facts(root, "nemaye")[1] == ""
    t, fx = C.project_facts(root, "nemaye", about="Ідея: бот для черг.")
    assert t == "nemaye" and "бот для черг" in fx


# ---------------------------------------------------------------- selection / відбір

def test_publicist_names_are_read(root):
    names = C.publicist_names(root)
    assert P.norm_name("Хабр Медіа") in names and P.norm_name("Show HN") in names
    assert C.publicist_names(root / "none") == set()


def test_select_removes_and_keeps_the_right_places(root):
    cands = C.clean_places(places())
    links = P.check_links([c["url"] for c in cands], fetch=fetch)
    chosen, rejected = C.select_places(cands, links, C.publicist_names(root))
    why = dict(rejected)
    assert why["Місце 1-1"] == "посилання не відкрилось"
    assert why["Місце 1-2"].startswith("платне на старті")
    assert why["«місце 1-0»"] == "повтор"
    assert why["Хабр Медіа"].startswith("уже є у звіті Публіциста")
    names = [c["name"] for c in chosen]
    assert "Місце 2-1" in names                                    # EN/UA: equity stays / частка лишається
    assert next(c for c in chosen if c["name"] == "Місце 2-1")["equity"] is True
    assert len(chosen) == C.TOTAL
    per = {}
    for c in chosen:
        per[c["direction"]] = per.get(c["direction"], 0) + 1
    assert set(per) == {1, 2, 3, 4, 5} and per[1] == 2              # EN/UA: both live Ukrainian places / обидва живі
    first = [c for c in chosen][:2 + 4 * C.PER_DIRECTION]
    assert all(c["link"] in ("ok", "unknown") for c in first)
    assert [c["direction"] for c in chosen] == sorted(c["direction"] for c in chosen)


def test_working_links_go_first_inside_a_direction():
    rows = [{"name": "A", "direction": 2, "url": "https://slow.example.org", "upfront_fee": False, "equity": False},
            {"name": "B", "direction": 2, "url": "https://b.example.org", "upfront_fee": False, "equity": False}]
    cands = C.clean_places(rows)
    chosen, _ = C.select_places(cands, P.check_links([c["url"] for c in cands], fetch=fetch), set())
    assert [c["name"] for c in chosen] == ["B", "A"]


def test_clean_places_drops_garbage():
    rows = [{"name": ""}, "текст", {"name": "X", "direction": "9", "url": "ftp://x", "upfront_fee": "так"},
            {"name": "Y", "direction": "4", "url": "https://y.example.org"}]
    out = C.clean_places(rows)
    assert [r["name"] for r in out] == ["X", "Y"]
    assert out[0]["direction"] == 0 and out[0]["url"] == "" and out[0]["upfront_fee"] is True
    assert out[1]["direction"] == 4 and out[1]["upfront_fee"] is False


# ---------------------------------------------------------------- blocks / блоки

def test_parse_blocks_with_chumak_fields_and_old_call_still_works():
    md = "## 1. «Фонд» (Україна)\n" + "\n".join(f"**{lab}:** так" for _, lab in C.FIELDS)
    got = P.parse_blocks(md, C.FIELDS)
    assert set(got[1]["fields"]) == {k for k, _ in C.FIELDS}
    assert P.missing_fields(got[1], C.FIELDS) == []
    old = P.parse_blocks("## 1. «X»\n**Куди:** тут\n**Ризики:** є")
    assert set(old[1]["fields"]) == {"where", "risks"}
    assert "Що подати" in P.missing_fields(old[1])


# ---------------------------------------------------------------- profile and plan / профіль і план

def test_stage_with_sales_not_in_facts_is_flagged():
    prof = C.profile(FakeModel(stage="є продажі"), FACTS)
    assert prof["stage"].startswith("[ПЕРЕВІРИТИ")
    prof = C.profile(FakeModel(stage="є продажі"), FACTS + " Продажі: 12 ліцензій.")
    assert prof["stage"] == "є продажі"
    assert "500" in prof["numbers"]                                # EN/UA: number not in the facts / цифра не з фактів


def test_profile_none_when_model_is_silent():
    assert C.profile(lambda *a, **k: "", FACTS) is None


def test_plan_fixes_place_numbers():
    steps = C.plan_steps(FakeModel(), FACTS, [{"name": "Фонд"}, {"name": "Магазин"}], {})
    assert [s["place"] for s in steps] == [1, 0, 0]
    assert steps[0]["do"] == "Подати заявку"


def test_plan_falls_back_to_next_steps():
    chosen = [{"name": "Фонд"}, {"name": "Магазин"}, {"name": "Конкурс"}]
    items = {1: {"fields": {"next": "Прочитати умови"}}, 2: {"fields": {"next": "Створити акаунт"}},
             3: {"fields": {"next": ""}}}
    steps = C.plan_steps(FakeModel(steps=[{"do": "одне", "place": 1}]), FACTS, chosen, items)
    assert [s["do"] for s in steps] == ["Прочитати умови", "Створити акаунт"]
    assert [s["place"] for s in steps] == [1, 2]


# ---------------------------------------------------------------- report / звіт

def test_report_end_to_end(root):
    m = FakeModel()
    with mock.patch.object(P, "facts", return_value=FACTS):
        st = C.report(say=m, fetch=fetch, root=root)
    assert st["places"] == C.TOTAL and st["ukraine"] >= 1 and st["world"] >= 1
    out = (root / "outbox" / "chumak" / "dante.md").read_text(encoding="utf-8")
    assert out == (root / "outbox" / "chumak-report.md").read_text(encoding="utf-8")
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert lines[0].startswith("# Чумак") and lines[1].startswith("Для проєкту «Данте» знайшов 20 місць")
    for part in ("## Що це і для кого", "## Як заробити", "## Де реалізувати", "## План дій", "## Перевірити",
                 "### Відкинуто", "платне на старті", "уже є у звіті Публіциста"):
        assert part in out, part
    assert "https://dead.example.org/rules [ПОСИЛАННЯ НЕ ВІДКРИЛОСЬ — перевірити]" in out
    assert "**Посилання:** https://p10.example.org (✅ відкривається)" in out
    assert "⚠️ Бере частку в проєкті" in out
    assert "[ПЕРЕВІРИТИ: модель не дала цей пункт]" not in out      # EN/UA: asked once more / дописано
    assert "Нічого нікуди не подано і не оплачено" in out
    assert any("Попередня спроба" in u for _, u in m.calls)
    assert all("Чумак" in s for s, _ in m.calls)                  # EN/UA: voice role / роль голосу


def test_handoff_json_for_the_next_role(root):
    with mock.patch.object(P, "facts", return_value=FACTS):
        C.report(say=FakeModel(), fetch=fetch, root=root)
    d = json.loads((root / "outbox" / "chumak" / "dante.json").read_text(encoding="utf-8"))
    assert d["made_by"] == "chumak" and d["next_role"] == "kharakternyk" and d["version"] == 1
    assert len(d["places"]) == C.TOTAL and d["places"][0]["link"] == "ok"
    assert all(p["checked"] is False for p in d["places"])            # EN/UA: model text is a proposal / пропозиція
    assert set(d["places"][0]["fields"]) == {k for k, _ in C.FIELDS}
    assert d["steps"] and d["profile"]["ways"]
    out = (root / "outbox" / "chumak-report.md").read_text(encoding="utf-8")
    assert "## Далі" in out and "Характерника" in out and "dante.json" in out


def test_known_places_are_hints_in_the_prompt(root):
    m = FakeModel()
    with mock.patch.object(P, "facts", return_value=FACTS):
        C.report(say=m, fetch=fetch, root=root)
    ask = next(u for _, u in m.calls if '"places"' in u)
    for k in C.KNOWN:
        assert k["name"] in ask
        if k["url"]:
            assert k["url"] in ask


def test_known_places_are_well_formed():
    assert len(C.KNOWN) >= 5
    for k in C.KNOWN:
        assert 1 <= k["direction"] <= 5 and k["note"]
        assert k["url"] == "" or k["url"].startswith("https://")


def test_no_places_returns_none(root):
    with mock.patch.object(P, "facts", return_value=FACTS):
        assert C.report(say=FakeModel(places=False), fetch=fetch, root=root) is None


def test_missing_project_calls_no_model(root):
    m = FakeModel()
    st = C.report(project="nemaye", say=m, fetch=fetch, root=root)
    assert st["places"] == 0 and m.calls == []
    out = (root / "outbox" / "chumak" / "nemaye.md").read_text(encoding="utf-8")
    assert "не знайшов" in out


def test_main_passes_project_and_about():
    with mock.patch.object(C, "report", return_value={"places": 3}) as r:
        assert C.main(["kalkulator", "--about", "для бухгалтерів"]) == 0
    assert r.call_args.kwargs["project"] == "kalkulator" and r.call_args.kwargs["about"] == "для бухгалтерів"


# ---------------------------------------------------------------- wiring / підключення

def test_voice_role():
    s = voice.system_prompt("chumak")
    assert "Чумак" in s and "Проста відповідь" in s


def test_daily_agents_runs_chumak():
    from dante import daily_agents as da
    with mock.patch.object(C, "report", return_value={"places": 1}) as r, \
            mock.patch.object(da, "publicist") as pub, mock.patch.object(da, "commandant") as com:
        da.main(["chumak", "kalkulator"])
    assert r.call_args.kwargs["project"] == "kalkulator"
    assert not pub.called and not com.called


def test_web_shows_chumak(tmp_path, monkeypatch):
    from dante import webform as W
    monkeypatch.setattr(W, "OUTBOX", tmp_path)
    assert "Чумак" in W.reports_data()["chumak"]
    (tmp_path / "chumak-report.md").write_text("# Чумак — звіт\nДля проєкту «Данте» знайшов 3 місця.", encoding="utf-8")
    assert "знайшов 3 місця" in W.reports_data()["chumak"]
    assert 'id="chumak"' in W.PAGE and "'chumak'" in W.PAGE
    assert any(r[0] == "chumak" for r in W.ROLES)


def test_kermanych_knows_chumak():
    from dante import kermanych as K
    text = K.KNOWLEDGE.read_text(encoding="utf-8")
    assert "Чумак" in text and "chumak" in text
