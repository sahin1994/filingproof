"""Marks an answer right or wrong. Text answers are left for a person, never for a model."""

import json
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from filingproof.checks import SCALES, Figure, find_figures, years_of
from filingproof.models import Passage

QUESTIONS = Path(__file__).parent / "questions"

Grade = Literal[
    "right",
    "wrong",
    "right to refuse",
    "refused, but there is an answer",
    "answered, but there is none",
    "needs a person",
]


class Question(BaseModel):
    id: int
    ticker: str
    fiscal_year: int
    question: str
    answerable: bool
    expected_pattern: str | None = None
    expected_value: float | None = None


def load_questions(name: str) -> list[Question]:
    return [Question(**q) for q in json.loads((QUESTIONS / f"{name}.json").read_text())]


def grade(question: Question, sentence: str | None) -> Grade:
    """`sentence` is None when no answer was shown."""
    if sentence is None:
        return "refused, but there is an answer" if question.answerable else "right to refuse"
    if not question.answerable:
        return "answered, but there is none"
    if question.expected_value is None:
        return "needs a person"
    right = _has_the_value(sentence, question.expected_value, question.fiscal_year)
    return "right" if right else "wrong"


def passage_found(question: Question, passages: Iterable[Passage]) -> bool:
    """Is the passage with the answer among those the model read?"""
    pattern = question.expected_pattern
    return bool(pattern) and any(re.search(pattern, " ".join(p.text.split())) for p in passages)


def _has_the_value(sentence: str, expected: float, fiscal_year: int) -> bool:
    """One figure given for the year has to match, within the rounding it is shown with."""
    figures = find_figures(sentence)
    years = years_of(figures, sentence)
    return any(
        _matches(figure, expected, sentence)
        for figure, year in zip(figures, years, strict=True)
        if year in (None, fiscal_year)
    )


def _matches(figure: Figure, expected: float, sentence: str) -> bool:
    scale = SCALES.get(figure.scale, 1)
    decimals = len(figure.digits.partition(".")[2])
    close = abs(float(figure.digits) * scale - abs(expected)) <= 0.5 * scale / 10**decimals
    words = re.sub(r"\([^)]*\)", "", sentence[: figure.start])
    negative = figure.negative or bool(re.search(r"\b(?:loss|negative|benefit)\b", words, re.I))
    return close and negative == (expected < 0)
