"""Looks things up with the version 1 engine, across the years of a company.

An annual report shows two or three years side by side, counted in the same way. Companies restate
older years, so figures for several years come from one row, or from rows with a year in common.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from filingproof.agent.figures import Figure, read_figures
from filingproof.answer.pipeline import Engine, answer
from filingproof.config import Settings
from filingproof.ingest.filings import COMPANIES
from filingproof.models import Answer, Frozen, Report, ScopeProblem

YEARS_BACK = 2  # an annual report shows at most the two years before its own
SAME = 0.005  # closer than this is rounding, not a restated figure
Hear = Callable[[str, str, Any], None]  # "start" or "done", the step, and what it found


class OutOfReadings(Exception):
    """The agent has read as many reports as it may for one question."""


@dataclass(frozen=True)
class Reading:
    """One question to one report."""

    id: str
    report: Report
    question: str
    answer: Answer


class Statement(Frozen):
    """A checked sentence from one report, shown as it is."""

    id: str = ""
    ticker: str
    company: str
    year: int
    text: str
    doubt: str | None
    reading: str


class Missing(Frozen):
    """What could not be found. No year means the whole company."""

    ticker: str
    year: int | None = None
    text: str


class Restated(Frozen):
    """A year that a later report shows with another amount."""

    company: str
    measure: str
    year: int
    newer: Figure
    older: Figure


@dataclass
class Found:
    figures: list[Figure] = field(default_factory=list)  # newest first
    missing: list[Missing] = field(default_factory=list)
    restated: list[Restated] = field(default_factory=list)
    # Years from separate reports with no year in common, so a restated figure wouldn't show.
    not_linked: list[tuple[int, int]] = field(default_factory=list)


class Lookup:
    def __init__(
        self,
        engine: Engine,
        settings: Settings,
        most: int = 12,
        hear: Hear = lambda kind, step, found: None,
    ) -> None:
        self.engine = engine
        self.settings = settings
        self.most = most
        self.hear = hear
        self.readings: dict[str, Reading] = {}
        self.reports: dict[str, dict[int, Report]] = {}
        for report in engine.store.reports():
            self.reports.setdefault(report.ticker, {})[report.fiscal_year] = report
        self._done: dict[tuple, Reading | str] = {}

    def figures(self, ticker: str, measure: str, years: Sequence[int]) -> Found:
        """One figure for each year, and what is missing or was restated."""
        measure = " ".join(measure.lower().split())
        found = Found()
        own = self.reports.get(ticker)
        if not own:
            found.missing.append(Missing(ticker=ticker, text=no_report(ticker)))
            return found
        known: dict[int, Figure] = {}
        shared: int | None = None  # the oldest year in the last row, to go back from
        last: Report | None = None  # the report that row is from
        basis = 0
        wanted = []
        for year in sorted(set(years), reverse=True):
            if _report_for(year, own):
                wanted.append(year)
            else:
                company = COMPANIES.get(ticker, ticker)
                text = f"{company} has no report that covers fiscal {year}."
                found.missing.append(Missing(ticker=ticker, year=year, text=text))
        while wanted:
            goal = wanted[0]
            if goal in known:
                wanted.pop(0)
                continue
            if last and last.fiscal_year - YEARS_BACK <= goal:
                # The row lacked this year, but the same report may give it somewhere else.
                row = self._row(last, measure, goal, [])
                if row and not row[0].doubt:
                    for figure in row:
                        known.setdefault(figure.year, figure.model_copy(update={"basis": basis}))
                    shared = min(known)
                    continue
            linked = shared is not None and shared in own and shared > goal
            year = shared if linked else goal
            report = _report_for(year, own)
            row = self._row(report, measure, year, found.missing if not linked else [])
            if not row:
                shared = None if linked else shared
                if not linked:
                    wanted.pop(0)
                continue
            if linked and not (row[0].doubt or known[year].doubt):
                if not _same(row[0], known[year]):
                    basis += 1
                    found.restated.append(
                        Restated(
                            company=row[0].company,
                            measure=measure,
                            year=year,
                            newer=known[year],
                            older=row[0],
                        )
                    )
            elif known and not linked:
                basis += 1  # it may have been restated in between, and nothing would show it
                found.not_linked.append((min(known), goal))
            for figure in row:
                known.setdefault(figure.year, figure.model_copy(update={"basis": basis}))
            oldest = min(f.year for f in row)
            shared = oldest if oldest < year else None
            last = report
        asked = set(years)
        found.figures = [known[y] for y in sorted(known, reverse=True) if y in asked]
        return found

    def statement(
        self, ticker: str, year: int, question: str
    ) -> tuple[Statement | None, str | None]:
        """A checked sentence, or why there is none."""
        reading = self._read(ticker, year, question)
        if isinstance(reading, str):
            return None, reading
        given = reading.answer
        doubts = [c.detail for c in given.checks if c.status == "nearby"]
        return Statement(
            ticker=ticker,
            company=reading.report.company,
            year=reading.report.fiscal_year,
            text=given.sentence,
            doubt=doubts[0] if doubts else None,
            reading=reading.id,
        ), None

    def _row(self, report: Report, measure: str, year: int, missing: list[Missing]) -> list[Figure]:
        """The figure for a year, then the older ones beside it.

        The first answer can come from a table about one part of the company. If it is unclear, one
        more question asks for the consolidated figure.
        """
        found: list[Figure] = []
        for name in (measure, f"consolidated {measure}"):
            question = f"What was {report.company}'s {name} in fiscal {year}?"
            reading = self._read(report.ticker, report.fiscal_year, question)
            row = [] if isinstance(reading, str) else read_figures(reading.answer, measure, report)
            if row and (not found or not row[0].doubt):
                older = [f for f in row[1:] if f.year < year]
                found = [f.model_copy(update={"reading": reading.id}) for f in [row[0], *older]]
            if (found and not found[0].doubt) or "consolidated" in measure:
                break
        if not found:
            text = (
                f"{report.company}'s fiscal {report.fiscal_year} report gave no clear amount "
                f"for {measure}."
            )
            missing.append(Missing(ticker=report.ticker, year=year, text=text))
        return found

    def _read(self, ticker: str, report_year: int, question: str) -> Reading | str:
        """Ask the engine, unless it was asked before. A string says why there is no answer."""
        key = (ticker, report_year, question.casefold())
        if key in self._done:
            return self._done[key]
        if ticker not in self.reports:
            return no_report(ticker)
        if len(self._done) >= self.most:
            raise OutOfReadings
        given = answer(
            question,
            self.engine,
            self.settings,
            ticker=ticker,
            fiscal_year=report_year,
            on_step=lambda step: self.hear("start", step, None),
            on_done=lambda step, found: self.hear("done", step, found),
        )
        if isinstance(given, ScopeProblem):
            return given.message
        if given.sentence is None:
            result = (
                "The report has no answer to this."
                if given.status == "not_found"
                else "An answer was found, but it failed a check, so it can't be used."
            )
        else:
            report = self.reports[ticker][report_year]
            result = Reading(f"R{len(self.readings) + 1}", report, question, given)
            self.readings[result.id] = result
        self._done[key] = result
        return result


def no_report(ticker: str) -> str:
    return f"There is no {COMPANIES.get(ticker, ticker)} report to read yet."


def _report_for(year: int, own: dict[int, Report]) -> Report | None:
    """The year's own report, or the first one after it that still shows the year."""
    return next((own[y] for y in range(year, year + YEARS_BACK + 1) if y in own), None)


def _same(a: Figure, b: Figure) -> bool:
    return abs(a.amount - b.amount) <= SAME * max(abs(a.amount), abs(b.amount))
