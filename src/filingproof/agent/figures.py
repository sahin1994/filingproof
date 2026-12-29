"""Reads amounts out of a checked answer: from the quoted table row, or from the quoted sentence.

Nothing is taken from the model's own wording except which amount it pointed at.
"""

import math
import re
from collections import Counter
from typing import Literal

from filingproof.checks import (
    CAN_BE_NEGATIVE,
    SCALES,
    Cell,
    cells_of,
    digits_in,
    find_figures,
    is_per_share,
    without_repeats,
)
from filingproof.checks import Figure as Written
from filingproof.models import Answer, Frozen, Report, Table

Kind = Literal["money", "percent", "per_share", "count"]
IN_PERCENT = re.compile(r"\b(?:margin|rate|percent|percentage|share of)\b|%", re.I)
PROFIT = re.compile(r"\b(?:income|earnings|profit|cash flow)\b", re.I)
LOSS = re.compile(r"\b(?:loss|deficit|negative)\b", re.I)
SHARES = re.compile(r"\bshares\b", re.I)
MORE_THAN_ONE = "The sentence holds more than one amount."
NO_UNIT = "The table does not say which unit it uses."


class Figure(Frozen):
    """One amount, for one company, measure and fiscal year."""

    id: str = ""
    ticker: str
    company: str
    measure: str
    year: int
    since: int | None = None  # the first year, for growth over several
    ended: tuple[int, int]  # the year and month the fiscal year ended
    amount: float
    step: float  # how precisely it is known: 1,000,000 for a table in millions
    kind: Kind
    shown: str
    cell: str  # as it is printed in the filing
    called: str | None  # the filing's own name for the row
    doubt: str | None = None  # why it can't be used in a calculation
    reading: str = ""  # the answer it came from
    made_from: tuple[str, ...] = ()  # the figures behind it, if it was calculated
    basis: int = 0  # figures of a company with another number were counted in another way


def read_figures(answer: Answer, measure: str, report: Report) -> list[Figure]:
    """The figure for the year that was asked about, then other years from the same table row."""
    if not answer.sentence or not answer.source:
        return []
    written = without_repeats(find_figures(answer.sentence))
    if not written:
        return []
    return _from_row(answer, measure, report, written) or [
        _from_sentence(answer, measure, report, written)
    ]


def show(amount: float, step: float, kind: Kind) -> str:
    """No more digits than are known: $16.3 billion, not $16,300 million."""
    sign = "−" if amount < 0 else ""
    amount = abs(amount)
    if kind == "percent":
        return f"{sign}{amount:,.{_decimals(step)}f}%"
    if kind == "per_share":
        return f"{sign}${amount:,.{_decimals(step)}f}"
    dollar = "$" if kind == "money" else ""
    for name, scale in SCALES.items():
        if 1 < step <= scale and step * 1000 > scale:
            return f"{sign}{dollar}{amount / scale:,.{_decimals(step / scale)}f} {name}"
    return f"{sign}{dollar}{amount:,.{_decimals(step)}f}"


def _from_row(answer: Answer, measure: str, report: Report, written: list[Written]) -> list[Figure]:
    """Every year in the quoted row that has a column of its own."""
    table, [year] = answer.source.table, answer.scope.years
    if table is None:
        return []
    found = [
        (figure, cell)
        for figure in written
        for cell in cells_of(figure, answer.quote, table)
        if table.years[cell.column] == year
    ]
    if not found:
        return []
    figure, main = found[0]
    doubt = _failed(answer, "quote", "numbers")
    if len({_value(cell, table, f)[0] for f, cell in found}) > 1:
        doubt = doubt or MORE_THAN_ONE

    def make(cell: Cell, its_year: int) -> Figure:
        amount, step, kind, problem = _value(cell, table, figure, measure)
        return Figure(
            ticker=report.ticker,
            company=report.company,
            measure=measure,
            year=its_year,
            ended=_ended(report, its_year),
            amount=amount,
            step=step,
            kind=kind,
            shown=show(amount, step, kind),
            cell=cell.text,
            called=main.row.label.strip(" :") or None,
            doubt=doubt or problem,
        )

    kind = _value(main, table, figure)[2]
    others = [
        Cell(text=value, row=main.row, column=column)
        for column, value in enumerate(main.row.values)
        if table.years[column] not in (None, year) and re.search(r"\d", value)
    ]
    others = [cell for cell in others if _value(cell, table, figure)[2] == kind]
    columns = Counter(table.years[cell.column] for cell in others)
    alone = [cell for cell in others if columns[table.years[cell.column]] == 1]
    return [make(main, year), *(make(cell, table.years[cell.column]) for cell in alone)]


def _value(
    cell: Cell, table: Table, figure: Written, measure: str = ""
) -> tuple[float, float, Kind, str | None]:
    """The amount in a cell, how precisely it is known, what kind it is, and any doubt."""
    digits = digits_in(cell.text)
    precision = 10.0 ** -len(digits.partition(".")[2])
    below_zero = re.search(r"[(−–-]\s*\$?\s*[\d.]", cell.text)
    sign = -1 if below_zero and CAN_BE_NEGATIVE.search(f"{cell.row.label} {measure}") else 1
    number = sign * float(digits)
    if "%" in cell.text:
        return number, precision, "percent", None
    if is_per_share(cell, table):
        return number, precision, "per_share", None
    if SHARES.search(cell.row.label):
        return number, precision, "count", "Numbers of shares can use a different unit."
    money = figure.money or any("$" in value for value in cell.row.values)
    kind = "money" if money else "count"
    if table.unit is None:
        return number, precision, kind, NO_UNIT
    scale = SCALES[table.unit.removesuffix("s")]
    return number * scale, precision * scale, kind, None


def _from_sentence(answer: Answer, measure: str, report: Report, written: list[Written]) -> Figure:
    """The one amount in the sentence. Its checks have already compared it with the filing."""
    [year] = answer.scope.years
    fitting = [f for f in written if f.percent == bool(IN_PERCENT.search(measure))] or written
    figure = fitting[0]
    doubt = _failed(answer, "quote", "numbers", "unit", "year")
    if len({f.digits for f in fitting}) > 1:
        doubt = doubt or MORE_THAN_ONE
    scale = SCALES.get(figure.scale, 1)
    lost = LOSS.search(answer.sentence) and PROFIT.search(measure)
    amount = float(figure.digits) * scale * (-1 if figure.negative or lost else 1)
    step = scale * 10.0 ** -len(figure.digits.partition(".")[2])
    if figure.percent:
        kind = "percent"
    elif figure.money and "per share" in measure.lower():
        kind = "per_share"
    else:
        kind = "money" if figure.money else "count"
    return Figure(
        ticker=report.ticker,
        company=report.company,
        measure=measure,
        year=year,
        ended=_ended(report, year),
        amount=amount,
        step=step,
        kind=kind,
        shown=show(amount, step, kind),
        cell=figure.shown,
        called=None,
        doubt=doubt,
    )


def _failed(answer: Answer, *names: str) -> str | None:
    """Why a figure can't be relied on, or None when these checks passed."""
    problems = [c.detail for c in answer.checks if c.name in names and c.status != "pass"]
    return problems[0] if problems else None


def _ended(report: Report, year: int) -> tuple[int, int]:
    return report.period_end.year + year - report.fiscal_year, report.period_end.month


def _decimals(step: float) -> int:
    return max(0, round(-math.log10(step)))
