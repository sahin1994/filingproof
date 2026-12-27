"""Saves how the search ranks the passages for each development question with an answer.

    uv run python -m evals.rankings

The Settings screen uses the file to show what a change does to the test questions. The 60 fresh
questions are left out on purpose, so that nobody tunes the settings on them.
"""

import json
from pathlib import Path

from evals.grade import Question, load_questions, passage_found
from filingproof.answer.pipeline import Engine, load_engine
from filingproof.cli import open_store
from filingproof.config import Settings
from filingproof.scope import find_scope
from filingproof.search.search import find_candidates, rank_candidates

SAVED = Path(__file__).parent / "rankings.json"


def main() -> None:
    settings = Settings()
    engine = load_engine(settings, open_store(settings))
    questions = [q for q in load_questions("dev") if q.answerable]
    rankings = [ranking(q, engine, settings) for q in questions]
    SAVED.write_text("[\n" + ",\n".join(json.dumps(r) for r in rankings) + "\n]\n")
    print(f"Wrote {SAVED} with {len(rankings)} questions")


def ranking(question: Question, engine: Engine, settings: Settings) -> dict:
    scope = find_scope(question.question, engine.store.reports())
    found, scores = {}, {}
    for search_by in ("meaning", "keyword"):
        one = settings.model_copy(update={"search_by": search_by, "passages_read": 50})
        candidates = find_candidates(question.question, scope, engine.store, one)
        found[search_by] = [c.passage.position for c in candidates]
        for ranked in rank_candidates(question.question, candidates, engine.rank, one):
            scores[ranked.passage.position] = round(ranked.score, 3)
    passages = engine.store.passages(scope.report_id)
    return {
        "id": question.id,
        "question": question.question,
        **found,
        "scores": scores,
        "expected": [p.position for p in passages if passage_found(question, [p])],
    }


if __name__ == "__main__":
    main()
