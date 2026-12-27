import pytest

from evals.grade import Question, grade, passage_found
from tests.fakes import passage


def question(value=404_548_000_000, year=2026, answerable=True):
    return Question(
        id=1,
        ticker="AAPL",
        fiscal_year=year,
        question="What were Apple's total assets at the end of fiscal 2026?",
        answerable=answerable,
        expected_pattern=r"Total assets\s+\$?\s*404,548",
        expected_value=value,
    )


@pytest.mark.parametrize(
    "sentence",
    [
        "Total assets were $404,548 million.",
        "Total assets were $404.5 billion in fiscal 2026.",
        "At September 26, 2026, they were $404,548,000,000.",
        "They were $404,548 million in 2026, up from $359,241 million in 2025.",
        "They were $350,000 million without leases and $404,548 million in total.",
    ],
)
def test_figure_is_right_in_any_scale(sentence):
    assert grade(question(), sentence) == "right"


@pytest.mark.parametrize(
    "sentence",
    ["They were $404.4 billion.", "They were $404,548.", "They were $404,548 billion.", "Large."],
)
def test_figure_outside_its_rounding_is_wrong(sentence):
    assert grade(question(), sentence) == "wrong"


def test_wrong_year_is_wrong():
    assert grade(question(), "Total assets were $404,548 million in fiscal 2025.") == "wrong"
    assert grade(question(), "They were $359,241 million.") == "wrong"


def test_the_sign_has_to_be_right():
    loss = question(value=-2_701_000_000)
    assert grade(loss, "It had a net loss of $2,701 million.") == "right"
    assert grade(loss, "Net income (loss) was $(2,701) million.") == "right"
    assert grade(loss, "Net income was $2,701 million.") == "wrong"
    assert grade(question(value=2_701_000_000), "It lost: a loss of $2,701 million.") == "wrong"


def test_amounts_per_share():
    assert grade(question(value=11.14), "Diluted earnings were $11.14 per share.") == "right"


def test_refusing_an_answerable_question_is_counted_apart_from_a_wrong_answer():
    assert grade(question(), None) == "refused, but there is an answer"
    assert grade(question(answerable=False), None) == "right to refuse"
    assert grade(question(answerable=False), "They were $5.") == "answered, but there is none"


def test_text_answers_are_left_for_a_person():
    assert grade(question(value=None), "Sales of phones grew.") == "needs a person"


def test_expected_passage_is_found_whatever_the_spacing():
    passages = [passage(1, "Risk"), passage(2, "Total assets  $  404,548  $  359,241")]
    assert passage_found(question(), passages)
    assert not passage_found(question(), passages[:1])
