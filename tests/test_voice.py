"""voice.py — DANTE's shared voice: rules, reply checks, human summaries (Claude, 2026-12-18).
voice.py — спільний голос Данте: правила, перевірка відповідей, людські підсумки."""
from dante import voice


def test_system_prompt_has_role_rules_and_actions():
    p = voice.system_prompt("kermanych", ["перевірити моделі"], extra="EXTRA")
    assert "Керманич" in p and "Перше речення — висновок" in p and "перевірити моделі" in p and "EXTRA" in p


def test_good_reply_has_no_issues():
    assert voice.check_reply("Пульт живий, потяг стоїть. Від тебе нічого не потрібно.") == []


def test_reply_problems_are_found():
    assert "empty" in voice.check_reply("  ")
    assert "not_ukrainian" in voice.check_reply("The pult is alive and the train is waiting for the next task now.")
    assert "russian_letters" in voice.check_reply("Это работает нормально, всё хорошо.")
    assert "time_promise" in voice.check_reply("Задача буде готова до 30 хв.")
    assert "time_promise" in voice.check_reply("Зроблю за 5 хвилин.")
    assert "filler_opening" in voice.check_reply("Звісно! Пульт живий.")
    assert "filler_closing" in voice.check_reply("Пульт живий.\nЯкщо будуть питання — звертайся!")
    assert "too_long" in voice.check_reply("слово " * 200)


def test_code_does_not_count_as_english():
    assert voice.check_reply("Запусти команду `python -m dante.voice_bench` і глянь звіт у outbox.") == []


def test_clean_reply_removes_filler_and_escalate():
    out = voice.clean_reply("Звісно, пульт живий.\nESCALATE")
    assert out == "Пульт живий."
    assert voice.clean_reply("Готово.\n\n\n\nДалі.\nЯкщо будуть питання, пиши.") == "Готово.\n\nДалі."


def test_escalation_only_on_last_line():
    assert voice.wants_escalation("Не певен.\nESCALATE")
    assert not voice.wants_escalation("Слово ESCALATE тут посеред речення, але відповідь є.")
    assert not voice.wants_escalation("")


def test_plural_forms():
    assert [voice.plural(n, voice.TASK_FORMS) for n in (1, 2, 5, 11, 21, 22, 25, 112)] == \
        ["задача", "задачі", "задач", "задач", "задача", "задачі", "задач", "задач"]
    assert voice.plural(1, voice.TASK_FORMS) == "задача"
    assert voice.plural(3, voice.TASK_FORMS) == "задачі"
    assert voice.plural(12, voice.TASK_FORMS) == "задач"
    assert voice.plural(21, voice.TASK_FORMS) == "задача"


def test_summary_all_accepted_says_nothing_needed():
    s = voice.summarize_train_status({"a": {"green": True, "accepted": True}})
    assert s.startswith("З 1 задачі прийнято 1") and "нічого не потрібно" in s


def test_summary_lists_review_and_red():
    st = {"a": {"green": True, "accepted": True}, "b": {"green": True, "accepted": False},
          "c": {"green": False}}
    s = voice.summarize_train_status(st, {"b": "Архіваріус"})
    assert s.startswith("З 3 задач прийнято 1.") and "Архіваріус" in s and "c" in s
    assert voice.check_reply(s) == []


def test_summary_empty():
    assert voice.summarize_train_status({}) == "Задач у Залізниці поки немає."


def test_result_block_is_honest_without_checks():
    b = voice.result_block(["змінено calc.py"], [], [], [])
    assert "Перевірки не було" in b and "Від тебе нічого не потрібно" in b


def test_first_sentence():
    assert voice.first_sentence("Пульт живий. Потяг стоїть.") == "Пульт живий."
