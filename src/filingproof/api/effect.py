"""What a change to the search settings does to the test questions, without running a model.

The rankings of 24 questions were saved once by `python -m evals.rankings`. Here the same steps
are repeated on the saved scores, which takes milliseconds.
"""

import json
from pathlib import Path

from pydantic import BaseModel

from filingproof.config import SearchChoices
from filingproof.search.search import merge


class Ranking(BaseModel):
    """One question. Passages are numbered by their position in the report."""

    id: int
    question: str
    meaning: list[int]  # the closest 50 in meaning, best first
    keyword: list[int]  # the best 50 by keyword
    scores: dict[int, float]  # from the ranking model
    expected: list[int]  # passages that hold the answer


def load_rankings(evals_dir: Path) -> list[Ranking]:
    path = evals_dir / "rankings.json"
    return [Ranking(**r) for r in json.loads(path.read_text())] if path.exists() else []


def still_found(ranking: Ranking, choices: SearchChoices) -> bool:
    """Would the model read a passage that holds the answer?"""
    lists = []
    if choices.search_by != "keyword":
        lists.append(ranking.meaning[: choices.candidates])
    if choices.search_by != "meaning":
        lists.append(ranking.keyword[: choices.candidates])
    best = merge(lists)[: choices.candidates]
    if choices.rerank:
        best.sort(key=lambda position: -ranking.scores[position])
    return bool(set(best[: choices.passages_read]) & set(ranking.expected))
