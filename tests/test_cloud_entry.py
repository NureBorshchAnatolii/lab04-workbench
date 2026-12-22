from pathlib import Path

from streamlit.testing.v1 import AppTest

ENTRY = str(Path(__file__).resolve().parents[1] / "demo_app.py")


def test_cloud_entry_starts_without_secrets(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    at = AppTest.from_file(ENTRY, default_timeout=60).run()
    assert not at.exception
    assert len(at.tabs) == 3
    assert any("демо" in w.value.lower() for w in at.sidebar.warning)


def test_cloud_entry_evaluates_with_scripted_models(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    from tests.fixtures import ANSWER, QUESTION

    at = AppTest.from_file(ENTRY, default_timeout=60).run()
    at.text_input[0].input(QUESTION)
    at.text_area[0].input(ANSWER)
    at = next(b for b in at.button if b.label == "Оцінити відповідь").click().run()
    assert not at.exception
    assert any("Оцінка за рубрикою" in m.value for m in at.markdown)
