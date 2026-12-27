"""The types that pass between the steps."""

from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from filingproof.config import Settings

NOT_READABLE = "tables not readable"  # added to the section name of a passage
Unit = Literal["thousands", "millions", "billions"]


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class Report(Frozen):
    """One annual report. `paths` holds the main file, then any exhibit."""

    ticker: str
    company: str
    fiscal_year: int
    period_end: date
    filed: date
    accession: str
    url: str
    paths: tuple[Path, ...]

    @property
    def id(self) -> str:
        return f"{self.ticker}-{self.fiscal_year}"


class Section(Frozen):
    name: str
    text: str


class TableRow(Frozen):
    label: str
    values: tuple[str, ...]


class Table(Frozen):
    """`years[i]` is the fiscal year of `values[i]` in every row. None means unknown."""

    unit: Unit | None
    years: tuple[int | None, ...]
    rows: tuple[TableRow, ...]


class Passage(Frozen):
    id: str
    report_id: str
    section: str
    position: int
    label: str
    text: str
    url: str
    table: Table | None = None


class Scope(Frozen):
    """The report to read, and the years the question asks about."""

    ticker: str
    fiscal_year: int
    years: tuple[int, ...]

    @property
    def report_id(self) -> str:
        return f"{self.ticker}-{self.fiscal_year}"


class ScopeProblem(Frozen):
    kind: Literal["empty", "too_long", "no_company", "many_companies", "quarter", "no_report"]
    message: str


class Draft(Frozen):
    """What the model wrote. `passage_number` counts from 1."""

    sentence: str
    passage_number: int
    quote: str


class Check(Frozen):
    name: Literal["quote", "numbers", "unit", "year"]
    status: Literal["pass", "fail", "nearby", "unknown"]
    detail: str


class Candidate(Frozen):
    """A passage that looked relevant, and where each search placed it (from 1)."""

    passage: Passage
    meaning_rank: int | None
    keyword_rank: int | None


class Ranked(Candidate):
    """A passage the model reads."""

    score: float


class Answer(Frozen):
    question: str
    scope: Scope
    status: Literal["answered", "corrected", "nearby", "not_found", "blocked"]
    sentence: str | None
    quote: str | None
    first_try: str | None  # none if the first reply could not be read
    source: Passage | None
    checks: tuple[Check, ...]
    read: tuple[Ranked, ...]
    seconds: dict[str, float]
    settings: Settings
