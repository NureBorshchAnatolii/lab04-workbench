from app.nodes import drafts_text, label, render_report


def test_drafts_text_agrees_with_number():
    assert drafts_text(1) == "1 чернетки"
    assert drafts_text(2) == "2 чернеток"
    assert drafts_text(3) == "3 чернеток"


def test_unknown_criterion_is_kept_as_is():
    assert label("depth") == "Глибина"
    assert label("other") == "other"


def test_report_uses_ukrainian_criterion_names():
    state = {
        "scores": {"accuracy": {"score": 2, "evidence": "x", "comment": "c"}},
        "draft": {"improvements": [{"criterion": "depth", "advice": "a"}]},
        "drafts": 1,
    }
    text = render_report(state)
    assert "| Точність |" in text
    assert "**Глибина**: a" in text
    assert "після 1 чернетки" in text
    assert "accuracy" not in text
