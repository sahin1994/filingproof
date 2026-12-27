"""What the browser receives for an answer."""

from datetime import date

from pydantic import BaseModel

from filingproof.checks import find_figures, find_quote
from filingproof.config import Choices
from filingproof.models import Answer, Candidate, Check, Report

Place = tuple[int, int]  # start and end in a text


class ReadPassage(BaseModel):
    """A passage the model read. `position` counts from 1 through the report."""

    position: int
    section: str
    text: str
    meaning_rank: int | None
    keyword_rank: int | None
    score: float


class ShownAnswer(BaseModel):
    question: str
    ticker: str
    company: str
    fiscal_year: int
    years: list[int]
    period_end: date
    url: str
    passages: int  # in the whole report
    status: str
    sentence: str | None
    figures: list[Place]  # in the sentence
    quote: str | None
    highlight: Place | None  # the quote in the source passage
    first_try: str | None
    checks: list[Check]
    source: int | None  # position of the passage behind the answer, or else the closest one
    read: list[ReadPassage]
    candidates: list[int]
    seconds: dict[str, float]
    settings: Choices


def figure_places(sentence: str) -> list[Place]:
    """Where the figures are, without the spaces that can be around one."""
    places = []
    for figure in find_figures(sentence):
        shown = sentence[figure.start : figure.end]
        start = figure.start + len(shown) - len(shown.lstrip())
        places.append((start, start + len(shown.strip())))
    return places


def show_answer(
    answer: Answer, report: Report, passages: int, candidates: list[Candidate]
) -> ShownAnswer:
    proved = answer.quote and answer.source
    return ShownAnswer(
        question=answer.question,
        ticker=report.ticker,
        company=report.company,
        fiscal_year=report.fiscal_year,
        years=list(answer.scope.years),
        period_end=report.period_end,
        url=answer.source.url if answer.source else report.url,
        passages=passages,
        status=answer.status,
        sentence=answer.sentence,
        figures=figure_places(answer.sentence or ""),
        quote=answer.quote,
        highlight=find_quote(answer.quote, answer.source) if proved else None,
        first_try=answer.first_try,
        checks=list(answer.checks),
        source=answer.source.position if answer.source else None,
        read=[
            ReadPassage(
                position=r.passage.position,
                section=r.passage.section,
                text=r.passage.text,
                meaning_rank=r.meaning_rank,
                keyword_rank=r.keyword_rank,
                score=r.score,
            )
            for r in answer.read
        ],
        candidates=[c.passage.position for c in candidates],
        seconds=answer.seconds,
        settings=Choices(**answer.settings.model_dump(include=set(Choices.model_fields))),
    )
