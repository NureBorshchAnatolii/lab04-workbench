import pytest

from app.agent import build_workflow
from tests.fixtures import ANSWER, QUESTION, TECH, script
from tests.scripted import ScriptedLlm
from workbench.runner import run_agent
from workbench.service import request_text


def test_team_uses_knowledge_base_context(service):
    events = []
    run = service.run_team(QUESTION, ANSWER, on_event=events.append)
    assert run.ok
    assert run.result.state["kb_context"].startswith("<fragment")
    assert any(e["node"].startswith("retrieve_context") for e in events)
    assert "Процеси і потоки#Різниця" in [s["label"] for s in run.sources]
    assert service.history.get(run.run_id)["stop_reason"] == "approved"


def test_team_without_knowledge_base_gets_not_found():
    team = build_workflow(ScriptedLlm(model="scripted", script=script()))
    result = run_agent(team, request_text(QUESTION, ANSWER))
    assert result.state["kb_context"].startswith("NOT_FOUND")
    assert result.state["scores"]


def test_ask_returns_verified_sources(service):
    answer = service.ask("Які є рівні оцінки відповіді?")
    labels = [s["label"] for s in answer.sources]
    assert answer.text.endswith("[[Рубрика оцінювання#Рівні]].")
    assert answer.invalid_citations == []
    assert "Рубрика оцінювання#Рівні" in labels
    assert answer.sources[0]["url"].startswith("obsidian://open?vault=kb-vault&file=")
    assert "](obsidian://open?vault=kb-vault" in answer.linked_text


def test_ask_flags_citation_that_was_never_found(make_service):
    service = make_service(kb_answer="Так сказано в нотатці [[Вигадана нотатка#Розділ]].")
    answer = service.ask("Які є рівні оцінки відповіді?")
    assert answer.invalid_citations == ["Вигадана нотатка#Розділ"]


def test_save_report_requires_reviewer_and_writes_to_inbox(service):
    run = service.run_team(QUESTION, ANSWER, answer_seconds=61)
    with pytest.raises(ValueError):
        service.save_report(run, reviewer=" ")
    path = service.save_report(run, reviewer="Борщ")
    text = path.read_text(encoding="utf-8")
    assert path.parent.name == "Inbox"
    assert 'approved_by: "Борщ"' in text and "## Час відповіді\n61 с" in text
    assert service.history.get(run.run_id)["saved_path"] == str(path)


def test_rejected_request_is_logged_and_cannot_be_saved(service):
    run = service.run_team(QUESTION, "надто коротко")
    assert not run.ok
    assert "Відповідь закоротка" in run.report
    assert service.history.get(run.run_id)["stop_reason"] == "rejected"
    with pytest.raises(ValueError):
        service.save_report(run, reviewer="Борщ")


def test_risky_result_lists_reasons(make_service):
    service = make_service(script(technical=[{**TECH, "factual_errors": ["Хибне твердження"]}]))
    run = service.run_team(QUESTION, ANSWER)
    assert run.risks == ["знайдено фактичні помилки"]
    assert service.history.get(run.run_id)["details"].count("знайдено фактичні помилки") == 1


def test_history_csv_contains_every_run(service):
    service.run_team(QUESTION, ANSWER)
    service.ask("Які є рівні оцінки відповіді?")
    lines = service.history_csv().splitlines()
    assert lines[0].startswith("id,kind,created")
    assert sum(1 for line in lines if ",team," in line or ",ask," in line) == 2
