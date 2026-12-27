"""The whole journey from a question to a checked answer."""

import time
from collections import defaultdict
from collections.abc import Callable, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from filingproof.answer.writer import BadReply, Correction, Writer, parse_reply
from filingproof.checks import check, quote_is_in, what_to_copy
from filingproof.config import Settings
from filingproof.models import Answer, Check, Draft, Passage, Ranked, ScopeProblem
from filingproof.scope import find_scope
from filingproof.search.search import Rank, find_candidates, load_ranker, rank_candidates
from filingproof.search.store import Store

OnStep = Callable[[str], None]
OnDone = Callable[[str, Any], None]


@dataclass
class Engine:
    """The parts that take time to load. Make it once and use it for every question."""

    store: Store
    rank: Rank
    writer: Writer


@dataclass(frozen=True)
class Try:
    draft: Draft
    source: Passage
    checks: list[Check]

    def has(self, status: str) -> bool:
        return any(c.status == status for c in self.checks)


def answer(
    question: str,
    engine: Engine,
    settings: Settings,
    ticker: str | None = None,
    fiscal_year: int | None = None,
    on_step: OnStep = lambda step: None,
    on_done: OnDone = lambda step, found: None,
) -> Answer | ScopeProblem:
    """Answer from one report.

    `on_step` hears about each step as it starts, and `on_done` what it found: the scope or a
    problem, the candidates, the ranked passages, nothing for "write", and the checks.
    """
    clock = _Clock(on_step)
    with clock.step("scope"):
        scope = find_scope(question, engine.store.reports(), ticker, fiscal_year)
    on_done("scope", scope)
    if isinstance(scope, ScopeProblem):
        return scope

    with clock.step("search"):
        candidates = find_candidates(question, scope, engine.store, settings)
    on_done("search", candidates)
    with clock.step("rank"):
        read = rank_candidates(question, candidates, engine.rank, settings)
    on_done("rank", read)

    def result(status: str, best: Try | None = None, first: str | None = None, checks=()) -> Answer:
        return Answer(
            question=question,
            scope=scope,
            status=status,
            sentence=best.draft.sentence if best else None,
            quote=best.draft.quote if best else None,
            first_try=first,
            source=best.source if best else (read[0].passage if read else None),
            checks=tuple(best.checks if best else checks),
            read=tuple(read),
            seconds=dict(clock.seconds),
            settings=settings,
        )

    if not read:
        return result("not_found")

    tries: list[Try] = []
    first_sentence: str | None = None
    correction: Correction | None = None
    for number in range(settings.extra_tries + 1):
        with clock.step("write"):
            reply = engine.writer.write(question, [r.passage for r in read], correction)
        on_done("write", None)
        with clock.step("check"):
            try:
                draft = parse_reply(reply)
            except BadReply as error:
                correction = Correction(reply, str(error))
                on_done("check", [])
                continue
            if draft is None:
                on_done("check", [])
                return result("not_found")
            source = _source(draft, read)
            latest = Try(draft, source, check(draft, source, scope))
        on_done("check", latest.checks)
        tries.append(latest)
        if number == 0:
            first_sentence = draft.sentence
        if not latest.has("fail") and not latest.has("nearby"):
            if number == 0:
                return result("answered", latest)
            return result("corrected", latest, first_sentence)
        correction = Correction(reply, _problem(latest))

    nearby = [t for t in tries if not t.has("fail")]
    if nearby and settings.show_nearby:
        return result("nearby", nearby[-1])
    return result("blocked", checks=tries[-1].checks if tries else ())


def load_engine(settings: Settings, store: Store) -> Engine:
    return Engine(store=store, rank=load_ranker(settings), writer=Writer(settings))


def _source(draft: Draft, read: Sequence[Ranked]) -> Passage:
    """The passage the model named. If the quote is really in another one, that one."""
    passages = [r.passage for r in read]
    named = passages[draft.passage_number - 1 : draft.passage_number]
    for passage in [*named, *passages]:
        if quote_is_in(draft.quote, passage):
            return passage
    return named[0] if named else passages[0]


def _problem(failed: Try) -> str:
    """What was wrong, and what to copy instead."""
    wrong = [c.detail for c in failed.checks if c.status in ("fail", "nearby")]
    return " ".join([*wrong, what_to_copy(failed.draft, failed.source)]).strip()


class _Clock:
    """Reports each step and adds up the time it takes."""

    def __init__(self, on_step: OnStep) -> None:
        self.on_step = on_step
        self.seconds: dict[str, float] = defaultdict(float)

    @contextmanager
    def step(self, name: str):
        self.on_step(name)
        start = time.perf_counter()
        try:
            yield
        finally:
            self.seconds[name] += time.perf_counter() - start
