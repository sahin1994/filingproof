from datetime import date

import pytest

from filingproof.ingest.filings import COMPANIES
from filingproof.models import Scope, ScopeProblem
from filingproof.scope import find_scope
from tests.tables import report


def reports_for(ticker, years):
    return [report(ticker, COMPANIES[ticker], y, date(y, 12, 31)) for y in years]


REPORTS = [
    *reports_for("AAPL", range(2021, 2027)),
    *reports_for("WMT", range(2021, 2027)),
    *reports_for("FDX", range(2021, 2027)),
    *reports_for("TGT", range(2020, 2026)),
    *reports_for("GM", range(2020, 2026)),
    *reports_for("GE", range(2020, 2026)),
]


@pytest.mark.parametrize(
    "question, ticker, year, years",
    [
        ("What were Apple's total assets in fiscal 2024?", "AAPL", 2024, (2024,)),
        ("what were apple's total assets", "AAPL", 2026, (2026,)),  # the latest report
        ("WALMART net sales FY24", "WMT", 2024, (2024,)),
        ("How did FDX revenue change from 2023 to 2024?", "FDX", 2024, (2023, 2024)),
        ("FedEx revenue, FY2023 vs FY'24", "FDX", 2024, (2023, 2024)),
        ("Target sales in 2023", "TGT", 2023, (2023,)),
        ("General Motors sales in 2023", "GM", 2023, (2023,)),
        ("Did Apple sell 2,024 stores in fiscal 2025?", "AAPL", 2025, (2025,)),
    ],
)
def test_scope(question, ticker, year, years):
    assert find_scope(question, REPORTS) == Scope(ticker=ticker, fiscal_year=year, years=years)


@pytest.mark.parametrize(
    "question, kind",
    [
        ("", "empty"),
        ("  \n ", "empty"),
        ("word " * 400, "too_long"),
        ("What was revenue in 2024?", "no_company"),
        ("Compare Apple and Walmart", "many_companies"),
        ("Apple sales in Q2 2024", "quarter"),
        ("Apple sales in the second quarter of 2024", "quarter"),
        ("Apple's sales in fiscal 2015", "no_report"),
    ],
)
def test_problems(question, kind):
    problem = find_scope(question, REPORTS)
    assert isinstance(problem, ScopeProblem)
    assert problem.kind == kind


def test_a_missing_year_lists_the_years_that_exist():
    problem = find_scope("Apple's sales in fiscal 2015", REPORTS)
    assert "2021 to 2026" in problem.message


def test_everyday_words_are_not_companies():
    scope = find_scope("What is the target for margins at Apple?", REPORTS)
    assert scope.ticker == "AAPL"
    assert find_scope("What is the target in general?", REPORTS).kind == "no_company"


def test_a_full_date_becomes_the_fiscal_year_it_ends():
    target = report("TGT", "Target", 2025, date(2026, 1, 31))
    scope = find_scope("What were Target's total assets as of January 31, 2026?", [target])
    assert (scope.fiscal_year, scope.years) == (2025, (2025,))


def test_a_company_that_is_not_indexed_is_named():
    problem = find_scope("What was Microsoft's revenue in 2024?", REPORTS)
    assert problem.kind == "no_report"
    assert "Microsoft" in problem.message


@pytest.mark.parametrize(
    "question, ticker",
    [
        ("fdx revenue", "FDX"),
        ("How low did GM margins go?", "GM"),
        ("What did Google spend on research?", "GOOGL"),
        ("IBM COST OF SALES", "IBM"),
        ("Costco and its ups and downs", "COST"),
        ("Did Ford (F) cut costs?", "F"),
        ("Johnson and Johnson sales", "JNJ"),
        ("Meta's ad sales", "META"),
        ("What meta trends does Nike name?", "NKE"),
    ],
)
def test_other_ways_to_name_a_company(question, ticker):
    assert find_scope(question, reports_for(ticker, [2024])).ticker == ticker


def test_the_users_choice_wins():
    scope = find_scope("Apple sales in 2024", REPORTS, ticker="WMT", fiscal_year=2023)
    assert (scope.ticker, scope.fiscal_year) == ("WMT", 2023)
    assert find_scope("Net sales", REPORTS, ticker="WMT").ticker == "WMT"


def test_a_chosen_report_keeps_the_years_in_the_question():
    scope = find_scope("Apple sales in 2022", REPORTS, fiscal_year=2024)
    assert scope == Scope(ticker="AAPL", fiscal_year=2024, years=(2022,))


@pytest.mark.parametrize(
    "question, fiscal_year, years",
    [
        ("What is Apple's 2030 carbon goal?", 2026, (2026,)),
        ("What does Apple plan by 2030, per the fiscal 2023 report?", 2023, (2023,)),
        ("What did Apple say in 2024 about its 2030 goal?", 2024, (2024,)),
        ("What does Apple expect for 2025, per its fiscal 2023 report?", 2023, (2023, 2025)),
        ("How did Apple's sales change from fiscal 2023 to 2024?", 2024, (2023, 2024)),
    ],
)
def test_a_goal_year_does_not_choose_the_report(question, fiscal_year, years):
    scope = find_scope(question, REPORTS)
    assert scope == Scope(ticker="AAPL", fiscal_year=fiscal_year, years=years)


def test_a_fiscal_year_or_the_next_year_without_a_report_is_said():
    assert find_scope("Apple's sales in fiscal 2030", REPORTS).kind == "no_report"
    assert find_scope("Apple's sales in 2027", REPORTS).kind == "no_report"
    assert find_scope("Apple's sales in 2019", REPORTS).kind == "no_report"


@pytest.mark.parametrize(
    "question, ticker",
    [
        ("What does Apple say about competition from Google and Samsung?", "AAPL"),
        ("Does Walmart's annual report mention Amazon?", "WMT"),
        ("Is Amazon named as a rival in Walmart's report?", "WMT"),
        ("Did Apple's CRM spending rise?", "AAPL"),
    ],
)
def test_a_second_company_can_be_what_the_question_is_about(question, ticker):
    assert find_scope(question, REPORTS).ticker == ticker


@pytest.mark.parametrize(
    "question",
    [
        "Apple and Walmart revenue",
        "Who sold more, Apple or Walmart?",
        "Is Apple's revenue higher than Walmart's?",
        "How do Apple's margins differ from those of Walmart?",
        "Apple vs Walmart margins",
    ],
)
def test_comparing_two_companies_is_still_refused(question):
    assert find_scope(question, REPORTS).kind == "many_companies"
