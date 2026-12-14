"""
test_kermanych_route.py — Kermanych hands coding tasks to the Railway (no network, no real scheduler).
test_kermanych_route.py — Керманич передає задачі на код Залізниці (без мережі й без справжнього планувальника).
"""
import json

from dante import kermanych


def test_build_requests_detected():
    for m in ["Зроби калькулятор відсотків", "напиши функцію сортування", "/потяг парсер CSV", "build a parser"]:
        assert kermanych.is_build_request(m), m


def test_chat_is_not_build():
    for m in ["який стан системи?", "що ти вмієш", "привіт", "чому впав пульт"]:
        assert not kermanych.is_build_request(m), m


def test_to_railway_appends_task_and_starts_train(tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr(kermanych, "BACKLOG", tmp_path / "train" / "backlog.json")
    monkeypatch.setattr(kermanych, "TRAIN_LOCK", tmp_path / "train.lock")
    monkeypatch.setattr(kermanych.subprocess, "Popen", lambda *a, **k: started.append(a))
    ans = kermanych.to_railway("Зроби функцію, що рахує ПДВ 20%")
    tasks = json.loads((tmp_path / "train" / "backlog.json").read_text(encoding="utf-8"))
    assert len(tasks) == 1 and tasks[0]["steps"][0]["out"].endswith(".py")
    assert "ПДВ" in tasks[0]["goal"] and started and "Залізниці" in ans


def test_to_railway_waits_when_train_running(tmp_path, monkeypatch):
    started = []
    lock = tmp_path / "train.lock"
    lock.write_text("busy")
    monkeypatch.setattr(kermanych, "BACKLOG", tmp_path / "backlog.json")
    monkeypatch.setattr(kermanych, "TRAIN_LOCK", lock)
    monkeypatch.setattr(kermanych.subprocess, "Popen", lambda *a, **k: started.append(a))
    ans = kermanych.to_railway("/потяг парсер CSV")
    assert not started and "наступним рейсом" in ans


def test_solve_routes_build_to_railway(monkeypatch):
    monkeypatch.setattr(kermanych, "to_railway", lambda m: "RAILWAY:" + m)
    assert kermanych.solve("Напиши парсер").startswith("RAILWAY:")
