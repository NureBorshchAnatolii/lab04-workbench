import time
from pathlib import Path

from streamlit.testing.v1 import AppTest

from tests.fixtures import ANSWER, QUESTION

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
SAVE = "Зберегти в Obsidian (Inbox)"


def start(service) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["service"] = service
    return at.run()


def fill_form(at: AppTest, question: str = QUESTION, answer: str = ANSWER) -> AppTest:
    at.text_input[0].input(question)
    at.text_area[0].input(answer)
    return next(b for b in at.button if b.label == "Оцінити відповідь").click().run()


def button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def test_three_tabs_and_no_errors(service):
    at = start(service)
    assert not at.exception
    assert [t.label for t in at.tabs] == ["Питання до бази знань", "Команда агентів", "Історія і метрики"]


def test_chat_answer_with_sources(service):
    at = start(service)
    at.chat_input[0].set_value("Які є рівні оцінки відповіді?").run()
    assistant = [m for m in at.chat_message if m.name == "assistant"]
    text = assistant[-1].markdown[0].value
    assert "[Рубрика оцінювання#Рівні](obsidian://open?vault=kb-vault" in text
    assert "Фрагменти, знайдені агентом" in text


def test_chat_history_is_kept_between_actions(service):
    at = start(service)
    at.chat_input[0].set_value("Які є рівні оцінки відповіді?").run()
    at.chat_input[0].set_value("Що таке REST API?").run()
    assert len([m for m in at.chat_message if m.name == "user"]) == 2


def test_team_run_and_human_approval(service):
    at = fill_form(start(service))
    assert any("Оцінка за рубрикою" in md.value for md in at.markdown)
    assert button(at, SAVE).disabled
    at.text_input[1].input("Борщ")
    at.checkbox[0].check().run()
    button(at, SAVE).click().run()
    assert any("Збережено" in s.value for s in at.success)
    assert list((service.vault / "Inbox").glob("*.md"))
    assert button(at, SAVE).disabled


def test_save_stays_disabled_without_reviewer_name(service):
    at = fill_form(start(service))
    at.checkbox[0].check().run()
    assert button(at, SAVE).disabled


def test_timer_measures_answer_time(service):
    at = start(service)
    at.session_state["timer_started"] = time.time() - 50
    at.run()
    button(at, "Зупинити таймер").click().run()
    assert 49 <= at.session_state["timer_result"] <= 60
    assert at.session_state["timer_started"] is None


def test_submitting_stops_running_timer_and_logs_time(service):
    at = start(service)
    at.session_state["timer_started"] = time.time() - 30
    at.run()
    at = fill_form(at)
    run = at.session_state["last_run"]
    assert 29 <= run.answer_seconds <= 40
    assert at.session_state["timer_started"] is None


def test_run_limit_disables_the_form(service):
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["service"] = service
    at.session_state["team_runs"] = 10
    at.run()
    assert button(at, "Оцінити відповідь").disabled


def test_rejected_request_shows_error_and_no_save(service):
    at = fill_form(start(service), answer="надто коротко")
    assert "Відповідь закоротка" in at.error[0].value
    assert not [b for b in at.button if b.label == SAVE]


def test_history_tab_counts_runs(service):
    at = fill_form(start(service))
    assert service.history.summary()["runs"] == 1
    at.run()
    assert not at.exception


def test_missing_configuration_is_reported(monkeypatch):
    monkeypatch.setenv("OBSIDIAN_VAULT", "")
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert "Не вдалося запустити сервіс" in at.error[0].value
