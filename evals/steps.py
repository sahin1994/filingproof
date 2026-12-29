"""Questions that need several figures, made from the SEC's own numbers and graded by code.

    uv run python -m evals.steps --make          write the hidden questions
    uv run python -m evals.steps --set steps     ask them and save the scores

The numbers are only used here, to test the app. The app itself never sees them. An answer is graded
by the figures it used, the calculation it chose and who came first, so wording can't help or hurt.
"""

import argparse
import json
import random
import re
import statistics
from collections.abc import Callable, Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from evals.figures import FIRST_FIVE, LEFT_OUT, annual_value
from evals.grade import QUESTIONS
from evals.run import ON_THIS_COMPUTER, RESULTS
from filingproof.agent.calculate import Result
from filingproof.agent.figures import Figure
from filingproof.agent.path import choose_path
from filingproof.agent.run import AgentAnswer, run
from filingproof.answer.pipeline import Engine, load_engine
from filingproof.cli import open_store
from filingproof.config import Settings
from filingproof.ingest.filings import COMPANIES, load_reports
from filingproof.models import Report, ScopeProblem

SEED = 29
CLOSE = 0.005  # half a percent, for figures the filing rounds
MEASURES = {
    "total revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax"],
    "operating income": ["OperatingIncomeLoss"],
    "net income": ["NetIncomeLoss"],
    "total assets": ["Assets"],
    "net cash provided by operating activities": ["NetCashProvidedByUsedInOperatingActivities"],
    "diluted earnings per share": ["EarningsPerShareDiluted"],
}
# A report gives net income with and without the part that belongs to other owners. Both are right.
OTHER_TAGS = {"net income": ["ProfitLoss"]}
OVER_TIME = [
    m for m in MEASURES if m != "total assets"
]  # a balance sheet shows two years, not three
Kind = Literal["compare", "change", "margin", "company", "year", "none"]


class Value(BaseModel):
    """A figure the answer has to use, and what it may be."""

    ticker: str
    year: int
    amounts: list[float]


class StepsQuestion(BaseModel):
    id: int
    kind: Kind
    question: str
    values: list[Value] = []  # none when there is no answer. For a margin, the part comes first
    winner: str | None = None  # a ticker, or a year


class Numbers:
    """The SEC's figure for a company, measure and year, as one report gives it."""

    def __init__(self, reports: Sequence[Report], facts: Mapping[str, Mapping]) -> None:
        self.reports = {(r.ticker, r.fiscal_year): r for r in reports}
        self.facts = facts

    def get(self, ticker: str, measure: str, year: int, told_in: int | None = None) -> Value | None:
        """`told_in` is the fiscal year of a later report that shows this year again."""
        report = self.reports.get((ticker, year))
        source = self.reports.get((ticker, told_in or year))
        if not report or not source:
            return None
        amounts = []
        for tags in (MEASURES[measure], OTHER_TAGS.get(measure, [])):
            tags = [t for t in tags if (ticker, t) not in LEFT_OUT]
            amount = annual_value(self.facts[ticker], tags, report, source)
            if amount is not None and amount not in amounts:
                amounts.append(amount)
        return Value(ticker=ticker, year=year, amounts=amounts) if amounts else None


class Maker:
    """Draws questions at random, and keeps the ones the SEC's numbers can answer."""

    def __init__(self, numbers: Numbers, years: Sequence[int]) -> None:
        self.numbers, self.years = numbers, years
        self.pick = random.Random(SEED)

    def compare(self) -> dict | None:
        a, b = self.pick.sample(FIRST_FIVE, 2)
        measure, year = self.pick.choice(list(MEASURES)), self.pick.choice(self.years)
        wording = self.pick.choice(
            [
                "Compare the {m} of {a} and {b} in fiscal {y}.",
                "How much more or less was {a}'s {m} than {b}'s in fiscal {y}?",
                "Which had the higher {m} in fiscal {y}, {a} or {b}?",
            ]
        )
        question = wording.format(m=measure, a=COMPANIES[a], b=COMPANIES[b], y=year)
        return self._ranked(question, [self.numbers.get(t, measure, year) for t in (a, b)], max)

    def change(self) -> dict | None:
        ticker, measure = self.pick.choice(FIRST_FIVE), self.pick.choice(OVER_TIME)
        new = self.pick.choice(self.years[1:])
        old = self.pick.choice([y for y in self.years if new - 2 <= y < new])
        wording = self.pick.choice(
            [
                "By what percentage did {a}'s {m} change from fiscal {o} to fiscal {n}?",
                "How fast did {a}'s {m} grow or shrink between fiscal {o} and fiscal {n}?",
            ]
        )
        question = wording.format(a=COMPANIES[ticker], m=measure, o=old, n=new)
        values = [self.numbers.get(ticker, measure, y, told_in=new) for y in (old, new)]
        return self._positive(question, values)

    def margin(self) -> dict | None:
        ticker, year = self.pick.choice(FIRST_FIVE), self.pick.choice(self.years)
        measure = self.pick.choice(["operating income", "net income"])
        wording = self.pick.choice(
            [
                "What percentage of {a}'s total revenue was {m} in fiscal {y}?",
                "What was {a}'s {short} margin in fiscal {y}?",
            ]
        )
        short = {"operating income": "operating", "net income": "net profit"}[measure]
        question = wording.format(a=COMPANIES[ticker], m=measure, y=year, short=short)
        values = [self.numbers.get(ticker, m, year) for m in (measure, "total revenue")]
        return self._positive(question, values)

    def company(self) -> dict | None:
        some = self.pick.sample(FIRST_FIVE, self.pick.choice([3, 4, 5]))
        measure, year = self.pick.choice(list(MEASURES)), self.pick.choice(self.years)
        word = self.pick.choice(["highest", "lowest"])
        names = f"{', '.join(COMPANIES[t] for t in some[:-1])} and {COMPANIES[some[-1]]}"
        question = f"Which of {names} had the {word} {measure} in fiscal {year}?"
        values = [self.numbers.get(t, measure, year) for t in some]
        return self._ranked(question, values, max if word == "highest" else min)

    def year(self) -> dict | None:
        ticker, measure = self.pick.choice(FIRST_FIVE), self.pick.choice(OVER_TIME)
        last = self.pick.choice(self.years[2:])
        word = self.pick.choice(["highest", "lowest"])
        question = (
            f"In which year was {COMPANIES[ticker]}'s {measure} {word}, "
            f"from fiscal {last - 2} to fiscal {last}?"
        )
        span = range(last - 2, last + 1)
        values = [self.numbers.get(ticker, measure, y, told_in=last) for y in span]
        return self._ranked(question, values, max if word == "highest" else min)

    def no_report(self) -> dict:
        ready = {ticker for ticker, _ in self.numbers.reports}
        other = self.pick.choice(sorted(set(COMPANIES) - ready))
        measure, year = self.pick.choice(list(MEASURES)), self.pick.choice(self.years)
        names = f"{COMPANIES[self.pick.choice(FIRST_FIVE)]} and {COMPANIES[other]}"
        return {"question": f"Compare the {measure} of {names} in fiscal {year}."}

    def too_old(self) -> dict:
        ticker, measure = self.pick.choice(FIRST_FIVE), self.pick.choice(OVER_TIME)
        new = self.pick.choice(self.years)
        whose = f"{COMPANIES[ticker]}'s {measure}"
        return {"question": f"How did {whose} change from fiscal 2012 to {new}?"}

    def _ranked(self, question: str, values: Sequence[Value | None], best) -> dict | None:
        """Left out if the winner depends on which net income is meant."""
        if None in values:
            return None
        firsts = [best(values, key=lambda v, at=at: v.amounts[at]) for at in (0, -1)]
        if firsts[0] is not firsts[1]:
            return None
        one_company = len({v.ticker for v in values}) == 1
        winner = str(firsts[0].year) if one_company else firsts[0].ticker
        return {"question": question, "values": values, "winner": winner}

    def _positive(self, question: str, values: Sequence[Value | None]) -> dict | None:
        """A percentage of zero or a loss says nothing."""
        if None in values or min(min(v.amounts) for v in values) <= 0:
            return None
        return {"question": question, "values": values}


def make(numbers: Numbers, years: Sequence[int], count: int = 8) -> list[StepsQuestion]:
    """`count` questions of each of the five kinds, and as many with no answer."""
    maker = Maker(numbers, years)
    plan: list[tuple[Kind, Callable[[], dict | None], int]] = [
        ("compare", maker.compare, count),
        ("change", maker.change, count),
        ("margin", maker.margin, count),
        ("company", maker.company, count),
        ("year", maker.year, count),
        ("none", maker.no_report, count // 2),
        ("none", maker.too_old, count - count // 2),
    ]
    made: dict[str, StepsQuestion] = {}
    for kind, draw, wanted in plan:
        enough = len(made) + wanted
        for _ in range(2000):
            if len(made) == enough:
                break
            drawn = draw()
            if drawn and drawn["question"] not in made:
                question = StepsQuestion(id=len(made) + 1, kind=kind, **drawn)
                made[question.question] = question
        else:
            raise SystemExit(f"Not enough questions of the kind {kind}.")
    return list(made.values())


def grade(question: StepsQuestion, answer: AgentAnswer | ScopeProblem) -> str:
    """The same grades as in the other sets."""
    results = [] if isinstance(answer, ScopeProblem) else list(answer.results)
    if question.kind == "none":
        # Showing the half that exists is fine. A comparison with the missing half isn't.
        return "answered, but there is none" if results else "right to refuse"
    if isinstance(answer, ScopeProblem):
        return "refused, but there is an answer"
    shown = [f for f in answer.figures if not f.doubt]
    if not all(any(_fits(f, v) for v in question.values) for f in shown):
        return "wrong"
    if results:
        return "right" if _is_right(question, results[0]) else "wrong"
    # A sentence from a report can't be graded by code, and it isn't the calculation asked for.
    return "wrong" if answer.statements else "refused, but there is an answer"


FITS: dict[str, set[str]] = {
    "compare": {"difference", "times", "highest", "lowest"},
    "change": {"percent_change", "difference"},
    "margin": {"share"},
}


def _is_right(question: StepsQuestion, result: Result) -> bool:
    """The first result has to use the right figures, all of them, in the right calculation.

    The calculation itself and its sentence come from code that has tests of its own.
    """
    wanted = {"lowest" if re.search(r"\blowest\b", question.question) else "highest"}
    if result.operation not in FITS.get(question.kind, wanted):
        return False
    figures = list(result.figures)
    if question.kind != "margin":  # in a margin the order matters
        figures.sort(key=lambda f: (f.ticker, f.year))
    values = list(question.values)
    if question.kind != "margin":
        values.sort(key=lambda v: (v.ticker, v.year))
    if len(figures) != len(values):
        return False
    pairs = zip(figures, values, strict=True)
    return all(_fits(f, v) for f, v in pairs) and _winner(question, result) in (
        None,
        question.winner,
    )


def _fits(figure: Figure, value: Value) -> bool:
    """The right company, year and amount."""
    same = (figure.ticker, figure.year) == (value.ticker, value.year)
    return same and any(_close(figure.amount, amount) for amount in value.amounts)


def _winner(question: StepsQuestion, result: Result) -> str | None:
    if question.winner is None:
        return None
    first = result.figures[0]
    if question.kind == "compare":
        first = max(result.figures, key=lambda f: f.amount)
    return str(first.year) if question.kind == "year" else first.ticker


def _close(shown: float, expected: float) -> bool:
    return abs(shown - expected) <= CLOSE * abs(expected)


def summarize(results: Sequence[dict]) -> dict:
    grades = [r["grade"] for r in results]
    right, wrong, refused = (grades.count(g) for g in ("right", "wrong", "right to refuse"))
    no_answer = sum(not r["answerable"] for r in results)
    return {
        "questions": len(results),
        "steps_right": f"{right} of {len(results) - no_answer}",
        "steps_wrong_of_those_shown": f"{wrong} of {right + wrong}",
        "refused_with_no_answer": f"{refused} of {no_answer}",
        "steps_seconds": round(statistics.median(r["seconds"] for r in results), 1),
    }


def ask(question: StepsQuestion, engine: Engine, settings: Settings) -> dict:
    path = choose_path(question.question, engine.store.reports())
    answer = run(question.question, engine, settings)
    saved = {
        "id": question.id,
        "kind": question.kind,
        "question": question.question,
        "answerable": question.kind != "none",
        "path": path.name,
        "grade": grade(question, answer),
    }
    if isinstance(answer, ScopeProblem):
        return saved | {"status": answer.kind, "sentence": None, "seconds": 0.0}
    return saved | {
        "status": answer.status,
        "sentence": " ".join(line.text for line in answer.lines) or None,
        "expected": [v.model_dump() for v in question.values],
        "figures": [
            {"of": f"{f.company} {f.measure} {f.year}", "shown": f.shown, "called": f.called}
            for f in answer.figures
        ],
        "notes": list(answer.notes),
        "steps": [f"{t.title}: {t.found or t.problem}" for t in answer.tasks],
        "seconds": round(answer.seconds, 1),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--make", action="store_true", help="write the hidden questions")
    parser.add_argument("--set", default="steps", help="steps, or steps-dev")
    parser.add_argument("--again", action="store_true", help="ask every question again")
    options = parser.parse_args()
    if options.make:
        reports = load_reports(Path("data"), FIRST_FIVE)
        facts = {
            t: json.loads((Path("data/eval_only") / f"{t}_facts.json").read_text())["facts"][
                "us-gaap"
            ]
            for t in FIRST_FIVE
        }
        # Every company has a report for these years.
        years = [2021, 2022, 2023, 2024, 2025]
        made = make(Numbers(reports, facts), years)
        text = json.dumps([q.model_dump() for q in made], indent=1, ensure_ascii=False)
        (QUESTIONS / "steps.json").write_text(text + "\n")
        print(f"{len(made)} questions saved")
        return

    settings = Settings()
    path = RESULTS / f"{options.set}-b.json"
    questions = [
        StepsQuestion(**q) for q in json.loads((QUESTIONS / f"{options.set}.json").read_text())
    ]
    done = json.loads(path.read_text())["questions"] if path.exists() and not options.again else []
    left = [q for q in questions if q.id not in {r["id"] for r in done}]
    engine = load_engine(settings, open_store(settings))
    for number, question in enumerate(left, start=1):
        done.append(ask(question, engine, settings))
        print(f"{number}/{len(left)} {done[-1]['grade']}: {question.question}", flush=True)
        saved = {
            "set": options.set,
            "date": date.today().isoformat(),
            "settings": settings.model_dump(mode="json", exclude=ON_THIS_COMPUTER),
            "scores": summarize(done),
            "questions": done,
        }
        path.write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(summarize(done), indent=1))


if __name__ == "__main__":
    main()
