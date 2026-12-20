"""Spec 2026-12-20 §4: Kermanych reads a knowledge file next to the state snapshot (Claude, on Mykola's yes).
Специфікація 20.12.2026 §4: Керманич читає файл знань поруч зі знімком стану (Claude, на так Миколи). Без мережі."""
import re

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


def test_knowledge_file_has_the_rules_and_decisions():
    text = K.KNOWLEDGE.read_text(encoding="utf-8")
    for must in ("10 з 10", "безкоштовн", "main", "spec", "Керманич", "Залізниця", "Критик", "Публіцист",
                 "Інтегратор"):
        assert must in text, must


def test_knowledge_file_has_no_secrets():
    text = K.KNOWLEDGE.read_text(encoding="utf-8")
    for pat in (r"sk-[A-Za-z0-9]{16,}", r"gsk_[A-Za-z0-9]{16,}", r"AIza[0-9A-Za-z_-]{20,}", r"ghp_[A-Za-z0-9]{20,}",
                r"github_pat_", r"@[a-z0-9-]+\.(com|net|ua)\b", r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"):
        assert not re.search(pat, text), pat


def test_whole_file_fits_the_budget():
    assert len(K.KNOWLEDGE.read_text(encoding="utf-8")) <= K.KNOWLEDGE_CHARS


def test_knowledge_is_cut_at_whole_lines(tmp_path, monkeypatch):
    f = tmp_path / "k.md"
    f.write_text("перший рядок\n" + "довгий рядок " * 50 + "\nостанній\n", encoding="utf-8")
    monkeypatch.setattr(K, "KNOWLEDGE", f)
    monkeypatch.setattr(K, "KNOWLEDGE_LOCAL", tmp_path / "none.md")
    out = K.knowledge(max_chars=40)
    assert out == "перший рядок"


def test_local_notes_are_appended(tmp_path, monkeypatch):
    main, local = tmp_path / "k.md", tmp_path / "local.md"
    main.write_text("основне\n", encoding="utf-8")
    local.write_text("нотатка автора\n", encoding="utf-8")
    monkeypatch.setattr(K, "KNOWLEDGE", main)
    monkeypatch.setattr(K, "KNOWLEDGE_LOCAL", local)
    out = K.knowledge()
    assert out.index("основне") < out.index("нотатка автора")


def test_missing_file_is_empty_not_a_crash(tmp_path, monkeypatch):
    monkeypatch.setattr(K, "KNOWLEDGE", tmp_path / "missing.md")
    monkeypatch.setattr(K, "KNOWLEDGE_LOCAL", tmp_path / "missing2.md")
    assert K.knowledge() == ""


def test_prompt_has_knowledge_before_state(home, monkeypatch):
    seen = {}

    def fake_chat(system, user):
        seen["user"] = user
        return "Пульт живий, потяг стоїть.", "cloud"
    monkeypatch.setattr(K, "ask_chat", fake_chat)
    K.solve("який поріг Критика?")
    u = seen["user"]
    assert "ЗНАННЯ ПРО ДАНТЕ" in u and "10 з 10" in u
    assert u.index("ЗНАННЯ ПРО ДАНТЕ") < u.index("СТАН СИСТЕМИ")
