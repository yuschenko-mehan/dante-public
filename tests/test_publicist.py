# EN: tests for the new Publicist (report: plan -> links -> blocks -> rating; articles: requirements -> checks ->
#     Critic -> revisions). No network: the model and the link checker are fakes.
# UA: тести нового Публіциста (звіт: план -> посилання -> блоки -> рейтинг; статті: вимоги -> перевірки ->
#     Критик -> доробки). Без мережі: модель і перевірка посилань підмінені.
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dante import daily_agents as da
from dante import publicist as P
from dante import voice

FACTS = ("ДАНТЕ — безкоштовний оркестратор для Windows, керує багатьма безкоштовними ШІ. Тестів: 517. "
         "Статей, публікацій, грантів ПОКИ НЕМАЄ.")


def venues():
    rows = []
    for reg in range(1, 5):
        for i in range(6):
            rows.append({"name": f"Місце {reg}-{i}", "country": "ЄС", "region": reg, "kind": "журнал",
                         "url": f"https://v{reg}{i}.example.org"})
    rows[1]["url"] = "https://dead.example.org"           # EN/UA: dead link -> rejected / мертве посилання
    rows[2]["name"] = "OSCON Europe"                        # EN/UA: closed -> rejected / закрите
    rows[3]["name"] = "«місце 1-0»"                         # EN/UA: repeat of rows[0] / повтор
    return rows


def fetch(url):
    return "dead" if "dead" in url else "ok"


class FakeModel:
    """EN: answers by what is asked, not by call order. / UA: відповідає за змістом питання, а не за порядком."""

    def __init__(self, plan=True, drop_once=3):
        self.plan, self.drop_once, self.calls = plan, drop_once, []

    def __call__(self, system, user, max_tokens=600, avoid="", who=None):
        self.calls.append(user)
        if who is not None:
            who.append("fake")
        if '"venues"' in user:
            return json.dumps({"venues": venues()}, ensure_ascii=False) if self.plan else "немає плану"
        if "Опиши РІВНО ці місця" in user:
            out = []
            for n, name in re.findall(r"^(\d+)\. «([^»]+)»", user.split("Для кожного")[0], re.M):
                n = int(n)
                out.append(f"## {n}. «{name}» (ЄС)")
                for key, label in P.FIELDS:
                    if n == self.drop_once and key == "risks" and "Попередня спроба" not in user:
                        continue
                    out.append(f"**{label}:** текст {label.lower()}")
                    if key == "req":
                        out.append("2. обсяг 800 слів")   # EN/UA: a wrapped point with a number / перенесений пункт
            return "Вступ, який треба ігнорувати.\n\n" + "\n".join(out)
        if '"top"' in user:
            return json.dumps({"top": [{"n": 2, "why": "найкраще пасує"}, {"n": 99, "why": "нема такого"},
                                       {"n": 1, "why": "друге"}]}, ensure_ascii=False)
        return ""


class Helpers(unittest.TestCase):
    def test_norm_name(self):
        self.assertEqual(P.norm_name("«Hacker  News»"), P.norm_name("hacker news"))

    def test_select_removes_repeats_closed_dead_and_balances(self):
        rows = venues()
        links = P.check_links([r["url"] for r in rows], fetch=fetch)
        chosen, rejected = P.select_venues(rows, links)
        names = [c["name"] for c in chosen]
        self.assertEqual(len(chosen), 20)
        self.assertNotIn("OSCON Europe", names)
        self.assertNotIn("«місце 1-0»", names)
        self.assertTrue(all(c["link"] == "ok" for c in chosen))
        why = dict(rejected)
        self.assertEqual(why["OSCON Europe"], "відомо, що закрите")
        self.assertEqual(why["«місце 1-0»"], "повтор")
        self.assertEqual(why["Місце 1-1"], "посилання не відкрилось")
        # EN/UA: region 1 lost 3 venues, the rest is filled from other regions; order follows the regions
        self.assertEqual([c["region"] for c in chosen], sorted(c["region"] for c in chosen))

    def test_parse_blocks_keeps_wrapped_numbered_line_inside_point(self):
        md = "## 1. «А» (ЄС)\n**Куди:** А\n**Вимоги:** формат\n2. обсяг 800 слів\n## 2. «Б»\n**Куди:** Б\n"
        it = P.parse_blocks(md)
        self.assertEqual(sorted(it), [1, 2])
        self.assertIn("800 слів", it[1]["fields"]["req"])
        self.assertIn("Що подати", P.missing_fields(it[2]))

    def test_parse_blocks_messy_model_format(self):
        md = ("Ось блоки:\n**1. «MOSS»** (США)\n1. **Куди**: MOSS\n2. **Що подати**: заявка\n"
              "- **Вимоги до подачі:** англійська\n- **Чому безкоштовно для України:** без внеску\n"
              "- **Чому саме там (аналіз):** open-source\n- **Ризики:** конкуренція\n- **Наступний крок:** правила\n"
              "2. «NLnet» (Нідерланди)\n**Куди:** NLnet\n")
        it = P.parse_blocks(md)
        self.assertEqual(sorted(it), [1, 2])
        self.assertEqual(P.missing_fields(it[1]), [])
        self.assertEqual(it[2]["fields"], {"where": "NLnet"})

    def test_render_is_one_line_per_point_and_marks_dead_links(self):
        v = {"name": "А", "country": "ЄС", "url": "https://a.org", "link": "ok"}
        item = {"fields": {"where": "А, див. https://dead.example.org", "req": "рядок 1\nрядок 2"}}
        txt = P.render_item(1, v, item, {"https://dead.example.org": "dead"})
        self.assertIn("[ПОСИЛАННЯ НЕ ВІДКРИЛОСЬ — перевірити]", txt)
        self.assertIn("рядок 1; рядок 2", txt)
        self.assertIn("✅ відкривається", txt)
        self.assertIn("**⚠️ Неповно:**", txt)
        self.assertEqual([i["n"] for i in da.split_report(txt)], [1])

    def test_check_url_classifies_without_network(self):
        import urllib.error
        err = urllib.error.HTTPError("u", 404, "nf", {}, None)
        with mock.patch("urllib.request.urlopen", side_effect=err):
            self.assertEqual(P.check_url("https://x.org"), "dead")
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("timed out")):
            self.assertEqual(P.check_url("https://x.org"), "unknown")
        self.assertEqual(P.check_url("ftp://x"), "unknown")


class Report(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_full_report(self):
        m = FakeModel()
        st = P.report(say=m, fetch=fetch, root=self.root)
        txt = (self.root / "outbox" / "publicist-report.md").read_text(encoding="utf-8")
        self.assertEqual(st["venues"], 20)
        self.assertEqual(st["incomplete"], 0)                 # EN/UA: the missing point was repaired / дописано
        self.assertTrue(any("Попередня спроба" in c for c in m.calls))
        lines = txt.splitlines()
        self.assertTrue(lines[2].startswith("Знайшов 20 місць"))  # EN/UA: conclusion first / висновок першим
        self.assertIn("мертвими посиланнями я прибрав", lines[2])
        items = da.split_report(txt)
        self.assertEqual([i["n"] for i in items], list(range(1, 21)))
        self.assertIn("## РЕЙТИНГ топ-5", txt)
        self.assertIn("1. **Місце 1-4** (№2) — найкраще пасує", txt)
        self.assertIn("3. **Місце 1-5** (№3) — повний опис", txt)   # EN/UA: №99 dropped, filled / №99 відкинуто
        self.assertNotIn("Вступ, який треба ігнорувати", txt)
        self.assertIn("OSCON Europe — відомо, що закрите", txt)
        self.assertIn("Нічого нікуди не подано", txt)

    def test_no_plan_returns_none_and_daily_falls_back(self):
        self.assertIsNone(P.report(say=FakeModel(plan=False), fetch=fetch, root=self.root))
        with mock.patch.object(P, "report", return_value=None), \
                mock.patch.object(da, "_publicist_legacy") as legacy:
            da.publicist()
        legacy.assert_called_once()

    def test_summary_when_nothing_found(self):
        self.assertIn("жодного місця", P.summary([], {}, []))


class Requirements(unittest.TestCase):
    def test_english_words(self):
        r = P.parse_requirements("Вимоги: мова англійська, 800 слів")
        self.assertEqual((r["lang"], r["min_words"], r["max_words"]), ("en", 640, 960))

    def test_range_in_characters(self):
        r = P.parse_requirements("обсяг 6500–13000 знаків, українською")
        self.assertEqual((r["lang"], r["min_words"], r["max_words"]), ("uk", 1000, 2000))

    def test_post_default(self):
        r = P.parse_requirements("Допис у спільноті Reddit r/opensource")
        self.assertEqual((r["kind"], r["min_words"], r["max_words"]), ("post", 80, 400))

    def test_upper_limit(self):
        r = P.parse_requirements("Заявка: не більше 500 слів, мова — англійська")
        self.assertEqual((r["kind"], r["lang"], r["max_words"]), ("application", "en", 500))


def article(words=700, extra=""):
    body = " ".join(["Данте керує безкоштовними моделями"] * (words // 4))
    return f"# Данте\n\n{body} {extra}\n\nПеред подачею перевірити:\n- дедлайн"


class ArticleChecks(unittest.TestCase):
    REQ = {"lang": "uk", "min_words": 600, "max_words": 1200, "kind": "article"}

    def codes(self, text, req=None):
        return [c for c, _ in P.check_article(text, req or self.REQ, FACTS)]

    def test_clean_text(self):
        self.assertEqual(self.codes(article(extra="У проєкті 517 тестів, реліз 2026 року, [ПЕРЕВІРИТИ: 3000 зірок].")),
                         [])

    def test_invented_numbers(self):
        issues = P.check_article(article(extra="Уже 1000 користувачів і 95 % задоволених."), self.REQ, FACTS)
        num = dict(issues)["numbers_not_in_facts"]
        self.assertIn("1000", num)
        self.assertIn("95 %", num)

    def test_list_numbering_is_not_a_fact(self):
        self.assertNotIn("numbers_not_in_facts", self.codes(article(extra="\n12. пункт списку\n")))

    def test_russianisms_hype_title_length(self):
        t = "Данте являється революційною системою. " * 10
        c = self.codes(t)
        for code in ("no_title", "too_short", "russianisms", "hype", "no_checklist"):
            self.assertIn(code, c)

    def test_language(self):
        en = {"lang": "en", "min_words": 20, "max_words": 2000, "kind": "article"}
        self.assertIn("wrong_language", self.codes(article(100), en))
        self.assertNotIn("wrong_language", self.codes("# Dante\n" + "Dante runs free models. " * 30, en))

    def test_ensure_checklist(self):
        t = P.ensure_checklist("# А\nтекст [ПЕРЕВІРИТИ: дедлайн]", self.REQ, "Місце А", ["https://x.org"])
        self.assertIn("**Перед подачею перевірити:**", t)
        self.assertIn("заповнити [ПЕРЕВІРИТИ: дедлайн]", t)
        self.assertIn("https://x.org не відкрилось", t)
        self.assertIn("«Місце А»", t)


class WriteArticle(unittest.TestCase):
    ITEM = {"n": 1, "title": "«Журнал А» (ЄС)", "text": "**Вимоги:** українська, 600–1200 слів"}

    def model(self, drafts, verdicts, plan=True):
        drafts, verdicts = iter(drafts), iter(verdicts)

        def say(system, user, max_tokens=600, avoid="", who=None):
            if who is not None:
                who.append("writer-m")
            if "Склади план" in user:
                return json.dumps({"title": "Т", "thesis": "Т", "sections": ["вступ"]}) if plan else "?"
            if system.startswith("Ти — суворий Критик"):
                self.assertEqual(avoid, "writer-m")       # EN/UA: the Critic is another model / інша модель
                return next(verdicts)
            return next(drafts)
        return say

    def test_invented_then_fixed(self):
        say = self.model([article(extra="1000 користувачів"), article()],
                         ['{"verdict":"fix","unsupported":["1000 користувачів"]}', '{"verdict":"ok","unsupported":[]}'])
        r = P.write_article(self.ITEM, FACTS, say=say, fetch=fetch)
        self.assertTrue(r["status"].startswith("✅"), r["status"])
        self.assertEqual(r["rounds"], 1)
        self.assertTrue(r["fixed"])
        self.assertNotIn("1000", r["text"])
        self.assertIsNotNone(r["plan"])

    def test_worse_revision_is_not_kept(self):
        good = article(extra="чесно")
        say = self.model([good, "", ""], ['{"verdict":"fix","unsupported":[],"style":["вода"]}'])
        r = P.write_article(self.ITEM, FACTS, say=say, fetch=fetch, rounds=1)
        self.assertIn("чесно", r["text"])

    def test_still_bad_after_rounds_is_marked(self):
        bad = article(words=100)
        say = self.model([bad, bad, bad], ['{"verdict":"ok","unsupported":[]}'] * 3)
        r = P.write_article(self.ITEM, FACTS, say=say, fetch=fetch, rounds=2)
        self.assertTrue(r["status"].startswith("⚠️ Не за вимогами"), r["status"])
        self.assertIn("too_short", r["status"])
        self.assertEqual(r["rounds"], 2)

    def test_unknown_critic(self):
        say = self.model([article()], ["не json"], plan=False)
        r = P.write_article(self.ITEM, FACTS, say=say, fetch=fetch, rounds=0)
        self.assertTrue(r["status"].startswith("⚠️ Критик не дав вердикту"))
        self.assertIsNone(r["plan"])

    def test_not_written(self):
        r = P.write_article(self.ITEM, FACTS, say=self.model([""], []), fetch=fetch)
        self.assertTrue(r["status"].startswith("❌"))

    def test_dead_link_marked_and_listed(self):
        say = self.model([article(extra="Сайт: https://dead.example.org")], ['{"verdict":"ok","unsupported":[]}'])
        r = P.write_article(self.ITEM, FACTS, say=say, fetch=fetch, rounds=0)
        self.assertIn("[ПОСИЛАННЯ НЕ ВІДКРИЛОСЬ — перевірити]", r["text"])
        self.assertEqual(r["dead_links"], ["https://dead.example.org"])


class WriteAll(unittest.TestCase):
    def test_index_and_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "outbox").mkdir()
            (root / "outbox" / "publicist-report.md").write_text(
                "# Звіт\n\nПідсумок.\n\n## 1. «А» (ЄС)\n**Вимоги:** 600–1200 слів\n\n## 2. «Б» (США)\n**Вимоги:** -\n",
                encoding="utf-8")

            def say(system, user, max_tokens=600, avoid="", who=None):
                if system.startswith("Ти — суворий Критик"):
                    return '{"verdict":"ok","unsupported":[]}'
                if "Склади план" in user:
                    return ""
                return article()
            n = P.write_all(say=say, root=root, fetch=fetch, workers=1)
            self.assertEqual(n, 2)
            art = root / "outbox" / "publicist-articles"
            idx = (art / "INDEX.md").read_text(encoding="utf-8")
            self.assertIn("Готово 2 тексти; без зауважень — 2.", idx)
            self.assertTrue((art / "01-А-ЄС.md").exists())


class Voice(unittest.TestCase):
    def test_writer_prompt_has_article_rules(self):
        s = voice.system_prompt("writer")
        self.assertIn("Перед подачею перевірити", s)
        self.assertNotIn("Проста відповідь — 1-3 речення", s)
        self.assertIn("Публіцист", voice.system_prompt("publicist"))

    def test_russianisms_no_false_alarm(self):
        self.assertEqual(voice.find_russianisms("Той самий файл. Саме так. Брати участь протягом дня."), [])
        found = dict(voice.find_russianisms("Він приймав участь, на протязі року, в якості автора."))
        self.assertEqual(set(found), {"приймав участь", "на протязі", "в якості"})


if __name__ == "__main__":
    unittest.main()
