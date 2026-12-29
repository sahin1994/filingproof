"""Runs the agent: the model asks for lookups and calculations until it picks what to show.

The model's own words are never shown. It chooses ids, and code writes the sentences.
"""

import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from filingproof.agent.calculate import OPERATIONS, Refused, Result, calculate, say
from filingproof.agent.figures import Figure
from filingproof.agent.lookup import (
    YEARS_BACK,
    Found,
    Lookup,
    Missing,
    OutOfReadings,
    Read,
    Reading,
    Restated,
    Statement,
    no_report,
    possessive,
    same_amount,
)
from filingproof.agent.planner import TOOLS, Call, Planner
from filingproof.answer.pipeline import Engine
from filingproof.config import Settings
from filingproof.ingest.filings import COMPANIES
from filingproof.ingest.tables import MONTHS
from filingproof.models import Frozen, Report, ScopeProblem
from filingproof.scope import cannot_be_asked, companies_in, years_in

ROUNDS = 8
READINGS = 20
SECONDS = 180
MOST_YEARS = 10
TOOL_NAMES = {tool["function"]["name"] for tool in TOOLS}
ID = re.compile(r"\b[FSC]\d+\b", re.I)
MEASURE = re.compile(r"(?=[A-Za-z])(?:U\.S\.|[A-Za-z&,'’/() -]){3,80}")
NOT_A_MEASURE = re.compile(  # "gross margin" and "net increase in cash" are reported amounts
    r"\b(?:growth|(?<!net )(?:increase|decrease)|decline|change|(?<!gross )margin|ratio|difference"
    r"|which|that|who|was|were|is|are|because|rose|fell|grew)\b",
    re.I,
)
SPAN = re.compile(
    r"\b(?:from|between)\s+(?:fiscal\s+)?((?:19|20)\d\d)\s+(?:to|and|through|until)\s+"
    r"(?:fiscal\s+)?((?:19|20)\d\d)\b",
    re.I,
)
USE_EVERY_YEAR = {"highest", "lowest", "total", "average"}
MOST_WORDS = 12
OPERATION_TITLES = {
    "difference": "Work out the difference",
    "percent_change": "Work out the change in percent",
    "share": "Work out the share",
    "times": "Divide one by the other",
    "total": "Add them up",
    "average": "Work out the average",
    "highest": "Rank them, highest first",
    "lowest": "Rank them, lowest first",
}
CALL_ANSWER = "Call the answer tool with the ids to show, such as F1 or C1."
CAN_BE_COMPARED = (
    "These can be compared. Call calculate with highest, lowest or difference and the ids {ids}, "
    "then answer with the new id. If the question doesn't compare them, call answer again."
)
LAST_ROUND = "This is the last step. Call answer now, with only the ids that answer the question."
AT_THE_LIMIT = "The agent stopped at its limit, so this may be incomplete."
NOT_CHOSEN = "The agent did not choose what answers the question, so this is all that it found."
NOT_ALIKE = (
    "These can't be compared. {what} was restated between these reports, or may have been. "
    "Compare years that one report shows, or show the amounts as they are."
)

Hear = Callable[
    [str, Any], None
]  # plan, tasks, task_start, step or task_done, and what it is about


@dataclass
class Task:
    """One tool call, as the screen shows it. The only words of the model in it are
    the question it asked a report."""

    id: str
    turn: int  # the model can make several calls in one turn
    tool: str
    title: str
    arguments: dict[str, Any] = field(default_factory=dict)
    told: str = ""  # what the model got back
    reads: list[Read] = field(default_factory=list)
    found: str | None = None
    problem: str | None = None
    ids: list[str] = field(default_factory=list)
    seconds: float = 0.0


class ShownLine(Frozen):
    """One sentence of the answer, and the figures or statement behind it."""

    text: str
    cites: tuple[str, ...]
    result: str | None = None  # the calculation it reports
    about: str | None = None  # whose report a statement is from
    doubt: str | None = None


@dataclass(frozen=True)
class AgentAnswer:
    question: str
    status: Literal["answered", "partial", "not_found"]
    lines: tuple[ShownLine, ...]
    figures: tuple[Figure, ...]
    results: tuple[Result, ...]
    statements: tuple[Statement, ...]
    readings: dict[str, Reading]
    notes: tuple[str, ...]
    tasks: tuple[Task, ...]
    thinking: tuple[float, ...]  # seconds the model took to decide, for each turn
    seconds: float
    settings: Settings


class Problem(ValueError):
    """What is wrong with a tool call, in words the model can act on."""


def run(
    question: str,
    engine: Engine,
    settings: Settings,
    ticker: str | None = None,
    fiscal_year: int | None = None,
    hear: Hear = lambda kind, found: None,
    new_planner: Callable[..., Any] = Planner,
    rounds: int = ROUNDS,
    readings: int = READINGS,
) -> AgentAnswer | ScopeProblem:
    problem = cannot_be_asked(question)
    if problem:
        return problem
    reports = engine.store.reports()
    ready = {r.ticker for r in reports}
    named = list(companies_in(question))
    if named and not ready & set(named):
        return ScopeProblem(kind="no_report", message=no_report(named[0]))
    asked = question.strip()
    if ticker and named in ([], [ticker]):
        says_when = years_in(question, max(reports, key=lambda r: r.fiscal_year))
        year = f" Fiscal {fiscal_year}." if fiscal_year and not says_when else ""
        asked = f"{asked}\n(About {COMPANIES.get(ticker, ticker)}.{year})"
    gone = [COMPANIES[t] for t in named if t not in ready]
    if gone:
        asked = f"{asked}\n(There is no report for {_list(gone)}.)"
    planner = new_planner(asked, reports, settings)
    return _Agent(question.strip(), named, engine, settings, planner, hear, readings).work(rounds)


class _Agent:
    def __init__(self, question, named, engine, settings, planner, hear, readings) -> None:
        self.question, self.settings = question, settings
        self.named: list[str] = named
        self.planner, self.hear = planner, hear
        self.lookup = Lookup(engine, settings, readings, self._step)
        self.figures: dict[str, Figure] = {}
        self.statements: dict[str, Statement] = {}
        self.results: dict[str, Result] = {}
        self.missing: list[Missing] = []
        self.restated: list[Restated] = []
        self.not_linked: list[tuple[str, str, int, int]] = []
        self.tasks: list[Task] = []
        self.thinking: list[float] = []
        self.now: Task | None = None
        self.reminded: set[str] = set()

    def work(self, rounds: int) -> AgentAnswer:
        start = time.perf_counter()
        self.lookup.until = start + SECONDS
        chosen: list[str] | None = None
        why_all = AT_THE_LIMIT  # used when everything is shown because nothing was chosen
        for number in range(1, rounds + 1):
            if time.perf_counter() - start > SECONDS:
                break
            if number == rounds:
                self.planner.say(LAST_ROUND)
            self.hear("plan", None)
            asked = time.perf_counter()
            reply = self.planner.reply()
            self.thinking.append(time.perf_counter() - asked)
            finishing = [call for call in reply.calls if call.tool == "answer"]
            working = [call for call in reply.calls if call.tool != "answer"]
            if working and number == rounds:
                break
            if working:
                self._do(working)
                for call in finishing:  # it can't choose before it has seen the results
                    self._send_back(call, "Look at the results first, then call answer.")
                continue
            ids = finishing[0].arguments.get("ids") if finishing else ID.findall(reply.text)
            given = [i.upper() for i in _as_list(ids)]
            ids = [i for i in given if self._known(i)]
            if (given and len(ids) < len(given)) or (not finishing and not ids):
                if "ids" not in self.reminded:
                    self.reminded.add("ids")
                    if finishing:
                        self._send_back(finishing[0], self._no_such(given))
                    else:
                        self.planner.say(CALL_ANSWER)
                    continue
                if not ids:
                    why_all = NOT_CHOSEN
                    break
            left_out = self._left_out(ids)
            if left_out and "coverage" not in self.reminded:
                self.reminded.add("coverage")
                text = (
                    f"The question also names {_list(left_out)}. Look it up and use it, "
                    "or call answer again if it can't be found."
                )
                if finishing:
                    self._send_back(finishing[0], text)
                else:
                    self.planner.say(text)
                continue
            alike = self._not_compared(ids)
            if finishing and alike and "compare" not in self.reminded:
                self.reminded.add("compare")
                self._send_back(finishing[0], CAN_BE_COMPARED.format(ids=", ".join(alike)))
                continue
            chosen = ids
            if finishing:
                [task] = self._announce(finishing[:1])
                task.found = f"Chose {', '.join(ids)}" if ids else "Nothing answers the question"
                self.hear("task_done", task)
            break
        why = why_all if chosen is None else None
        ids = self._everything() if chosen is None else chosen
        return self._answer(ids, why, time.perf_counter() - start)

    # The tools

    def _do(self, calls: Sequence[Call]) -> None:
        tasks = self._announce(calls)
        for call, task in zip(calls, tasks, strict=True):
            self.now = task
            self.hear("task_start", task)
            start = time.perf_counter()
            try:
                told = self._call(call, task)
            except (Problem, Refused) as error:
                task.problem = told = str(error)
            except OutOfReadings:
                task.problem = "The agent has read as many reports as it may for one question."
                told = "No more reports can be read for this question. Answer with what you have."
            task.told = told
            task.seconds = time.perf_counter() - start
            self.planner.tell(call.id, told)
            self.hear("task_done", task)

    def _announce(self, calls: Sequence[Call]) -> list[Task]:
        tasks = []
        for number, call in enumerate(calls, len(self.tasks) + 1):
            tool = call.tool if call.tool in TOOL_NAMES else "unknown"
            shown = self._arguments(call)
            tasks.append(Task(f"T{number}", len(self.thinking), tool, self._title(call), shown))
        self.tasks += tasks
        self.hear("tasks", tasks)
        return tasks

    def _send_back(self, call: Call, why: str) -> None:
        """The model wanted to finish, but something is missing."""
        [task] = self._announce([call])
        task.problem = task.told = why
        self.planner.tell(call.id, why)
        self.hear("task_done", task)

    def _call(self, call: Call, task: Task) -> str:
        arguments = call.arguments
        if call.tool == "get_figure":
            return self._get_figure(arguments, task)
        if call.tool == "ask_report":
            return self._ask_report(arguments, task)
        if call.tool == "calculate":
            return self._calculate(arguments, task)
        raise Problem("There is no such tool.")

    def _get_figure(self, arguments: dict, task: Task) -> str:
        ticker = self._ticker(arguments.get("ticker"))
        years = _years(arguments.get("fiscal_years"))
        if not years:
            raise Problem("Give at least one fiscal year, such as [2025].")
        if len(years) > MOST_YEARS:
            raise Problem(f"Give at most {MOST_YEARS} years.")
        measure = _measure(arguments.get("measure"))
        found = self.lookup.figures(ticker, measure, years)
        kept = self._remember(found, ticker, measure)
        task.ids = [f.id for f in kept]
        task.found = ", ".join(f.shown for f in kept) or None
        problems = [m.text for m in found.missing]
        task.problem = " ".join(problems) or None
        if problems:
            problems.append("Don't use another year instead.")
        return "\n".join([*map(_describe, kept), " ".join(problems)]).strip()

    def _ask_report(self, arguments: dict, task: Task) -> str:
        ticker = self._ticker(arguments.get("ticker"))
        years = _years(arguments.get("fiscal_year"))
        question = str(arguments.get("question") or "").strip()
        if not years or not question:
            raise Problem("Give a fiscal year and a question.")
        statement, problem = self.lookup.statement(ticker, years[0], question)
        if statement is None:
            raise Problem(problem)
        same = [s for s in self.statements.values() if s.reading == statement.reading]
        if same:
            statement = same[0]
        else:
            statement = statement.model_copy(update={"id": f"S{len(self.statements) + 1}"})
            self.statements[statement.id] = statement
        task.ids, task.found = [statement.id], statement.text
        about = f"{statement.company}, fiscal {statement.year}"
        return f"{statement.id}. {about}: {statement.text}"

    def _calculate(self, arguments: dict, task: Task) -> str:
        ids = list(dict.fromkeys(i.upper() for i in _as_list(arguments.get("ids"))))
        figures = []
        for one in ids:
            figure = self.figures.get(one)
            if figure is None and one in self.results:
                figure = self.results[one].figure
                if figure is None:
                    raise Problem(f"{one} can't be used again. Use the ids of its figures.")
            if one in self.statements:
                raise Problem(
                    f"{one} is a sentence, not an amount. Use get_figure to look the amount up."
                )
            if figure is None:
                name = one if ID.fullmatch(one) else "such id"
                raise Problem(f"There is no {name}. Look the amounts up first.")
            figures.append(figure)
        operation = str(arguments.get("operation"))
        if operation in OPERATIONS:
            figures = self._from_one_report(self._counted_alike(figures))
            self._check_made(figures)
        result = calculate(operation, figures)
        same = [r for r in self.results.values() if r.sentence == result.sentence]
        if same:
            result = same[0]
        else:
            name = f"C{len(self.results) + 1}"
            figure = result.figure
            if figure:
                made_from = tuple(self._roots(result.figures))
                figure = figure.model_copy(update={"id": name, "made_from": made_from})
            result = result.model_copy(update={"id": name, "figure": figure})
            self.results[name] = result
        task.ids, task.found = [result.id], result.shown
        if operation in ("highest", "lowest"):
            first = result.figures[0]
            years_only = len({f.ticker for f in result.figures}) == 1
            winner = f"Fiscal {first.year}" if years_only else first.company
            task.found = f"{winner}, {result.shown}"
        return f"{result.id}. {result.sentence}"

    def _counted_alike(self, figures: list[Figure]) -> list[Figure]:
        """Figures of one company for several years, all taken from rows that share a year.

        The model may have looked the years up one by one, each in its own report.
        """
        years: dict[tuple[str, str], list[int]] = {}
        for f in figures:
            if not f.made_from:
                years.setdefault((f.ticker, f.measure), []).append(f.year)
        alike: dict[tuple[str, str, int], Figure] = {}
        for (ticker, measure), own in years.items():
            if len(set(own)) < 2:
                continue
            found = self.lookup.figures(ticker, measure, own)
            for figure in self._remember(found, ticker, measure):
                alike[ticker, measure, figure.year] = figure
        for (ticker, measure), own in years.items():
            if len(set(own)) > 1 and any((ticker, measure, year) not in alike for year in own):
                whose = possessive(COMPANIES.get(ticker, ticker))
                raise Refused(NOT_ALIKE.format(what=f"{whose} {measure}"))
        return [f if f.made_from else alike.get((f.ticker, f.measure, f.year), f) for f in figures]

    def _from_one_report(self, figures: list[Figure]) -> list[Figure]:
        """Two measures of one company and year, both as the newer of their reports has them."""
        if len(figures) != 2 or any(f.made_from for f in figures):
            return figures
        old, new = sorted(figures, key=lambda f: f.report)
        apart = (old.ticker, old.year) != (new.ticker, new.year)
        if apart or old.measure == new.measure or old.report == new.report:
            return figures
        again = self.lookup.in_report(old.ticker, old.measure, old.year, new.report)
        if again is None:
            raise Refused(NOT_ALIKE.format(what=f"{possessive(old.company)} {old.measure}"))
        [again] = self._remember(Found(figures=[again]), old.ticker, old.measure)
        return [again if f is old else f for f in figures]

    def _check_made(self, figures: Sequence[Figure]) -> None:
        """Margins of one company over years need the amounts behind them to be counted alike."""
        behind: dict[tuple[str, str], dict[int, Figure]] = {}
        for f in (self.figures[i] for one in figures for i in one.made_from):
            years = behind.setdefault((f.ticker, f.measure), {})
            if not same_amount(years.setdefault(f.year, f), f):
                raise Refused(NOT_ALIKE.format(what=f"{possessive(f.company)} {f.measure}"))
        for (ticker, measure), years in behind.items():
            if len(years) < 2:
                continue
            alike = {f.year: f for f in self.lookup.figures(ticker, measure, list(years)).figures}
            same = all(y in alike and same_amount(alike[y], f) for y, f in years.items())
            if not same or len({f.basis for f in alike.values()}) > 1:
                whose = possessive(COMPANIES.get(ticker, ticker))
                raise Refused(NOT_ALIKE.format(what=f"{whose} {measure}"))

    # What has been found

    def _remember(self, found: Found, ticker: str, measure: str) -> list[Figure]:
        """Gives new figures an id, and keeps what the notes need."""
        self.missing += found.missing
        self.restated += found.restated
        self.not_linked += [(ticker, measure, *years) for years in found.not_linked]
        kept = []
        for figure in found.figures:
            same_year = [
                f
                for f in self.figures.values()
                if (f.ticker, f.measure, f.year) == (ticker, figure.measure, figure.year)
            ]
            same = [f for f in same_year if f.amount == figure.amount]
            if same and (figure.doubt or not same[0].doubt):
                figure = same[0].model_copy(update={"basis": figure.basis})
            elif same:
                figure = figure.model_copy(update={"id": same[0].id})
            else:
                figure = figure.model_copy(update={"id": f"F{len(self.figures) + 1}"})
                self.restated += [r for f in same_year if (r := _restated(f, figure))]
            self.figures[figure.id] = figure
            kept.append(figure)
        return kept

    def _no_such(self, given: Sequence[str]) -> str:
        wrong = [i for i in given if ID.fullmatch(i) and not self._known(i)]
        names = [*self.results, *self.figures, *self.statements]
        choose = f"Choose from {_list(names)}." if names else "Nothing has been found yet."
        return f"There is no {_list(wrong) if wrong else 'such id'}. {choose}"

    def _known(self, name: str) -> bool:
        return name in self.figures or name in self.statements or name in self.results

    def _everything(self) -> list[str]:
        """The calculations if there are any, or else all that was found."""
        return [*(self.results or self.figures), *self.statements]

    def _roots(self, figures: Sequence[Figure]) -> list[str]:
        """The looked-up figures behind some figures, each once."""
        ids = [i for f in figures for i in (f.made_from or (f.id,))]
        return list(dict.fromkeys(ids))

    def _used(self, ids: Sequence[str]) -> tuple[list[Figure], list[Statement]]:
        figures = [i for i in ids if i in self.figures]
        for one in ids:
            if one in self.results:
                figures += self._roots(self.results[one].figures)
        statements = [self.statements[i] for i in ids if i in self.statements]
        return [self.figures[i] for i in dict.fromkeys(figures)], statements

    def _left_out(self, ids: Sequence[str]) -> list[str]:
        """Companies and years in the question that the chosen results don't cover."""
        if not self._everything():
            return []
        figures, statements = self._used(ids)
        used = {f.ticker for f in figures} | {s.ticker for s in statements}
        ready = [t for t in self.named if t in self.lookup.reports]
        left_out = [COMPANIES[t] for t in ready if t not in used]
        return left_out or [f"fiscal {year}" for year in self._years_left_out(ids)]

    def _years_left_out(self, ids: Sequence[str]) -> list[int]:
        """Years the question covers and the chosen results don't."""
        figures, statements = self._used(ids)
        tickers = [t for t in self.named if t in self.lookup.reports]
        tickers = tickers or list({f.ticker for f in figures})
        if not tickers:
            return []
        newest = max((r for t in tickers for r in self.lookup.reports[t].values()), key=_year_of)
        years = set(years_in(self.question, newest))
        span = SPAN.search(self.question)
        operations = {self.results[i].operation for i in ids if i in self.results}
        if span and operations & USE_EVERY_YEAR:
            years |= set(range(int(span[1]), int(span[2]) + 1))
        covered = {f.year for f in figures}
        covered |= {f.since for i in ids if i in self.results for f in self.results[i].figures}
        # A report also tells about the two years before its own.
        covered |= {s.year - back for s in statements for back in range(YEARS_BACK + 1)}
        return sorted(y for y in years - covered if y <= newest.fiscal_year)

    def _not_compared(self, ids: Sequence[str]) -> list[str]:
        """Ids that only list one measure for several companies, such as two growth rates."""
        chosen = [self.results[i].figure if i in self.results else self.figures.get(i) for i in ids]
        if len(chosen) < 2 or None in chosen or len({f.measure for f in chosen}) > 1:
            return []
        one_each = len({f.ticker for f in chosen}) == len(chosen)
        return list(ids) if one_each else []

    # The answer

    def _answer(self, ids: list[str], why_all: str | None, seconds: float) -> AgentAnswer:
        ids = list(dict.fromkeys(ids))
        results = [self.results[i] for i in ids if i in self.results]
        for result in results:  # a ranking of growth rates also shows how each one was worked out
            results += [self.results[f.id] for f in result.figures if f.id in self.results]
        results = list({r.id: r for r in results}.values())
        inside = set(self._roots([f for r in results for f in r.figures]))
        ids = [i for i in ids if i not in inside]  # a calculation already gives its figures
        figures, statements = self._used(ids)
        lines = tuple(self._line(i) for i in ids)
        notes, incomplete = self._notes(ids, why_all)
        status = "partial" if incomplete else "answered"
        return AgentAnswer(
            question=self.question,
            status=status if lines else "not_found",
            lines=lines,
            figures=tuple(figures),
            results=tuple(results),
            statements=tuple(statements),
            readings=self.lookup.readings,
            notes=tuple(notes),
            tasks=tuple(self.tasks),
            thinking=tuple(self.thinking),
            seconds=seconds,
            settings=self.settings,
        )

    def _line(self, name: str) -> ShownLine:
        if name in self.results:
            result = self.results[name]
            cites = tuple(self._roots(result.figures))
            return ShownLine(text=result.sentence, cites=cites, result=name)
        if name in self.statements:
            s = self.statements[name]
            about = f"{s.company}, fiscal {s.year}"
            return ShownLine(text=s.text, cites=(name,), about=about, doubt=s.doubt)
        figure = self.figures[name]
        return ShownLine(text=say(figure), cites=(name,), doubt=figure.doubt)

    def _notes(self, ids: Sequence[str], why_all: str | None) -> tuple[list[str], bool]:
        """What the reader should know, and whether something is missing from the answer."""
        figures, statements = self._used(ids)
        have = {(f.ticker, f.year) for f in figures} | {(s.ticker, s.year) for s in statements}
        used = {ticker for ticker, _ in have}
        gone = [no_report(t) for t in self.named if t not in self.lookup.reports]
        gone += [
            m.text
            for m in self.missing
            if ((m.ticker, m.year) not in have if m.year else m.ticker not in used)
        ]
        mentioned = {m.ticker for m in self.missing}
        found = {f.ticker for f in self.figures.values()}
        found |= {s.ticker for s in self.statements.values()}
        for t in self.named:
            if have and t in self.lookup.reports and t not in used:
                if t in found:
                    text = f"{COMPANIES[t]} is named in the question, but it isn't in this answer."
                    gone.append(text)
                elif t not in mentioned:
                    text = f"{COMPANIES[t]} is named in the question, but nothing was found for it."
                    gone.append(text)
        said = {m.year for m in self.missing if (m.ticker, m.year) not in have}
        years = [f"fiscal {y}" for y in self._years_left_out(ids) if have and y not in said]
        if years:
            are = "aren't" if len(years) > 1 else "isn't"
            gone.append(f"The question covers {_list(years)}, which {are} in this answer.")
        if why_all:
            gone.append(why_all)
        notes = list(dict.fromkeys(gone))
        measures = {(f.company, f.measure) for f in figures}
        amounts = {(f.company, f.measure, f.year, f.amount) for f in figures}
        for r in self.restated:
            if (r.company, r.measure) in measures:
                note = (
                    f"{r.company} later restated its {r.measure} for fiscal {r.year}, from "
                    f"{r.older.shown} to {r.newer.shown}."
                )
                for which, f in (("later", r.newer), ("earlier", r.older)):
                    if (r.company, r.measure, r.year, f.amount) in amounts:
                        note += f" The {which} figure is used."
                notes.append(note)
        for ticker, measure, newer, older in self.not_linked:
            if {(ticker, newer), (ticker, older)} & have and (ticker, older) in have:
                whose = possessive(COMPANIES.get(ticker, ticker))
                notes.append(
                    f"{whose} {measure} for fiscal {older} comes from a separate report with no "
                    "year in common, so a restated figure would not show."
                )
        notes += _different_ends(figures)
        return list(dict.fromkeys(notes)), bool(gone)

    # Helpers

    def _step(self, moment: str, step: str, found: Any) -> None:
        if moment == "read":
            self.now.reads.append(found)
            return
        self.hear("step", (self.now, moment, step, found))

    def _ticker(self, given: Any) -> str:
        text = str(given or "").strip()
        if text.upper() in self.lookup.reports or text.upper() in COMPANIES:
            return text.upper()
        by_name = companies_in(text)
        if by_name:
            return next(iter(by_name))
        tickers = ", ".join(self.lookup.reports)
        raise Problem(f"There is no report for that company. Use one of these tickers: {tickers}.")

    def _arguments(self, call: Call) -> dict[str, Any]:
        """What the model asked for, as code understood it. What makes no sense is left out."""
        given = call.arguments
        shown: dict[str, Any] = {}
        if call.tool in ("get_figure", "ask_report"):
            try:
                shown["ticker"] = self._ticker(given.get("ticker"))
            except Problem:
                pass
        if call.tool == "get_figure":
            try:
                shown["measure"] = _measure(given.get("measure"))
            except Problem:
                pass
            shown["fiscal_years"] = _years(given.get("fiscal_years"))[:MOST_YEARS]
        elif call.tool == "ask_report":
            shown["fiscal_year"] = next(iter(_years(given.get("fiscal_year"))), None)
            shown["question"] = str(given.get("question") or "").strip()
        if call.tool == "calculate" and given.get("operation") in OPERATIONS:
            shown["operation"] = given["operation"]
        if call.tool in ("calculate", "answer"):
            ids = [i.upper() for i in _as_list(given.get("ids"))]
            shown["ids"] = [i for i in ids if ID.fullmatch(i)]
        return shown

    def _title(self, call: Call) -> str:
        arguments = call.arguments
        if call.tool == "answer":
            return "Choose what to show"
        if call.tool == "calculate":
            return OPERATION_TITLES.get(str(arguments.get("operation")), "Calculate")
        try:
            company = COMPANIES.get(self._ticker(arguments.get("ticker")), "")
        except Problem:
            company = "An unknown company"
        if call.tool == "get_figure":
            years = _years(arguments.get("fiscal_years"))
            try:
                what = _measure(arguments.get("measure"))
            except Problem:
                what = "an amount"
            when = f", fiscal {_span(years)}" if years else ""
            return f"{company}: {what}{when}"
        if call.tool == "ask_report":
            years = _years(arguments.get("fiscal_year"))
            when = f", fiscal {years[0]}" if years else ""
            return f"{company}{when}: {str(arguments.get('question') or '').strip()}"
        return "Something the agent can't do"


def _restated(a: Figure, b: Figure) -> Restated | None:
    """One year with different amounts in two reports, whichever was looked up first."""
    if a.doubt or b.doubt or a.report == b.report or same_amount(a, b):
        return None
    older, newer = sorted((a, b), key=lambda f: f.report)
    return Restated(company=a.company, measure=a.measure, year=a.year, newer=newer, older=older)


def _year_of(report: Report) -> int:
    return report.fiscal_year


def _describe(f: Figure) -> str:
    called = f' The filing calls it "{f.called}".' if f.called else ""
    doubt = f" Not confirmed: {f.doubt}" if f.doubt else ""
    return f"{f.id}. {f.company}, {f.measure}, fiscal {f.year}: {f.shown}.{called}{doubt}"


def _different_ends(figures: Sequence[Figure]) -> list[str]:
    """Fiscal 2025 can end in January at one company and in December at another."""
    for year in sorted({f.year for f in figures}, reverse=True):
        ends = {f.company: f.ended for f in figures if f.year == year}
        months = [y * 12 + m for y, m in ends.values()]
        if len(ends) > 1 and max(months) - min(months) > 1:
            (first, end), *others = ends.items()
            parts = [f"{possessive(first)} fiscal {year} ended in {_month(end)}"]
            parts += [f"{possessive(company)} in {_month(end)}" for company, end in others]
            joined = f"{', '.join(parts[:-1])}, and {parts[-1]}"
            return [f"These years don't end together: {joined}."]
    return []


def _month(end: tuple[int, int]) -> str:
    return f"{MONTHS[end[1] - 1].capitalize()} {end[0]}"


def _measure(given: Any) -> str:
    text = " ".join(str(given or "").split())
    for match in reversed(companies_in(text).values()):
        text = text[: match.start()] + re.sub(r"^['’]s?\s*", "", text[match.end() :])
    text = text.strip()
    if not MEASURE.fullmatch(text) or len(text.split()) > MOST_WORDS:
        raise Problem("The measure must be the plain name of one amount, such as total revenue.")
    if NOT_A_MEASURE.search(text):
        raise Problem(
            "The measure must be an amount that the report gives. For growth, a change or a "
            "margin, look up the amounts and use calculate."
        )
    return text


def _years(given: Any) -> list[int]:
    years = []
    for one in _as_list(given):
        found = re.search(r"(?:19|20)\d\d", str(one))
        if found:
            years.append(int(found[0]))
    return years


def _span(years: Sequence[int]) -> str:
    years = sorted(set(years))
    if len(years) > 2 and years[-1] - years[0] == len(years) - 1:
        return f"{years[0]} to {years[-1]}"
    return _list([str(y) for y in years])


def _as_list(given: Any) -> list[str]:
    if given is None:
        return []
    if isinstance(given, str):
        return re.findall(r"\w+", given)
    return [str(one) for one in given] if isinstance(given, (list, tuple)) else [str(given)]


def _list(names: Sequence[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
