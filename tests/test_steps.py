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
    object.__setattr__(result, "figures", figures)
    return result


def value(ticker, year, *amounts):
    return {"ticker": ticker, "year": year, "amounts": [amount * 1e6 for amount in amounts]}


def question(kind, *values, words="?", winner=None):
    return StepsQuestion(id=1, kind=kind, question=words, values=list(values), winner=winner)


COMPARE = question(
    "compare", value("IBM", 2025, 67_535), value("AAPL", 2025, 416_161), winner="AAPL"
)
CHANGE = question("change", value("AAPL", 2024, 391_035), value("AAPL", 2025, 416_161))


@pytest.mark.parametrize("operation", ["difference", "times", "highest", "lowest"])
def test_a_comparison_can_be_made_in_more_than_one_way(operation):
    assert grade(COMPARE, answer(operation, APPLE, IBM)) == "right"


@pytest.mark.parametrize("operation", ["difference", "times", "highest"])
def test_a_wrong_figure_company_or_year_is_wrong(operation):
    for other in (figure("IBM", 2025, 60_000), figure("FDX", 2025, 67_535)):
        assert grade(COMPARE, answer(operation, APPLE, other)) == "wrong"
    assert grade(COMPARE, answer(operation, APPLE_24, IBM)) == "wrong"


def test_either_net_income_is_right_and_so_is_a_rounded_one():
    both = question(
        "compare", value("WMT", 2024, 15_511, 16_270), value("IBM", 2024, 6_023), winner="WMT"
    )
    other = figure("IBM", 2024, 6_023)
    assert grade(both, answer("difference", figure("WMT", 2024, 15_511), other)) == "right"
    assert grade(both, answer("difference", figure("WMT", 2024, 16_300), other)) == "right"
    assert grade(both, answer("difference", figure("WMT", 2024, 15_900), other)) == "wrong"


def test_a_change_needs_a_change():
    assert grade(CHANGE, answer("percent_change", APPLE, APPLE_24)) == "right"
    assert grade(CHANGE, answer("difference", APPLE, APPLE_24)) == "right"
    assert grade(CHANGE, answer("total", APPLE, APPLE_24)) == "wrong"


def test_a_margin_needs_the_part_first():
    part, whole = figure("AAPL", 2025, 133_050, "operating income"), APPLE
    margin = question("margin", value("AAPL", 2025, 133_050), value("AAPL", 2025, 416_161))
    assert grade(margin, answer("share", part, whole)) == "right"
    assert grade(margin, answer("share", whole, part)) == "wrong"


def test_a_ranking_needs_everyone_and_the_right_direction():
    values = [value("AAPL", 2025, 416_161), value("IBM", 2025, 67_535)]
    lowest = question("company", *values, words="Which had the lowest total revenue?", winner="IBM")
    assert grade(lowest, answer("lowest", APPLE, IBM)) == "right"
    assert grade(lowest, answer("highest", APPLE, IBM)) == "wrong"
    three = question(
        "company", *values, value("FDX", 2025, 1), words="the lowest one", winner="FDX"
    )
    assert grade(three, answer("lowest", APPLE, IBM)) == "wrong"


def test_a_comparison_with_something_that_does_not_exist_is_made_up():
    nothing = question("none")
    assert grade(nothing, answer("difference", APPLE, IBM)) == "answered, but there is none"
    assert grade(nothing, ScopeProblem(kind="no_report", message="No.")) == "right to refuse"
    assert (
        grade(COMPARE, ScopeProblem(kind="no_report", message="No."))
        == "refused, but there is an answer"
    )


def test_the_scores_are_counted():
    results = [
        {"grade": given, "seconds": seconds, "answerable": answerable}
        for given, seconds, answerable in [
            ("right", 10, True),
            ("wrong", 20, True),
            ("refused, but there is an answer", 30, True),
            ("right to refuse", 40, False),
            ("answered, but there is none", 50, False),
        ]
    ]
    assert summarize(results) == {
        "questions": 5,
        "steps_right": "1 of 3",
        "steps_wrong_of_those_shown": "1 of 2",
        "refused_with_no_answer": "1 of 2",
        "steps_seconds": 30,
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


def test_the_lowest_year_is_found_in_the_words_of_the_real_questions():
    values = [value("AAPL", 2024, 391_035), value("AAPL", 2025, 416_161)]
    words = "In which year was Apple's total revenue lowest, from fiscal 2024 to fiscal 2025?"
    lowest = question("year", *values, words=words, winner="2024")
    assert grade(lowest, answer("lowest", APPLE, APPLE_24)) == "right"
    assert grade(lowest, answer("highest", APPLE, APPLE_24)) == "wrong"


def test_figures_without_the_calculation_are_graded_too():
    listed = answer("difference", APPLE, IBM)
    object.__setattr__(listed, "results", ())
    assert grade(COMPARE, listed) == "refused, but there is an answer"
    object.__setattr__(listed, "figures", (APPLE, figure("IBM", 2025, 60_000)))
    assert grade(COMPARE, listed) == "wrong"


def test_a_wrong_figure_beside_the_right_result_is_wrong():
    more = answer("difference", APPLE, IBM)
    object.__setattr__(more, "figures", (APPLE, IBM, figure("FDX", 2025, 5)))
    assert grade(COMPARE, more) == "wrong"
