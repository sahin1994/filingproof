import html
import re
from collections import Counter

import pytest

from evals.grade import load_questions
from filingproof.config import Settings
from filingproof.ingest.filings import load_reports

FRESH = load_questions("fresh")


def test_twelve_questions_for_each_company_and_fifteen_without_an_answer():
    assert set(Counter(q.ticker for q in FRESH).values()) == {12}
    assert sum(not q.answerable for q in FRESH) == 15


def test_every_question_names_its_year():
    assert all(str(q.fiscal_year) in q.question for q in FRESH)


def plain_text(report):
    """The filing without its tags and spaces. It doesn't rely on the app's own reader."""
    pages = " ".join(path.read_text(errors="ignore") for path in report.paths)
    return "".join(html.unescape(re.sub(r"<[^>]+>", "", pages)).split())


@pytest.mark.parametrize("ticker", ["AAPL", "WMT", "IBM", "COP", "FDX"])
def test_every_expected_quote_is_in_the_filing(ticker):
    if not (Settings().data_dir / "manifest.json").exists():
        pytest.skip("needs the filings")
    reports = {r.fiscal_year: r for r in load_reports(Settings().data_dir, [ticker])}
    for question in (q for q in FRESH if q.ticker == ticker and q.answerable):
        pattern = question.expected_pattern.replace(" ", "")
        assert re.search(pattern, plain_text(reports[question.fiscal_year])), question.question
