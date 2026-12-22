import pytest

pytest.importorskip("gradio")

import gradio_app as g
from tests.fixtures import ANSWER, QUESTION


def test_ask_handler_returns_chat_messages(service):
    history, cleared = g.ask_handler(service, [], "Які є рівні оцінки відповіді?")
    assert cleared == ""
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[1]["content"]


def test_ask_handler_ignores_empty_question(service):
    history, _ = g.ask_handler(service, [], "   ")
    assert history == []


def test_team_handler_rejects_empty_input(service):
    out = g.team_handler(service, 0, None, "", "")
    assert out[0] is None
    assert out[1] == 0
    assert "Введіть" in out[2]


def test_team_handler_runs_and_counts(service):
    out = g.team_handler(service, 0, None, QUESTION, ANSWER)
    run, runs = out[0], out[1]
    assert run is not None and run.ok
    assert runs == 1
    assert "Оцінка за рубрикою" in out[4]


def test_team_handler_limit(service):
    out = g.team_handler(service, g.MAX_TEAM_RUNS, None, QUESTION, ANSWER)
    assert out[0] is None
    assert "Ліміт" in out[2]


def test_save_requires_confirmation_and_name(service):
    out = g.team_handler(service, 0, None, QUESTION, ANSWER)
    run = out[0]
    assert "Потрібні" in g.save_handler(service, run, "", True)
    assert "Потрібні" in g.save_handler(service, run, "Іван", False)
    assert "Збережено" in g.save_handler(service, run, "Іван", True)


def test_history_handler_reports_runs(service):
    g.team_handler(service, 0, None, QUESTION, ANSWER)
    text, frame = g.history_handler(service)
    assert "Запусків" in text
    assert len(frame) == 1


def test_ui_builds(service):
    assert g.build_ui(service) is not None
