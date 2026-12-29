"""Questions that need several figures, made from the SEC's own numbers and graded by code.

    uv run python -m evals.steps --make          write the hidden questions
    uv run python -m evals.steps --set steps     ask them and save the scores

The numbers are only used here, to test the app. The app itself never sees them. An answer is graded
by its fields (operation, companies, years, winner and amount), so its wording can't help or hurt.
"""

import argparse
import json
import random
import statistics
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from evals.figures import FIRST_FIVE, LEFT_OUT, annual_value
from evals.grade import QUESTIONS
from evals.run import ON_THIS_COMPUTER, RESULTS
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
OVER_TIME = [
    m for m in MEASURES if m != "total assets"
]  # a balance sheet shows two years, not three
Kind = Literal["compare", "change", "margin", "company", "year", "none"]


class StepsQuestion(BaseModel):
    id: int
    kind: Kind
    question: str
    measure: str
    companies: list[str]
    years: list[int]
    amount: float | None = None  # the gap, the change in percent, the margin, or the winner's own
    winner: str | None = None  # a ticker, or a year


class Numbers:
    """The SEC's figure for a company, measure and year, as one report gives it."""

    def __init__(self, reports: Sequence[Report], facts: Mapping[str, Mapping]) -> None:
        self.reports = {(r.ticker, r.fiscal_year): r for r in reports}
        self.facts = facts

    def get(self, ticker: str, measure: str, year: int, told_in: int | None = None) -> float | None:
        """`told_in` is the fiscal year of a later report that shows this year again."""
        tags = [t for t in MEASURES[measure] if (ticker, t) not in LEFT_OUT]
        report = self.reports.get((ticker, year))
        source = self.reports.get((ticker, told_in or year))
        if not report or not source:
            return None
        return annual_value(self.facts[ticker], tags, report, source)


def make(numbers: Numbers, years: Sequence[int], count: int = 8) -> list[StepsQuestion]:
    """`count` questions of each of the five kinds, then the ones with no answer."""
    pick = random.Random(SEED)
    made: list[StepsQuestion] = []

    def fill(kind: Kind, build) -> None:
        wanted, seen = len(made) + count, set()
        for _ in range(2000):
            if len(made) == wanted:
                return
            built = build()
            if built and built["question"] not in seen:
                seen.add(built["question"])
                made.append(StepsQuestion(id=len(made) + 1, kind=kind, **built))
        raise SystemExit(f"Not enough {kind} questions.")

    def name(ticker: str) -> str:
        return COMPANIES[ticker]

    def compare() -> dict | None:
        a, b = pick.sample(FIRST_FIVE, 2)
        measure, year = pick.choice(list(MEASURES)), pick.choice(years)
        x, y = numbers.get(a, measure, year), numbers.get(b, measure, year)
        if x is None or y is None or x == y:
            return None
        wording = pick.choice(
            [
                "Compare the {m} of {a} and {b} in fiscal {y}.",
                "How much more or less was {a}'s {m} than {b}'s in fiscal {y}?",
                "Which had the higher {m} in fiscal {y}, {a} or {b}?",
            ]
        )
        return {
            "question": wording.format(m=measure, a=name(a), b=name(b), y=year),
            "measure": measure,
            "companies": [a, b],
            "years": [year],
            "amount": abs(x - y),
            "winner": a if x > y else b,
        }

    def change() -> dict | None:
        ticker, measure = pick.choice(FIRST_FIVE), pick.choice(OVER_TIME)
        new = pick.choice(years[1:])
        old = pick.choice([y for y in years if new - 2 <= y < new])
        x, y = numbers.get(ticker, measure, new), numbers.get(ticker, measure, old, told_in=new)
        if x is None or y is None or min(x, y) <= 0:
            return None
        wording = pick.choice(
            [
                "By what percentage did {a}'s {m} change from fiscal {o} to fiscal {n}?",
                "How fast did {a}'s {m} grow or shrink between fiscal {o} and fiscal {n}?",
            ]
        )
        return {
            "question": wording.format(a=name(ticker), m=measure, o=old, n=new),
            "measure": measure,
            "companies": [ticker],
            "years": [old, new],
            "amount": (x / y - 1) * 100,
        }

    def margin() -> dict | None:
        ticker, year = pick.choice(FIRST_FIVE), pick.choice(years)
        measure = pick.choice(["operating income", "net income"])
        x, y = numbers.get(ticker, measure, year), numbers.get(ticker, "total revenue", year)
        if x is None or not y or x <= 0:
            return None
        wording = pick.choice(
            [
                "What percentage of {a}'s total revenue was {m} in fiscal {y}?",
                "What was {a}'s {short} margin in fiscal {y}?",
            ]
        )
        short = {"operating income": "operating", "net income": "net profit"}[measure]
        return {
            "question": wording.format(a=name(ticker), m=measure, y=year, short=short),
            "measure": measure,
            "companies": [ticker],
            "years": [year],
            "amount": x / y * 100,
        }

    def company() -> dict | None:
        some = pick.sample(FIRST_FIVE, pick.choice([3, 4, 5]))
        measure, year = pick.choice(list(MEASURES)), pick.choice(years)
        values = {t: numbers.get(t, measure, year) for t in some}
        if None in values.values():
            return None
        word = pick.choice(["highest", "lowest"])
        winner = (max if word == "highest" else min)(values, key=values.get)
        names = f"{', '.join(name(t) for t in some[:-1])} and {name(some[-1])}"
        return {
            "question": f"Which of {names} had the {word} {measure} in fiscal {year}?",
            "measure": measure,
            "companies": some,
            "years": [year],
            "amount": values[winner],
            "winner": winner,
        }

    def year() -> dict | None:
        ticker, measure = pick.choice(FIRST_FIVE), pick.choice(OVER_TIME)
        last = pick.choice(years[2:])
        span = [last - 2, last - 1, last]
        values = {y: numbers.get(ticker, measure, y, told_in=last) for y in span}
        if None in values.values():
            return None
        word = pick.choice(["highest", "lowest"])
        winner = (max if word == "highest" else min)(values, key=values.get)
        return {
            "question": f"In which year was {name(ticker)}'s {measure} {word}, "
            f"from fiscal {span[0]} to fiscal {last}?",
            "measure": measure,
            "companies": [ticker],
            "years": span,
            "amount": values[winner],
            "winner": str(winner),
        }

    for kind, build in [
        ("compare", compare),
        ("change", change),
        ("margin", margin),
        ("company", company),
        ("year", year),
    ]:
        fill(kind, build)
    ready = {t for t, _ in numbers.reports}
    others = pick.sample(sorted(set(COMPANIES) - ready), 4)
    for ticker, other in zip(pick.sample(FIRST_FIVE, 4), others, strict=True):
        measure, when = pick.choice(list(MEASURES)), pick.choice(years)
        question = f"Compare the {measure} of {name(ticker)} and {name(other)} in fiscal {when}."
        made.append(
            StepsQuestion(
                id=len(made) + 1,
                kind="none",
                question=question,
                measure=measure,
                companies=[ticker, other],
                years=[when],
            )
        )
    for ticker in pick.sample(FIRST_FIVE, 4):
        measure = pick.choice(OVER_TIME)
        old, new = 2012, pick.choice(years)
        made.append(
            StepsQuestion(
                id=len(made) + 1,
                kind="none",
                question=f"How did {name(ticker)}'s {measure} change from fiscal {old} to {new}?",
                measure=measure,
                companies=[ticker],
                years=[old, new],
            )
        )
    return made


def grade(question: StepsQuestion, answer: AgentAnswer | ScopeProblem) -> str:
    """right, wrong, no answer, right to refuse, or made up."""
    results = [] if isinstance(answer, ScopeProblem) else list(answer.results)
    if question.kind == "none":
        # Showing the half that exists is fine. A comparison with the missing half isn't.
        return "made up" if results else "right to refuse"
    if not results:
        return "no answer"
    return "right" if _is_right(question, results[0]) else "wrong"


def _is_right(question: StepsQuestion, result) -> bool:
    """The first result shown has to be about the right things and have the right amount."""
    if {f.ticker for f in result.figures} != set(question.companies):
        return False
    if not {f.year for f in result.figures} <= set(question.years):
        return False
    first = result.figures[0]
    if question.kind == "compare":  # as a difference, as "times" or as a ranking
        ordered = sorted(result.figures, key=lambda f: -f.amount)
        gap = ordered[0].amount - ordered[-1].amount
        return ordered[0].ticker == question.winner and _close(gap, question.amount)
    if question.kind == "change":
        new, old = sorted(result.figures, key=lambda f: -f.year)[:2]
        if {new.year, old.year} != set(question.years) or old.amount <= 0:
            return False
        change = (new.amount / old.amount - 1) * 100
        return result.operation in ("percent_change", "difference") and _near(change, question)
    if question.kind == "margin":
        return result.operation == "share" and _near(result.amount, question)
    winner = str(first.year) if question.kind == "year" else first.ticker
    wanted = "lowest" if " lowest" in question.question else "highest"
    complete = len(result.figures) == max(len(question.companies), len(question.years))
    return (
        result.operation == wanted
        and complete
        and winner == question.winner
        and _close(first.amount, question.amount)
    )


def _close(shown: float, expected: float) -> bool:
    return abs(shown - expected) <= CLOSE * abs(expected) + 1e-9


def _near(shown: float, question: StepsQuestion) -> bool:
    return abs(shown - question.amount) <= 0.15  # percentages are shown with one decimal


def summarize(results: Sequence[dict]) -> dict:
    grades = [r["grade"] for r in results]
    answerable = sum(r["kind"] != "none" for r in results)
    shown = grades.count("right") + grades.count("wrong")
    empty = len(results) - answerable
    return {
        "questions": len(results),
        "steps_right": f"{grades.count('right')} of {answerable}",
        "steps_wrong_of_those_shown": f"{grades.count('wrong')} of {shown}",
        "steps_no_answer": f"{grades.count('no answer')} of {answerable}",
        "refused_with_no_answer": f"{grades.count('right to refuse')} of {empty}",
        "typical_seconds": round(statistics.median(r["seconds"] for r in results), 1),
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
        "expected": {"amount": question.amount, "winner": question.winner},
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
    path = RESULTS / f"{options.set}.json"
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
