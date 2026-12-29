"""What the browser receives for an answer from the agent."""

from datetime import date
from typing import Any

from pydantic import BaseModel

from filingproof.agent.figures import Kind
from filingproof.agent.lookup import Read, Reading
from filingproof.agent.run import AgentAnswer, ShownLine, Task
from filingproof.api.shapes import Place
from filingproof.checks import find_quote
from filingproof.config import Choices
from filingproof.models import Check


class ShownFigure(BaseModel):
    id: str
    ticker: str
    company: str
    measure: str
    year: int
    amount: float
    kind: Kind
    shown: str
    cell: str  # as it is printed in the filing
    called: str | None  # the filing's own name for it
    doubt: str | None
    reading: str


class ShownResult(BaseModel):
    id: str
    operation: str
    shown: str
    sentence: str
    formula: str | None


class ShownStatement(BaseModel):
    id: str
    company: str
    year: int
    text: str
    doubt: str | None
    reading: str


class ShownReading(BaseModel):
    """One question to one report, with the passage that answered it."""

    id: str
    company: str
    fiscal_year: int
    period_end: date
    url: str
    question: str
    section: str
    text: str
    highlight: Place | None
    checks: list[Check]
    seconds: float


class ShownTask(BaseModel):
    """One tool call: what the model asked for, and what it got back."""

    id: str
    turn: int
    tool: str
    title: str
    arguments: dict[str, Any]
    told: str
    reads: list[Read]
    found: str | None
    problem: str | None
    ids: list[str]
    seconds: float


class ShownReport(BaseModel):
    question: str
    status: str
    lines: list[ShownLine]
    figures: list[ShownFigure]
    results: list[ShownResult]
    statements: list[ShownStatement]
    readings: list[ShownReading]
    notes: list[str]
    tasks: list[ShownTask]
    thinking: list[float]  # seconds the model took to decide, for each turn
    seconds: float
    settings: Choices


def show_task(task: Task) -> ShownTask:
    return ShownTask(**vars(task))


def show_report(answer: AgentAnswer) -> ShownReport:
    used = {f.reading for f in answer.figures} | {s.reading for s in answer.statements}
    return ShownReport(
        question=answer.question,
        status=answer.status,
        lines=list(answer.lines),
        figures=[ShownFigure(**f.model_dump(include=_names(ShownFigure))) for f in answer.figures],
        results=[ShownResult(**r.model_dump(include=_names(ShownResult))) for r in answer.results],
        statements=[
            ShownStatement(**s.model_dump(include=_names(ShownStatement)))
            for s in answer.statements
        ],
        readings=[_show_reading(r) for r in answer.readings.values() if r.id in used],
        notes=list(answer.notes),
        tasks=[show_task(task) for task in answer.tasks],
        thinking=[round(seconds, 1) for seconds in answer.thinking],
        seconds=round(answer.seconds, 1),
        settings=Choices(**answer.settings.model_dump(include=_names(Choices))),
    )


def _show_reading(reading: Reading) -> ShownReading:
    given, report = reading.answer, reading.report
    return ShownReading(
        id=reading.id,
        company=report.company,
        fiscal_year=report.fiscal_year,
        period_end=report.period_end,
        url=given.source.url,
        question=reading.question,
        section=given.source.section,
        text=given.source.text,
        highlight=find_quote(given.quote, given.source),
        checks=list(given.checks),
        seconds=round(sum(given.seconds.values()), 1),
    )


def _names(shape: type[BaseModel]) -> set[str]:
    return set(shape.model_fields)
