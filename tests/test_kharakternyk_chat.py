# EN: tests for Kharakternyk's window conversation (spec §12): shared engine role_chat, fresh facts, never acts.
# UA: тести розмови у вікні Характерника (специфікація §12): спільний рушій, свіжі факти, нічого не робить сам.
import pytest

from dante import kharakternyk_chat as KC


@pytest.fixture
def root(tmp_path):
    (tmp_path / "outbox" / "kharakternyk").mkdir(parents=True)
    (tmp_path / "outbox" / "kharakternyk-report.md").write_text("# Характерник\n\nГотовий на 7 з 11.", encoding="utf-8")
    (tmp_path / "outbox" / "kharakternyk-money.md").write_text("Дохід 5016.00 грн.", encoding="utf-8")
    (tmp_path / "outbox" / "kharakternyk" / "waiting.md").write_text("- Чекає твого так: реліз", encoding="utf-8")
    return tmp_path


def test_rules_keep_the_limits():
    for part in ("код рахує їх двічі", "звірити", "робить автор сам", "нічого не публікуєш", "двічі, з сумою",
                 "Чумака"):
        assert part in KC.RULES, part


def test_evidence_is_fresh_and_computed(root):
    ev = KC.evidence(root)
    assert "Готовий на 7 з 11" in ev and "5016.00" in ev and "Чекає твого так" in ev
    assert "НАЙБЛИЖЧІ СТРОКИ" in ev
    assert "ще немає" in KC.evidence(root / "none")


def test_ask_goes_through_the_shared_engine_with_memory(root):
    hist = root / "outbox" / "kharakternyk-chat.jsonl"
    seen = []
    a = KC.ask("Скільки податків?", lambda s, u: (seen.append((s, u)), "Висновок: дивись звіт про гроші.")[1],
               root, hist)
    assert a.startswith("Висновок") and "Характерник Данте" in seen[0][0] and KC.RULES[:30] in seen[0][0]
    KC.ask("А строки?", lambda s, u: (seen.append((s, u)), "Найближчий — 20.01.")[1], root, hist)
    assert "Скільки податків?" in seen[1][1]
    assert len(KC.load(hist)) == 4
