"""Kermanych v2: memory, state snapshot, stricter routing, voice check, escalation (Claude, 2026-12-18).
Керманич v2: пам'ять, знімок стану, точніша маршрутизація, перевірка голосу, передача Claude. Без мережі."""
import json

import pytest

from dante import kermanych as K


@pytest.fixture
def home(tmp_path, monkeypatch):
    out = tmp_path / "outbox"
    out.mkdir()
    monkeypatch.setattr(K, "D", tmp_path)
    monkeypatch.setattr(K, "OUT", out)
    monkeypatch.setattr(K, "HISTORY", out / "kermanych-chat.jsonl")
    monkeypatch.setattr(K, "BACKLOG", tmp_path / "train" / "backlog.json")
    monkeypatch.setattr(K, "TRAIN_LOCK", out / "train.lock")
    monkeypatch.setattr(K, "ASK_CLAUDE", tmp_path / "controller" / "ask-claude.md")
    return tmp_path


def test_routing_not_build():
    for m in ["зроби паузу", "Зроби перезапуск", "напиши, що зламалось", "напиши мені звіт", "зроби звіт за день",
              "напиши чому впав потяг"]:
        assert not K.is_build_request(m), m


def test_routing_need_phrases_are_build():
    for m in ["мені потрібен модуль для CSV", "треба функцію, що рахує ПДВ", "потрібна програма для звітів"]:
        assert K.is_build_request(m), m


def test_memory_round_trip(home):
    K.remember("author", "привіт")
    K.remember("kermanych", "Привіт! Пульт живий.")
    h = K.history()
    assert "Автор: привіт" in h and "Керманич: Привіт! Пульт живий." in h


def test_no_memory_written_off_a_dante_pc(tmp_path, monkeypatch):
    monkeypatch.setattr(K, "D", tmp_path / "missing")
    monkeypatch.setattr(K, "HISTORY", tmp_path / "missing" / "chat.jsonl")
    K.remember("author", "x")
    assert not (tmp_path / "missing").exists()


def test_state_snapshot_reads_state_files(home):
    out = home / "outbox"
    (out / "train-status.json").write_text(json.dumps({
        "historian": {"green": True, "accepted": True, "when": "2026-12-18 10:00", "summary": "pytest: 3 passed"},
        "updater": {"green": False, "when": "2026-12-18 11:00", "summary": "pytest: 1 failed"}}), encoding="utf-8")
    (out / "train-report.md").write_text("# Залізниця\n## historian — Архіваріус\n## updater — Апдейтер\n", encoding="utf-8")
    (out / "watchdog.log").write_text("ok\nERROR: пульт не відповів\nok\n", encoding="utf-8")
    (out / "train.lock").write_text("busy", encoding="utf-8")
    snap = K.state_snapshot()
    assert "З 2 задач прийнято 1" in snap and "updater: тести не пройшли" in snap
    assert "у дорозі" in snap and "historian — Архіваріус" in snap and "пульт не відповів" in snap
    assert "серцебиття немає" in snap


def test_solve_uses_state_history_and_voice(home, monkeypatch):
    seen = {}

    def fake_chat(system, user):
        seen["system"], seen["user"] = system, user
        return "Звісно! Пульт живий, потяг стоїть.\nЯкщо будуть питання — звертайся.", "cloud"
    monkeypatch.setattr(K, "ask_chat", fake_chat)
    K.remember("author", "попереднє питання")
    ans = K.solve("який стан?")
    assert ans == "Пульт живий, потяг стоїть."
    assert "Перше речення — висновок" in seen["system"] and "СТАН СИСТЕМИ" in seen["user"]
    assert "попереднє питання" in seen["user"]
    assert "Керманич: Пульт живий, потяг стоїть." in K.history()


def test_weak_local_answer_is_rewritten_by_cloud(home, monkeypatch):
    monkeypatch.setattr(K, "ask_chat", lambda s, u: ("Всё работает, пульт живой.", "local"))
    monkeypatch.setattr(K, "ask_cloud", lambda s, u: "Усе працює, пульт живий.")
    assert K.solve("як справи?") == "Усе працює, пульт живий."


def test_escalation_after_academy(home, monkeypatch):
    calls = []

    def fake_chat(system, user):
        calls.append(user)
        return "Не знаю.\nESCALATE", "cloud"
    monkeypatch.setattr(K, "ask_chat", fake_chat)
    (home / "dante").mkdir()
    (home / "dante" / "lessons.json").write_text('{"lessons": [{"rule": "check the GPU driver"}]}', encoding="utf-8")
    ans = K.solve("чому зависла відеокарта?")
    assert len(calls) == 2 and "УРОКИ" in calls[1] and "GPU driver" in calls[1]
    assert "передав питання Claude" in ans
    assert "чому зависла відеокарта?" in (home / "controller" / "ask-claude.md").read_text(encoding="utf-8")


def test_escalate_word_inside_text_is_not_escalation(home, monkeypatch):
    monkeypatch.setattr(K, "ask_chat", lambda s, u: ("Команда ESCALATE тут лише згадана. Пульт живий.", "cloud"))
    assert "передав питання Claude" not in K.solve("що означає ESCALATE?")


def test_no_model_answered_escalates(home, monkeypatch):
    def boom(s, u):
        raise RuntimeError("offline")
    monkeypatch.setattr(K, "ask_chat", boom)
    assert "передав питання Claude" in K.solve("стан?")


def test_to_railway_keeps_full_text_and_promises_no_time(home, monkeypatch):
    monkeypatch.setattr(K.subprocess, "Popen", lambda *a, **k: None)
    long_text = "Зроби модуль " + "дуже довгий опис " * 30
    ans = K.to_railway(long_text)
    task = json.loads(K.BACKLOG.read_text(encoding="utf-8"))[0]
    assert task["text"] == long_text.strip() and len(task["goal"]) <= 200
    assert task["steps"][0]["kind"] == "spec" and "time_promise" not in __import__("dante.voice").voice.check_reply(ans)


def test_local_model_prefers_bigger_general(home):
    (home / "dante").mkdir()
    (home / "dante" / "models.json").write_text(json.dumps(
        [{"name": "qwen2.5-coder:3b"}, {"name": "dante-coder-7b:latest"}, {"name": "gemma3:12b"}]), encoding="utf-8")
    assert K._model() == "gemma3:12b"


def test_no_lessons_means_no_pointless_second_try(home, monkeypatch):
    calls = []
    monkeypatch.setattr(K, "ask_chat", lambda s, u: (calls.append(u), ("Не знаю.\nESCALATE", "cloud"))[1])
    assert "передав питання Claude" in K.solve("складне питання")
    assert len(calls) == 1
