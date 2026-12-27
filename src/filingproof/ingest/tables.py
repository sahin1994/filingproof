"""Reads the unit, the years and the rows of a table from its text.

Tables arrive as lines of text with two or more spaces between columns. When a unit or a year
isn't clear, the answer here is None. A wrong guess would let a wrong figure pass the checks.
"""

import re
from collections import Counter
from collections.abc import Sequence
from datetime import date

from filingproof.ingest.filings import column_year
from filingproof.models import Report, Table, TableRow, Unit

MONTHS = [
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
]  # fmt: skip
YEAR = re.compile(r"\b(?:19|20)\d\d\b")
MONTH_DAY = re.compile(rf"\b({'|'.join(MONTHS)})\s+(\d{{1,2}})\b", re.I)
VALUE = re.compile(r"\$?\s*\(?\s*\$?\s*(?:\d[\d,]*\.?\d*|\.\d+|[—–-])\s*\)?\s*%?\s*\)?")
# The rest of the note is matched too, so "in millions, except shares in thousands" counts once.
UNIT = re.compile(
    r"(?:\bin (thousands|millions|billions)\b"
    r"|\b(thousands|millions|billions) of (?:u\.?s\.? )?(?:dollars|barrels|cubic feet|boe)\b"
    r"|\$ ?(thousands|millions|billions|mm)\b)[^()\n]*",
    re.I,
)
MOST_HEADING_ROWS = 8


def is_table(block: str) -> bool:
    """A block of text is a table when enough of its lines end in a number after a gap."""
    lines = [line for line in block.split("\n") if line.strip()]
    ends_in_value = [
        re.search(r"(\d[\d,.]*\)?\s*%?|—)\s*$", line) and re.search(r"\s{2,}|\|", line.strip())
        for line in lines
    ]
    return len(lines) >= 4 and sum(map(bool, ends_in_value)) >= 0.4 * len(lines)


def heading_rows(lines: Sequence[str]) -> int:
    """How many lines at the top name the columns, without group names such as "Assets"."""
    last = 0
    for number, line in enumerate(lines[:MOST_HEADING_ROWS], start=1):
        label, values = _read_row(line)
        if values and not all(_is_year(v) for v in values):
            break
        if (
            len(_cells(line)) > 1
            or YEAR.search(line)
            or MONTH_DAY.search(line)
            or UNIT.search(line)
        ):
            last = number
    return last


def find_unit(table: str, above: str) -> Unit | None:
    """The unit named in the table's headings, or else the nearest one in the text above it."""
    lines = table.split("\n")
    in_table = UNIT.search("\n".join(lines[: heading_rows(lines)]))
    in_text = list(UNIT.finditer(above))
    found = in_table or (in_text[-1] if in_text else None)
    if not found:
        return None
    word = next(g for g in found.groups() if g).lower()
    return "millions" if word == "mm" else word


def read_table(block: str, above: str, report: Report) -> Table:
    lines = [line for line in block.split("\n") if line.strip()]
    top = heading_rows(lines)
    parsed = [_read_row(line) for line in lines[top:]]
    rows = tuple(TableRow(label=label, values=values) for label, values in parsed if values)
    return Table(
        unit=find_unit("\n".join(lines), above),
        years=_column_years(lines[:top], lines[top:], rows, report),
        rows=rows,
    )


def split_by_year(block: str) -> list[str]:
    """Some tables stack one year under another. Give each year its own table and headings."""
    lines = [line for line in block.split("\n") if line.strip()]
    top = heading_rows(lines)
    starts = [i for i in range(top, len(lines)) if _names_a_year(lines[i])]
    if not starts:
        return [block]
    column_names = [line for line in lines[:top] if not YEAR.search(line)]
    pieces = [lines[: starts[0]]]
    for start, end in zip(starts, [*starts[1:], len(lines)], strict=True):
        pieces.append([*column_names, *lines[start:end]])
    return ["\n".join(piece) for piece in pieces]


def _cells(line: str) -> list[str]:
    """The cells of a line, with loose signs joined to their number: "(", "46", ")" is "(46)"."""
    line = re.sub(r":(?=(?:19|20)\d\d\b)", ":  ", line.strip())
    cells = [c.strip() for c in re.split(r"\s{2,}|\|", line) if c.strip()]
    joined: list[str] = []
    for cell in cells:
        if joined and re.fullmatch(r"\$|\(|\$\s*\(|\(\s*\$", joined[-1]):
            joined[-1] += cell
        elif joined and re.fullmatch(r"\)|%|\)\s*%", cell) and re.search(r"[\d—)]$", joined[-1]):
            joined[-1] += cell
        else:
            joined.append(cell)
    return joined


def _read_row(line: str) -> tuple[str, tuple[str, ...]]:
    """The label, then the values at the end of the line."""
    cells = _cells(line)
    start = len(cells)
    while start > 0 and VALUE.fullmatch(cells[start - 1]):
        start -= 1
    # In "2027  $1,200" the year names the row.
    if start == 0 and len(cells) > 1 and _is_year(cells[0]) and not _is_year(cells[1]):
        start = 1
    return " ".join(cells[:start]), tuple(re.sub(r"\s", "", c) for c in cells[start:])


def _is_year(cell: str) -> bool:
    return bool(YEAR.fullmatch(cell))


def _column_years(
    headings: Sequence[str], body: Sequence[str], rows: Sequence[TableRow], report: Report
) -> tuple[int | None, ...]:
    if not rows:
        return ()
    width = Counter(len(row.values) for row in rows).most_common(1)[0][0]
    unknown = (None,) * width
    if any(_names_a_year(line) for line in body):  # new years start part of the way down
        return unknown

    for number, line in enumerate(headings):
        cells = [c for c in _cells(line) if not UNIT.search(c)]
        years = _heading_years(cells, headings[:number], report)
        extra = len(cells) - width
        if any(years) and extra >= 0 and not any(years[:extra]):
            return tuple(years[extra:])

    text = " ".join(headings)
    if len(set(YEAR.findall(text))) == 1 and not re.search(r"change|%|\bvs?\b", text, re.I):
        for number, line in enumerate(headings):
            for year in _heading_years([line], headings[:number], report):
                if year:
                    return (year,) * width
    return unknown


def _names_a_year(line: str) -> bool:
    """A line under the headings that only gives a year or a date, such as "2023"."""
    label, values = _read_row(line)
    if values:
        return all(_is_year(v) for v in values) and (len(values) > 1 or not label)
    return len(line.strip()) < 60 and bool(YEAR.search(line))


def _heading_years(
    cells: Sequence[str], lines_above: Sequence[str], report: Report
) -> list[int | None]:
    """The fiscal year each heading cell stands for."""
    without_year = [c for c in cells if not YEAR.search(c)]
    dates_above = [d for text in [*lines_above, *without_year] for d in MONTH_DAY.findall(text)]
    with_year = [c for c in cells if YEAR.search(c)]
    years: list[int | None] = []
    for cell in cells:
        found = YEAR.findall(cell)
        if len(found) != 1:  # no year, or a comparison such as "2024 vs. 2023"
            years.append(None)
            continue
        month_day = MONTH_DAY.search(cell)
        if month_day:
            day = month_day.groups()
        elif len(dates_above) == 1:
            day = dates_above[0]
        elif len(dates_above) == len(with_year):
            day = dates_above[sum(y is not None for y in years)]
        else:
            day = None
        years.append(_fiscal_year(int(found[0]), day, report))
    return years


def _fiscal_year(year: int, day: tuple[str, str] | None, report: Report) -> int:
    """A bare year is already a fiscal year. A date has to be turned into one."""
    if day is None:
        return year
    try:
        end = date(year, MONTHS.index(day[0].lower()) + 1, int(day[1]))
    except ValueError:  # a day that doesn't exist, such as February 30
        return year
    return column_year(end, report.period_end, report.fiscal_year)
