"""Reads amounts out of a checked answer: from the quoted table row, or from the quoted sentence.

Nothing is taken from the model's own wording except which amount it pointed at.
"""

import math
import re
from collections import Counter
from typing import Literal

from filingproof.checks import (
    CAN_BE_NEGATIVE,
    FALL,
    SCALES,
    UP_TO_A_FIGURE,
    Cell,
    cells_of,
    digits_in,
    find_figures,
    is_per_share,
    sentence_with,
    without_repeats,
)
from filingproof.checks import Figure as Written
from filingproof.models import Answer, Frozen, Report, Table

Kind = Literal["money", "percent", "per_share", "count"]
IN_PERCENT = re.compile(r"\b(?:margin|rate|percent|percentage|share of)\b|%", re.I)
PROFIT = re.compile(r"\b(?:income|earnings|profit|cash flow)\b", re.I)
LOSS = re.compile(r"\b(?:loss|losses|lost|deficit|negative|outflows?|used)\b", re.I)
GAIN = re.compile(r"\b(?:income|earnings|profit|gains?|provided|generated)\b", re.I)
RISE = re.compile(
    r"\b(?:increas\w*|r[io]se|grew|grown?|growth|up|higher|improv\w*|chang\w*)\b", re.I
)
NOT_YET = re.compile(  # "may" but not "May"
    r"\b(?:expect\w*|anticipat\w*|estimat\w*|forecast\w*|target\w*|plan(?:s|ned)?|could|may|might"
    r"|would|will|up to|at least|no more than|not exceed|as much as)\b"
)
SHARES = re.compile(r"\bshares\b", re.I)
A_CHANGE = "The sentence gives a change, not the amount."
A_LIMIT = "The sentence gives a limit or a forecast, not an amount that was reported."
OTHER_UNIT = "The table's unit may not apply to a count."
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
    report: int = 0  # the fiscal year of the report it was read in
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
        if len(cell.row.values) == len(table.years) and table.years[cell.column] == year
    ]
    if not found:
        return []
    figure, main = found[0]
    doubt = _failed(answer, "quote", "numbers", "unit", "year")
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
            report=report.fiscal_year,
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
    number = _signed(float(digits), cell, measure)
    if "%" in cell.text:
        return number, precision, "percent", None
    if is_per_share(cell, table):
        return number, precision, "per_share", None
    money = figure.money or any("$" in value for value in cell.row.values)
    if SHARES.search(cell.row.label) or not money:
        return number, precision, "count", OTHER_UNIT
    if table.unit is None:
        return number, precision, "money", NO_UNIT
    scale = SCALES[table.unit.removesuffix("s")]
    return number * scale, precision * scale, "money", None


def is_a_loss(name: str) -> bool:
    """Its amounts say how much was lost or used: "net loss", but not "net income (loss)"."""
    return bool(LOSS.search(name)) and not GAIN.search(name)


def _signed(size: float, cell: Cell, measure: str) -> float:
    """Below zero means a loss, unless the measure is itself a loss. Then it is the size."""
    label = cell.row.label
    bracket = re.compile(r"[(−–-]\s*\$?\s*[\d.]")
    can_be_negative = CAN_BE_NEGATIVE.search(label) or LOSS.search(label)
    below_zero = bracket.search(cell.text) and (can_be_negative or PROFIT.search(measure))
    if is_a_loss(label) and not any(bracket.search(value) for value in cell.row.values):
        below_zero = is_a_loss(measure) or PROFIT.search(measure)  # "Net loss  2,701"
    amount = -size if below_zero else size
    return -amount if is_a_loss(measure) and can_be_negative else amount


def _from_sentence(answer: Answer, measure: str, report: Report, written: list[Written]) -> Figure:
    """The one amount in the sentence. Its checks have already compared it with the filing."""
    [year] = answer.scope.years
    fitting = [f for f in written if f.percent == bool(IN_PERCENT.search(measure))] or written
    figure = fitting[0]
    doubt = _failed(answer, "quote", "numbers", "unit", "year") or _not_an_amount(answer, figure)
    if len({f.digits for f in fitting}) > 1:
        doubt = doubt or MORE_THAN_ONE
    scale = SCALES.get(figure.scale, 1)
    amount = float(figure.digits) * scale
    before, _ = _around(figure, answer.sentence)
    if is_a_loss(measure):
        amount *= -1 if GAIN.search(before) and not figure.negative else 1
    elif figure.negative or (is_a_loss(before) and PROFIT.search(measure)):
        amount *= -1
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
        report=report.fiscal_year,
        called=None,
        doubt=doubt,
    )


def _not_an_amount(answer: Answer, figure: Written) -> str | None:
    """ "Rose by $5 million" and "up to $5 million" don't say what the measure was."""
    text = sentence_with(figure, answer.quote, answer.source.text)
    in_filing = [f for f in find_figures(text) if f.digits == figure.digits]
    for one, sentence in [(figure, answer.sentence), *((f, text) for f in in_filing[:1])]:
        before, after = _around(one, sentence)
        if NOT_YET.search(before):
            return A_LIMIT
        moved = FALL.search(before) or RISE.search(before)
        if moved and not UP_TO_A_FIGURE.search(before):
            return A_CHANGE
        next_word = re.match(r"\s*(?:\w+\s+)?\w+", after)
        if next_word and (FALL.search(next_word[0]) or RISE.search(next_word[0])):
            return A_CHANGE
    return None


def _around(figure: Written, sentence: str) -> tuple[str, str]:
    """The words since the figure before it, and the words after it."""
    earlier = [f.end for f in find_figures(sentence) if f.end <= figure.start]
    return sentence[max(earlier, default=0) : figure.start], sentence[figure.end :]


def _failed(answer: Answer, *names: str) -> str | None:
    """Why a figure can't be relied on, or None when these checks passed."""
    problems = [c.detail for c in answer.checks if c.name in names and c.status != "pass"]
    return problems[0] if problems else None


def _ended(report: Report, year: int) -> tuple[int, int]:
    return report.period_end.year + year - report.fiscal_year, report.period_end.month


def _decimals(step: float) -> int:
    return max(0, round(-math.log10(step)))
