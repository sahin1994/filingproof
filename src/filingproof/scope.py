"""Works out which company and which years a question is about. No model is used."""

import re
from collections.abc import Sequence
from datetime import date

from filingproof.ingest.filings import COMPANIES, column_year
from filingproof.ingest.tables import MONTHS
from filingproof.models import Report, Scope, ScopeProblem

MOST_CHARACTERS = 1000

OTHER_NAMES = {
    "ABT": ["Abbott"],
    "AMD": ["Advanced Micro"],
    "AXP": ["AmEx"],
    "BAC": ["BofA"],
    "BKNG": ["Booking.com"],
    "BMY": ["Bristol Myers"],
    "C": ["Citi", "Citibank"],
    "CL": ["Colgate"],
    "COP": ["Conoco"],
    "CVS": ["CVS"],
    "D": ["Dominion"],
    "DAL": ["Delta"],
    "DE": ["John Deere"],
    "EMR": ["Emerson"],
    "FCX": ["Freeport"],
    "FDX": ["Federal Express"],
    "GOOGL": ["Google"],
    "GS": ["Goldman"],
    "IBM": ["International Business Machines"],
    "JNJ": ["Johnson and Johnson", "J&J"],
    "JPM": ["JPMorgan", "JP Morgan"],
    "KO": ["Coca Cola", "Coke"],
    "LLY": ["Lilly"],
    "LMT": ["Lockheed"],
    "LOW": ["Lowes"],
    "LUV": ["Southwest"],
    "MCD": ["McDonalds"],
    "META": ["Meta", "Facebook"],
    "NEE": ["NextEra"],
    "PG": ["Procter and Gamble", "P&G"],
    "RTX": ["Raytheon"],
    "SHW": ["Sherwin Williams"],
    "SLB": ["Schlumberger"],
    "SPG": ["Simon Property"],
    "TMO": ["Thermo Fisher"],
    "TMUS": ["T Mobile"],
    "UNH": ["UnitedHealth"],
    "UPS": ["United Parcel Service"],
    "WMT": ["Wal-Mart"],
    "XOM": ["Exxon", "Exxon Mobil"],
}
# These are also everyday words, so they have to be written the way the company writes them.
EVERYDAY_NAMES = {
    "Delta", "Dominion", "Dow", "Ford", "Linde", "Meta", "Southwest", "Target", "UPS", "Visa",
}  # fmt: skip
EVERYDAY_TICKERS = {
    "CAT", "COP", "COST", "DAL", "DE", "DIS", "DOW", "EA", "HD", "KO", "LIN", "LOW", "LUV", "MA",
    "MAR", "META", "MS", "PEP", "PG", "SO", "UPS",
}  # fmt: skip

QUARTER = re.compile(
    r"\bq[1-4]\b|\b(first|second|third|fourth|last|each|per) quarter\b|\bquarterly\b|\b10-?q\b",
    re.I,
)
FULL_DATE = re.compile(rf"\b({'|'.join(MONTHS)})\s+(\d{{1,2}}),?\s+((?:19|20)\d\d)\b", re.I)
YEAR = re.compile(r"(?<![\d,.$])(?:19|20)\d\d(?![\d%]|[,.]\d)")
SHORT_YEAR = re.compile(r"\b(?:fy|fiscal(?: year)?)\s?['’]?(\d\d)\b", re.I)


def find_scope(
    question: str,
    reports: Sequence[Report],
    ticker: str | None = None,
    fiscal_year: int | None = None,
) -> Scope | ScopeProblem:
    """The report to read. `ticker` and `fiscal_year` are the user's own choice, and win."""
    question = question.strip()
    if not question:
        return _problem("empty", "Type a question about a company's annual report.")
    if len(question) > MOST_CHARACTERS:
        return _problem(
            "too_long", f"Keep the question under {MOST_CHARACTERS:,} characters. Ask one thing."
        )
    if QUARTER.search(question):
        return _problem("quarter", "Only annual reports are covered. Ask about a full year.")

    if ticker is None:
        found = _companies_in(question)
        if not found:
            return _problem("no_company", "Name one company, such as Apple or Walmart.")
        if len(found) > 1:
            names = " and ".join(COMPANIES[t] for t in found)
            return _problem("many_companies", f"Ask about one company at a time, not {names}.")
        [ticker] = found

    own = sorted((r for r in reports if r.ticker == ticker), key=lambda r: r.fiscal_year)
    company = COMPANIES.get(ticker, ticker)
    if not own:
        return _problem("no_report", f"There are no reports for {company} yet.")

    years = _years_in(question, own[-1])
    chosen = fiscal_year or (years[-1] if years else own[-1].fiscal_year)
    available = [r.fiscal_year for r in own]
    if chosen not in available:
        return _problem(
            "no_report",
            f"There is no {company} report for fiscal {chosen}. "
            f"Choose a year from {available[0]} to {available[-1]}.",
        )
    return Scope(ticker=ticker, fiscal_year=chosen, years=years or (chosen,))


def _problem(kind: str, message: str) -> ScopeProblem:
    return ScopeProblem(kind=kind, message=message)


def _companies_in(question: str) -> list[str]:
    return [ticker for ticker in COMPANIES if _names(ticker, question)]


def _names(ticker: str, question: str) -> bool:
    for name in [COMPANIES[ticker], *OTHER_NAMES.get(ticker, [])]:
        flags = re.NOFLAG if name in EVERYDAY_NAMES else re.IGNORECASE
        pattern = re.escape(name).replace("'", "['’]")
        if re.search(rf"(?<!\w){pattern}(?!\w)", question, flags):
            return True
    if len(ticker) == 1:  # one letter is only a ticker in brackets, as in "Ford (F)"
        return f"({ticker})" in question
    if ticker in EVERYDAY_TICKERS:
        return not question.isupper() and bool(re.search(rf"\b{ticker}\b", question))
    return bool(re.search(rf"\b{ticker}\b", question, re.IGNORECASE))


def _years_in(question: str, report: Report) -> tuple[int, ...]:
    """The fiscal years a question names, oldest first."""
    years = {2000 + int(short) for short in SHORT_YEAR.findall(question)}
    for month, day, year in FULL_DATE.findall(question):
        try:
            end = date(int(year), MONTHS.index(month.lower()) + 1, int(day))
        except ValueError:  # a day that doesn't exist
            years.add(int(year))
        else:
            years.add(column_year(end, report.period_end, report.fiscal_year))
    years |= {int(year) for year in YEAR.findall(FULL_DATE.sub("", question))}
    return tuple(sorted(years))
