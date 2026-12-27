"""Finds the passages of one report that are most likely to answer a question."""

import re
from collections import defaultdict
from collections.abc import Callable, Sequence

from rank_bm25 import BM25Okapi

from filingproof.config import Settings
from filingproof.models import Passage, Ranked, Scope
from filingproof.search.local_models import half_precision, load_model
from filingproof.search.store import Store

QUESTION_PREFIX = "Represent this sentence for searching relevant passages: "
MERGE_CONSTANT = 60  # the usual value for reciprocal rank fusion

# Scores each text against the question. Higher is better.
Rank = Callable[[str, list[str]], list[float]]


def search(
    question: str, scope: Scope, store: Store, rank: Rank, settings: Settings
) -> list[Ranked]:
    """The best passages, best first. Only the report in `scope` is searched."""
    passages = {p.id: p for p in store.passages(scope.report_id)}
    by_meaning: list[str] = []
    by_keyword: list[str] = []
    if settings.search_by != "keyword":
        [vector] = store.embed([QUESTION_PREFIX + question])
        by_meaning = store.nearest(scope.report_id, vector, settings.candidates)
    if settings.search_by != "meaning":
        by_keyword = keyword_search(question, list(passages.values()), settings.candidates)

    merged = merge([by_meaning, by_keyword])[: settings.candidates]
    if settings.rerank:
        scores = rank(question, [_full_text(passages[i]) for i in merged]) if merged else []
    else:
        scores = [1 / place for place in range(1, len(merged) + 1)]
    best = sorted(zip(merged, scores, strict=True), key=lambda pair: -pair[1])
    return [
        Ranked(
            passage=passages[i],
            meaning_rank=_place(i, by_meaning),
            keyword_rank=_place(i, by_keyword),
            score=float(score),
        )
        for i, score in best[: settings.passages_read]
    ]


def keyword_search(question: str, passages: Sequence[Passage], limit: int) -> list[str]:
    """BM25 over one report. A few hundred passages take milliseconds, so nothing is saved."""
    if not passages:
        return []
    words = _words(question)
    texts = [_words(_full_text(p)) for p in passages]
    scores = BM25Okapi(texts).get_scores(words)
    asked = set(words)
    found = [
        (score, p.id)
        for score, p, text in zip(scores, passages, texts, strict=True)
        if asked & set(text)
    ]
    return [i for _, i in sorted(found, key=lambda pair: -pair[0])[:limit]]


def merge(lists: Sequence[Sequence[str]]) -> list[str]:
    """Reciprocal rank fusion: a passage near the top of both lists beats one in a single list."""
    scores: dict[str, float] = defaultdict(float)
    for ids in lists:
        for position, i in enumerate(ids):
            scores[i] += 1 / (MERGE_CONSTANT + position)
    return sorted(scores, key=lambda i: -scores[i])


def load_ranker(settings: Settings) -> Rank:
    from sentence_transformers import CrossEncoder

    model = load_model(CrossEncoder, settings.rerank_model, max_length=512, **half_precision())

    def rank(question: str, texts: list[str]) -> list[float]:
        return model.predict([(question, text) for text in texts]).tolist()

    return rank


def _full_text(passage: Passage) -> str:
    return f"{passage.label}\n{passage.text}"


def _words(text: str) -> list[str]:
    """Lower-case words. A figure such as 66,952 stays in one piece."""
    return re.findall(r"\d[\d,.]*\d|\w+", text.lower())


def _place(i: str, ids: Sequence[str]) -> int | None:
    return ids.index(i) + 1 if i in ids else None
