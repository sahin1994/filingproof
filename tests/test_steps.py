import pytest

from evals.figures import annual_value
from evals.steps import StepsQuestion, grade, summarize
from filingproof.agent.calculate import calculate
from filingproof.models import ScopeProblem
from tests.agent.test_calculate import APPLE, APPLE_24, IBM, figure
from tests.agent.test_run import COMPARED, ask
from tests.tables import report


def answer(operation, *figures):
    """An agent's answer whose first result is this calculation."""
    result, _ = ask(*COMPARED)
    object.__setattr__(result, "results", (calculate(operation, figures),))
    return result


def question(kind, **more):
    wanted = {"question": "?", "measure": "total revenue", "companies": ["AAPL"], "years": [2025]}
    return StepsQuestion(id=1, kind=kind, **wanted | more)


COMPARE = question("compare", companies=["AAPL", "IBM"], amount=348_626e6, winner="AAPL")
CHANGE = question("change", years=[2024, 2025], amount=6.4255)


@pytest.mark.parametrize("operation", ["difference", "times", "highest", "lowest"])
def test_a_comparison_can_be_made_in_more_than_one_way(operation):
    assert grade(COMPARE, answer(operation, APPLE, IBM)) == "right"


def test_a_wrong_figure_company_or_year_is_wrong():
    assert grade(COMPARE, answer("difference", APPLE, figure("IBM", 2025, 60_000))) == "wrong"
    assert grade(COMPARE, answer("difference", APPLE, figure("FDX", 2025, 67_535))) == "wrong"
    assert grade(COMPARE, answer("difference", APPLE_24, IBM)) == "wrong"
    assert grade(COMPARE, answer("times", APPLE, figure("IBM", 2025, 60_000))) == "wrong"


def test_a_change_is_graded_in_percent():
    assert grade(CHANGE, answer("percent_change", APPLE, APPLE_24)) == "right"
    assert grade(CHANGE, answer("difference", APPLE, APPLE_24)) == "right"
    assert grade(CHANGE, answer("times", APPLE, APPLE_24)) == "wrong"


def test_a_ranking_needs_everyone_and_the_right_direction():
    ranking = question(
        "company",
        question="Which had the lowest total revenue?",
        companies=["AAPL", "IBM"],
        amount=67_535e6,
        winner="IBM",
    )
    assert grade(ranking, answer("lowest", APPLE, IBM)) == "right"
    assert grade(ranking, answer("highest", APPLE, IBM)) == "wrong"
    alone = ranking.model_copy(update={"companies": ["AAPL", "IBM", "FDX"]})
    assert grade(alone, answer("lowest", APPLE, IBM)) == "wrong"


def test_a_comparison_with_something_that_does_not_exist_is_made_up():
    nothing = question("none")
    assert grade(nothing, answer("difference", APPLE, IBM)) == "made up"
    assert grade(nothing, ScopeProblem(kind="no_report", message="No.")) == "right to refuse"
    assert grade(COMPARE, ScopeProblem(kind="no_report", message="No.")) == "no answer"


def test_the_scores_are_counted():
    results = [
        {"kind": kind, "grade": given, "seconds": seconds}
        for kind, given, seconds in [
            ("compare", "right", 10),
            ("change", "wrong", 20),
            ("year", "no answer", 30),
            ("none", "right to refuse", 40),
            ("none", "made up", 50),
        ]
    ]
    assert summarize(results) == {
        "questions": 5,
        "steps_right": "1 of 3",
        "steps_wrong_of_those_shown": "1 of 2",
        "steps_no_answer": "1 of 3",
        "refused_with_no_answer": "1 of 2",
        "typical_seconds": 30,
    }


def test_an_older_year_is_read_as_a_later_report_gives_it():
    old, new = report("IBM", "IBM", 2020), report("IBM", "IBM", 2021)
    old = old.model_copy(update={"accession": "old"})
    new = new.model_copy(update={"accession": "new"})
    entries = [
        {"accn": accession, "end": old.period_end.isoformat(), "val": value}
        for accession, value in [("old", 73_620), ("new", 55_179)]
    ]
    data = {"Revenues": {"units": {"USD": entries}}}
    assert annual_value(data, ["Revenues"], old) == 73_620
    assert annual_value(data, ["Revenues"], old, told_in=new) == 55_179
