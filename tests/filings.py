"""Real filings for the tests, read once and shared."""

from functools import cache
from pathlib import Path

from filingproof.ingest.filings import load_reports
from filingproof.ingest.sections import read_sections

FIVE = ["AAPL", "WMT", "IBM", "COP", "FDX"]


@cache
def reports(ticker):
    return {r.fiscal_year: r for r in load_reports(Path("data"), [ticker])}


@cache
def sections(ticker, year):
    return read_sections(reports(ticker)[year])


def latest_sections(ticker):
    return sections(ticker, max(reports(ticker)))
