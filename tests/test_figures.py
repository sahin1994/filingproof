import re

from evals.figures import annual_value, make_questions
from evals.grade import grade, load_questions
from tests.tables import report

REPORT = report().model_copy(update={"accession": "A-24"})  # Apple, year to 28 September 2024
YEAR = dict(start="2023-10-01", end="2024-09-28", accn="A-24")


def facts(**tags):
    """Facts in the SEC's layout. Each tag gives a list of entries."""
    return {tag: {"units": {"USD": entries}} for tag, entries in tags.items()}


def test_only_full_years_from_the_same_filing_are_used():
    quarter = YEAR | dict(start="2024-06-30", val=1)
    other_filing = YEAR | dict(accn="A-25", val=2)
    year_before = YEAR | dict(start="2022-09-25", end="2023-09-30", val=3)
    full = YEAR | dict(val=391_035_000_000)
    data = facts(Revenues=[quarter, other_filing, year_before, full])
    assert annual_value(data, ["Revenues"], REPORT) == 391_035_000_000
    assert annual_value(facts(Revenues=[quarter]), ["Revenues"], REPORT) is None


def test_balance_sheet_figures_use_the_period_end():
    now = dict(end="2024-09-28", accn="A-24", val=364_980_000_000)
    before = dict(end="2023-09-30", accn="A-24", val=352_583_000_000)
    assert annual_value(facts(Assets=[before, now]), ["Assets"], REPORT) == 364_980_000_000


def test_the_first_tag_a_company_uses_wins():
    data = facts(Sales=[YEAR | dict(val=5)], Revenues=[YEAR | dict(val=7)])
    assert annual_value(data, ["Revenues", "Sales"], REPORT) == 7
    assert annual_value(data, ["Missing", "Sales"], REPORT) == 5


def test_questions_name_the_company_and_fiscal_year():
    data = facts(Assets=[dict(end="2024-09-28", accn="A-24", val=364_980_000_000)])
    [question] = make_questions(REPORT, data, first_id=1)
    assert "Apple" in question.question and "fiscal 2024" in question.question
    assert (question.ticker, question.expected_value) == ("AAPL", 364_980_000_000)
    assert re.search(question.expected_pattern, "Total assets  $  364,980")


def test_a_tax_benefit_counts_as_below_zero():
    data = facts(IncomeTaxExpenseBenefit=[YEAR | dict(val=-864_000_000)])
    [question] = make_questions(REPORT, data, first_id=1)
    assert grade(question, "It had an income tax benefit of $864 million.") == "right"
    assert grade(question, "The provision for income taxes was $864 million.") == "wrong"
    positive = question.model_copy(update={"expected_value": 864_000_000})
    sentence = "The provision for (benefit from) income taxes was $864 million."
    assert grade(positive, sentence) == "right"


def test_the_saved_set_is_complete():
    questions = load_questions("figures")
    assert len({q.id for q in questions}) == len(questions) > 250
    assert {q.ticker for q in questions} == {"AAPL", "WMT", "IBM", "COP", "FDX"}
