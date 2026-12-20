# EN: tests for Kharakternyk's app maintenance (spec §14): the list of apps, reviews, crash reports -> Master's
#     tickets, installs, update plan and reminders; publishing is always Mykola's. No network.
# UA: тести супроводу застосунків (специфікація §14): список застосунків, відгуки, звіти про збої -> квитки Майстра,
#     встановлення, план оновлень і нагадування; публікує завжди Микола. Без мережі.
import json
from datetime import date

import pytest

from dante import kharakternyk as K
from dante import kharakternyk_apps as A

REVIEWS = ("Package Name,App Version Name,Reviewer Language,Review Submit Date and Time,Star Rating,Review Title,"
           "Review Text,Developer Reply Text\n"
           "ua.poruch,1.0,uk,2026-12-01T10:00:00Z,1,,Вилітає при запуску,\n"
           "ua.poruch,1.0,uk,2026-12-02T10:00:00Z,5,,Дуже зручно,Дякуємо!\n"
           "ua.poruch,1.0,en,2026-12-03T10:00:00Z,2,,Crashes on Android 14,\n"
           "ua.poruch,1.0,uk,2026-12-04T10:00:00Z,4,,Добре,\n")
CRASHES = ("java.lang.NullPointerException: at ua.poruch.Main.onCreate(Main.kt:42)\n  at android.app.Activity\n\n"
           "java.lang.NullPointerException: at ua.poruch.Main.onCreate(Main.kt:43)\n  at android.app.Activity\n\n"
           "ANR in ua.poruch (Input dispatching timed out)\n")


@pytest.fixture
def root(tmp_path):
    return tmp_path


def put(root, key, kind, name, text, enc="utf-8"):
    d = root / "apps" / key / kind
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_bytes(text.encode(enc))


class Model:
    def __init__(self):
        self.calls = []

    def __call__(self, system, user, max_tokens=600, **k):
        self.calls.append(user)
        return json.dumps({"replies": [{"n": 1, "text": "Дякуємо, виправимо в оновленні до 15 січня."},
                                       {"n": 2, "text": "Thank you, we are looking into it."}]}, ensure_ascii=False)


def test_registry_starts_with_three_apps_and_grows(root):
    apps = A.load_apps(root)
    assert [a["name"] for a in apps] == ["Poruch", "PolyChat", "ЖДУН 1"]
    assert (root / "apps" / "apps.json").exists()
    A.add_app(root, "Нова гра", package="ua.nova.gra")
    A.add_app(root, "Нова гра")                                     # EN/UA: no duplicates / без повторів
    apps = A.load_apps(root)
    assert len(apps) == 4 and apps[-1]["package"] == "ua.nova.gra" and apps[-1]["key"]
    with pytest.raises(ValueError):
        A.add_app(root, "Х", package="не пакет")


def test_reviews_utf16_play_export(root):
    put(root, "poruch", "reviews", "reviews_202612.csv", REVIEWS, enc="utf-16")
    r = A.reviews(root, "poruch")
    assert r["count"] == 4 and r["avg"] == 3.0 and r["stars"][1] == 1 and r["stars"][5] == 1
    assert [u["text"] for u in r["unanswered"]] == ["Вилітає при запуску", "Crashes on Android 14"]


def test_reply_drafts_are_drafts_and_promises_are_flagged(root):
    put(root, "poruch", "reviews", "r.csv", REVIEWS)
    r = A.reviews(root, "poruch")
    drafts = A.draft_replies(Model(), "Poruch", r["unanswered"])
    assert len(drafts) == 2 and all(len(d["text"]) <= 350 for d in drafts)
    assert drafts[0]["check"] and "15" in drafts[0]["check"]           # EN/UA: a date the review never gave
    assert not drafts[1]["check"]
    assert A.draft_replies(None, "Poruch", r["unanswered"]) == []


def test_crashes_grouped_and_tickets_filed_once(root):
    put(root, "poruch", "crashes", "c.txt", CRASHES)
    groups = A.crashes(root, "poruch")
    assert len(groups) == 2 and groups[0]["count"] == 2 and "NullPointerException" in groups[0]["signature"]
    t1 = A.file_tickets(root, "poruch", groups)
    assert len(t1) == 2
    files = sorted((root / "master" / "fixes").glob("*.md"))
    text = files[0].read_text(encoding="utf-8")
    assert "Квиток-виправлення" in text and "Poruch" in text or "poruch" in text
    assert "бригаду+критик" in text
    assert A.file_tickets(root, "poruch", groups) == []                # EN/UA: once / лише раз


def test_installs_from_stats(root):
    put(root, "poruch", "stats", "installs.csv", "Date,Package Name,Daily User Installs,Daily User Uninstalls\n"
                                                 "2026-12-01,ua.poruch,5,1\n2026-12-02,ua.poruch,7,0\n")
    i = A.installs(root, "poruch")
    assert i == {"total": 12, "last_day": "2026-12-02", "last": 7}
    assert A.installs(root, "polychat") is None


def test_apps_report_summary_steps_and_gate(root):
    put(root, "poruch", "reviews", "r.csv", REVIEWS)
    put(root, "poruch", "crashes", "c.txt", CRASHES)
    text = A.apps_report(root, say=Model(), today=date(2026, 12, 20))
    first = text.split("\n\n")[1]
    assert first.startswith("На супроводі 3 застосунки")
    assert "Poruch" in text and "PolyChat" in text and "ЖДУН 1" in text
    assert "даних немає" in text and "назву пакета" in text            # EN/UA: honest about missing data
    assert "Що натиснути в Play Console" in text and "ключ підпису" in text
    assert "чернетка" in text.lower() and "публікуєш сам" in text
    w = (root / "outbox" / "kharakternyk" / "waiting.md").read_text(encoding="utf-8")
    assert "Poruch" in w
    assert (root / "outbox" / "kharakternyk-apps.md").read_text(encoding="utf-8") == text


def test_store_publish_is_mykolas(root):
    d = K.gate(K.Action("store_publish", "Google Play", "оновлення"), confirm=lambda q: True, root=root)
    assert d.status == "mykola"


def test_old_update_reminder(root):
    apps = A.load_apps(root)
    apps[0]["last_update"] = "2026-09-01"
    (root / "apps" / "apps.json").write_text(json.dumps(apps, ensure_ascii=False), encoding="utf-8")
    plan = A.update_plan(A.load_apps(root)[0], None, [], date(2026, 12, 20))
    assert any("110 днів" in p for p in plan)
