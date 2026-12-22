import pytest

from eval.sus import sus_score


def test_sus_of_alternating_answers_is_75():
    assert sus_score([4, 2, 4, 2, 4, 2, 4, 2, 4, 2]) == 75.0


def test_sus_extremes():
    assert sus_score([5, 1] * 5) == 100.0
    assert sus_score([1, 5] * 5) == 0.0


@pytest.mark.parametrize("answers", [[3] * 9, [3] * 11, [0] + [3] * 9, [6] + [3] * 9])
def test_sus_rejects_invalid_answers(answers):
    with pytest.raises(ValueError):
        sus_score(answers)
