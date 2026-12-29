import pytest

from filingproof.agent.path import choose_path
from tests.tables import report

REPORTS = [
    report("AAPL", "Apple", 2024),
    report("AAPL", "Apple", 2025),
    report("IBM", "IBM", 2025),
    report("WMT", "Walmart", 2025),
]


@pytest.mark.parametrize(
    "question",
    [
        "compare apple and ibm sales in 2025",
        "Did Apple earn more than IBM in fiscal 2025?",
        "How did Apple's revenue change from fiscal 2021 to fiscal 2025?",
        "Which company had the highest net income in fiscal 2025?",
        "What was IBM's net margin in fiscal 2025?",
        "How much did Apple's sales grow last year?",
        "Show Walmart's operating income for each year.",
        "What is the trend in Apple's research spending?",
        "What was Apple's revenue over the last five years?",
        "How much has IBM's revenue changed since fiscal 2008?",
        "In which years did IBM's revenue fall?",
        "Rank the companies by revenue.",
        "How fast is Walmart growing?",
        "What was IBM's best year for revenue?",
        "What was Apple's average net income over three years?",
        "What percentage of Walmart's revenue was operating income?",
    ],
)
def test_the_agent_gets_what_one_report_cannot_answer(question):
    assert choose_path(question, REPORTS).name == "agent"


@pytest.mark.parametrize(
    "question",
    [
        "What were Apple's total sales in fiscal 2025?",
        "Why did Apple's iPhone revenue grow in fiscal 2025?",
        "What does Apple's report say about IBM?",
        "What is Walmart's average remaining lease term?",
        "How much is due on IBM's notes due in 2027 and 2030?",
        "What are the risks?",
    ],
)
def test_everything_else_stays_with_one_report(question):
    assert choose_path(question, REPORTS).name == "one"


def test_the_reason_is_given():
    assert choose_path("compare apple and ibm sales", REPORTS).why == "It compares companies."
    assert choose_path("Apple sales in 2024 and 2025", REPORTS).why == "It names several years."
    assert choose_path("What was IBM's margin?", REPORTS).why == (
        "It asks for a calculation or a ranking."
    )
    assert choose_path("What was IBM's tax rate?", REPORTS).why == "One report can answer it."
