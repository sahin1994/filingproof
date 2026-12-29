"""Works out which company and which years a question is about. No model is used."""

import re
from collections.abc import Mapping, Sequence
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
COMPARING = re.compile(
    r"\b(?:compar\w*|versus|vs|than|both|differ\w*|between|combined|together)\b", re.I
)
YEAR = re.compile(r"(?<![\d,.$])(?:19|20)\d\d(?![\d%]|[,.]\d)")
FISCAL_YEAR = re.compile(r"\b(?:fy|fiscal(?: year)?)\s?((?:19|20)\d\d)\b", re.I)
NAMED_REPORT = re.compile(r"\b((?:19|20)\d\d) (?:annual )?(?:report|filing|10-?k)\b", re.I)
SHORT_YEAR = re.compile(r"\b(?:fy|fiscal(?: year)?)\s?['’]?(\d\d)\b", re.I)


def find_scope(
    question: str,
    reports: Sequence[Report],
    ticker: str | None = None,
    fiscal_year: int | None = None,
) -> Scope | ScopeProblem:
    """The report to read. `ticker` and `fiscal_year` are the user's own choice, and win."""
    question = question.strip()
    problem = cannot_be_asked(question)
    if problem:
        return problem

    if ticker is None:
        found = companies_in(question)
        if not found:
            return _problem("no_company", "Name one company, such as Apple or Walmart.")
        if len(found) > 1 and is_a_comparison(question, found):
            names = " and ".join(COMPANIES[t] for t in found)
            return _problem("many_companies", f"Ask about one company at a time, not {names}.")
        ticker = _main_company(question, found)

    own = sorted((r for r in reports if r.ticker == ticker), key=lambda r: r.fiscal_year)
    company = COMPANIES.get(ticker, ticker)
    if not own:
        return _problem("no_report", f"There are no reports for {company} yet.")

    years = years_in(question, own[-1])
    named = NAMED_REPORT.search(question)
    chosen = fiscal_year or (int(named[1]) if named else max(years, default=own[-1].fiscal_year))
    available = [r.fiscal_year for r in own]
    if chosen not in available:
        return _problem(
            "no_report",
            f"There is no {company} report for fiscal {chosen}. "
            f"Choose a year from {available[0]} to {available[-1]}.",
        )
    return Scope(ticker=ticker, fiscal_year=chosen, years=years or (chosen,))


def cannot_be_asked(question: str) -> ScopeProblem | None:
    """What is wrong with a question, whichever report it is about."""
    if not question.strip():
        return _problem("empty", "Type a question about a company's annual report.")
    if len(question) > MOST_CHARACTERS:
        return _problem(
            "too_long", f"Keep the question under {MOST_CHARACTERS:,} characters. Ask one thing."
        )
    if QUARTER.search(question):
        return _problem("quarter", "Only annual reports are covered. Ask about a full year.")
    return None


def _problem(kind: str, message: str) -> ScopeProblem:
    return ScopeProblem(kind=kind, message=message)


def companies_in(question: str) -> dict[str, re.Match]:
    """Each company in the question and where it is first named, in that order."""
    found = {ticker: _find_name(ticker, question) for ticker in COMPANIES}
    named = {ticker: match for ticker, match in found.items() if match}
    return dict(sorted(named.items(), key=lambda item: item[1].start()))


def _find_name(ticker: str, question: str) -> re.Match | None:
    matches = []
    for name in [COMPANIES[ticker], *OTHER_NAMES.get(ticker, [])]:
        flags = re.NOFLAG if name in EVERYDAY_NAMES else re.IGNORECASE
        pattern = re.escape(name).replace("'", "['’]")
        matches.append(re.search(rf"(?<!\w){pattern}(?!\w)", question, flags))
    if len(ticker) == 1:  # one letter is only a ticker in brackets, as in "Ford (F)"
        matches.append(re.search(rf"\({ticker}\)", question))
    elif ticker not in EVERYDAY_TICKERS:
        matches.append(re.search(rf"\b{ticker}\b", question, re.IGNORECASE))
    elif not question.isupper():
        matches.append(re.search(rf"\b{ticker}\b", question))
    return min((m for m in matches if m), key=lambda m: m.start(), default=None)


def is_a_comparison(question: str, found: Mapping[str, re.Match]) -> bool:
    """Is it about both companies, or about one and what its report says of the other?"""
    first, second = list(found.values())[:2]
    between = question[first.end() : second.start()]
    side_by_side = re.fullmatch(r"(?:['’]s?)?\s*(?:,|&|/|,?\s*(?:and|or))\s*", between, re.I)
    owners = sum(_is_owner(question, match) for match in found.values())
    return bool(side_by_side or COMPARING.search(question)) or owners > 1


def _main_company(question: str, found: Mapping[str, re.Match]) -> str:
    """The one whose report it is, as in "Walmart's report", or else the first one named."""
    owners = [ticker for ticker, match in found.items() if _is_owner(question, match)]
    return (owners or list(found))[0]


def _is_owner(question: str, match: re.Match) -> bool:
    return bool(re.match(r"['’]", question[match.end() :]))


def years_in(question: str, report: Report) -> tuple[int, ...]:
    """The fiscal years a question names, oldest first.

    A year well after the latest report, as in "its 2030 goal", is what the question is about and
    not the year of a report. "Fiscal 2030" is.
    """
    years = {2000 + int(short) for short in SHORT_YEAR.findall(question)}
    for month, day, year in FULL_DATE.findall(question):
        try:
            end = date(int(year), MONTHS.index(month.lower()) + 1, int(day))
        except ValueError:  # a day that doesn't exist
            years.add(int(year))
        else:
            years.add(column_year(end, report.period_end, report.fiscal_year))
    years |= {int(year) for year in FISCAL_YEAR.findall(question)}
    others = {int(year) for year in YEAR.findall(FULL_DATE.sub("", question))}
    years |= {year for year in others if year <= report.fiscal_year + 1}
    return tuple(sorted(years))
