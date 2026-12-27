"""Checks an answer against the passage it quotes. Plain code, no model.

Four checks: the quote is word for word in the passage, every figure in the answer is in the
quote, the unit is right and the year is right. When something can't be told, a check says
"unknown". It never says "pass" on a guess.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from filingproof.ingest.tables import MONTHS
from filingproof.models import Check, Draft, Passage, Scope, Table, TableRow

SCALES = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12}
SCALE = rf"(?:{'|'.join(SCALES)})"
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?|\.\d+")
YEAR = re.compile(r"(?<![\d,.$])(?:19|20)\d\d(?![\d%]|[,.]\d)")
DATE = re.compile(rf"\b(?:{'|'.join(MONTHS)})\s+\d{{1,2}}(?:,?\s+(?:19|20)\d\d)?\b", re.I)
FORM_NAME = re.compile(r"\b10-[KQ]\b", re.I)
FIGURE = re.compile(
    rf"(?P<sign>[-−–])?(?P<open>\()?(?P<money>\$)?\s*(?P<open2>\()?\s*"
    rf"(?P<digits>\d[\d,]*(?:\.\d+)?|\.\d+)(?P<close>\))?"
    rf"\s*(?P<percent>%|percent\b|per cent\b)?\s*(?P<scale>{SCALE})?",
    re.I,
)
NEGATIVE = re.compile(
    r"\b(loss|losses|lost|negative|minus|decreas\w*|declin\w*|fell|fall|down|drop\w*|lower|reduc\w*"
    r"|deficit|outflow|used|benefit)\b",
    re.I,
)
# Rows where brackets mean below zero. On a row of payments they only mean money going out.
CAN_BE_NEGATIVE = re.compile(
    r"income|loss|earnings|profit|gain|change|increase|growth|net cash|margin|return", re.I
)
PER_SHARE = re.compile(r"\bper (?:\w+ ){0,2}share\b", re.I)
COMPARED_WITH = re.compile(
    r"\b(?:compared (?:to|with)|from|since|versus|vs\.?|than(?: in)?|over)\s*"
    r"(?:fiscal\s*)?(?:year\s*)?$",
    re.I,
)
TABLE_ROW = re.compile(r"\S {2,}[$(]*\s*\d")  # cells are kept apart by two spaces
RESPECTIVELY = re.compile(r"\brespectively\b", re.I)
SEVERITY = {"pass": 0, "nearby": 1, "unknown": 2, "fail": 3}


@dataclass(frozen=True)
class Figure:
    """A figure in a sentence. Years and dates are not figures."""

    digits: str
    shown: str
    scale: str | None
    money: bool
    percent: bool
    negative: bool
    start: int
    end: int


@dataclass(frozen=True)
class Cell:
    """A table cell that holds a figure from the answer."""

    text: str
    row: TableRow
    column: int


Finding = tuple[str, str]  # status, detail


def check(draft: Draft, passage: Passage, scope: Scope) -> list[Check]:
    figures = _without_repeats(find_figures(draft.sentence))
    results = {
        "quote": _check_quote(draft.quote, passage),
        "numbers": _worst([_check_number(f, draft, passage) for f in figures], "No figures"),
        "unit": _worst([_check_unit(f, draft, passage) for f in figures], "No figures"),
        "year": _check_years(figures, draft, passage, scope),
    }
    return [Check(name=n, status=status, detail=detail) for n, (status, detail) in results.items()]


def what_to_copy(draft: Draft, passage: Passage) -> str:
    """Help for the model's next try: the line to quote, or the number behind a rounded figure."""
    figures = find_figures(draft.sentence)
    if not quote_is_in(draft.quote, passage):
        digits = {f.digits for f in figures}
        lines = [s for s in _sentences(passage.text) if digits & _numbers(s)]
        if not lines:
            return ""
        wanted = set(_tokens(draft.quote))
        closest = max(lines, key=lambda line: len(wanted & set(_tokens(line))))
        return f'Quote this whole line: "{closest}"'
    for figure in (f for f in figures if f.scale and f.digits not in _numbers(draft.quote)):
        for text in NUMBER.findall(draft.quote):
            number = _digits(text)
            if len(number) >= len(_only_digits(figure)) and any(
                _rounds_to(figure, float(number) * scale) for scale in SCALES.values()
            ):
                return f"Copy {text} as it is written."
    return ""


def find_figures(sentence: str) -> list[Figure]:
    """Every figure in a sentence, leaving out years, dates and the names of forms."""
    text = sentence
    for not_a_figure in (DATE, FORM_NAME, YEAR):
        text = not_a_figure.sub(lambda m: " " * len(m[0]), text)
    figures = []
    for m in FIGURE.finditer(text):
        brackets = bool(m["open"] or m["open2"]) and bool(m["close"])
        minus = bool(m["sign"]) and not re.search(r"[\w)]$", text[: m.start()])
        figures.append(
            Figure(
                digits=_digits(m["digits"]),
                shown=" ".join(m[0].split()),
                scale=m["scale"].lower() if m["scale"] else None,
                money=bool(m["money"]),
                percent=bool(m["percent"]),
                negative=brackets or minus,
                start=m.start(),
                end=m.end(),
            )
        )
    return figures


# Quote and numbers


def quote_is_in(quote: str, passage: Passage) -> bool:
    return _contains(passage.text, quote)


def _check_quote(quote: str, passage: Passage) -> Finding:
    if quote_is_in(quote, passage):
        return "pass", passage.section
    return "fail", "The quote is not in the passage word for word."


def _check_number(figure: Figure, draft: Draft, passage: Passage) -> Finding:
    if figure.digits in _numbers(draft.quote):
        source = draft.quote
        found = "pass"
    elif figure.digits in _numbers(passage.text):
        source = passage.text
        found = "nearby"
    else:
        return "fail", f"{figure.shown} is not in the quote."
    if _hides_a_loss(figure, draft, passage, source):
        return "fail", f"{figure.shown} is in brackets in the filing, which means below zero."
    if found == "nearby":
        return "nearby", f"{figure.shown} is in the passage, but not in the quote."
    return "pass", figure.shown


def _without_repeats(figures: Sequence[Figure]) -> list[Figure]:
    """Leave out figures that only repeat another, as in "$1,234 million (or $1.2 billion)"."""
    return [
        figure
        for figure in figures
        if not any(
            other.scale
            and figure.scale
            and _is_finer(other, figure)
            and _rounds_to(figure, float(other.digits) * SCALES[other.scale])
            for other in figures
        )
    ]


def _is_finer(figure: Figure, other: Figure) -> bool:
    """More digits, or the same digits in a smaller unit."""
    digits, others = len(_only_digits(figure)), len(_only_digits(other))
    return digits > others or (digits == others and SCALES[figure.scale] < SCALES[other.scale])


def _rounds_to(figure: Figure, value: float) -> bool:
    scale = SCALES[figure.scale]
    decimals = len(figure.digits.partition(".")[2])
    return abs(float(figure.digits) * scale - value) <= 0.5 * scale / 10**decimals


def _only_digits(figure: Figure) -> str:
    return figure.digits.replace(".", "")


def _hides_a_loss(figure: Figure, draft: Draft, passage: Passage, source: str) -> bool:
    if figure.negative or NEGATIVE.search(draft.sentence):
        return False
    cells = _cells(figure, draft.quote, passage.table)
    if cells:
        return all("(" in c.text and CAN_BE_NEGATIVE.search(c.row.label) for c in cells)
    same = [f for f in find_figures(source) if f.digits == figure.digits]
    return bool(same) and all(f.negative for f in same) and bool(CAN_BE_NEGATIVE.search(source))


# Unit


def _check_unit(figure: Figure, draft: Draft, passage: Passage) -> Finding:
    if figure.digits not in _numbers(passage.text):
        return "unknown", f"{figure.shown} is not in the passage."
    cells = _cells(figure, draft.quote, passage.table)
    if cells:
        return _best(_cell_unit(figure, c, passage.table) for c in cells)
    if "not readable" in passage.section:
        return "unknown", "The tables in this report can't be read, so the unit is not confirmed."
    return _text_unit(figure, _around(figure, draft.quote, passage.text))


def _cell_unit(figure: Figure, cell: Cell, table: Table) -> Finding:
    if "%" in cell.text or figure.percent:
        if figure.scale or not figure.percent or "%" not in cell.text:
            return "fail", f"The table shows {cell.text}."
        return "pass", "Percent"
    if _is_per_share(cell, table):
        if figure.scale:
            return "fail", f"{cell.text} is an amount per share."
        return "pass", "Amount per share"
    if table.unit is None:
        return "unknown", "The table does not say which unit it uses."
    if re.search(r"\bshares\b", cell.row.label, re.I):
        return "unknown", "Numbers of shares can use a different unit from the rest of the table."
    if figure.scale and f"{figure.scale}s" == table.unit:
        return "pass", f"The table is in {table.unit}"
    if figure.scale or figure.money:
        return "fail", f"The table is in {table.unit}."
    return "unknown", f"The table is in {table.unit}, and the answer names no unit."


def _is_per_share(cell: Cell, table: Table) -> bool:
    """The row says so, or it has cents in a table of whole numbers ("Diluted  $11.14")."""
    if PER_SHARE.search(cell.row.label):
        return True
    values = [v for row in table.rows for v in row.values if re.search(r"\d", v)]
    whole = [v for v in values if "." not in v]
    return bool(re.search(r"\.\d\d\D*$", cell.text)) and len(whole) >= len(values) / 2


def _text_unit(figure: Figure, text: str) -> Finding:
    in_text = find_figures(text)
    answers = []
    for number, found in enumerate(in_text):
        if found.digits != figure.digits:
            continue
        scale = found.scale
        following = in_text[number + 1] if number + 1 < len(in_text) else None
        if (
            scale is None
            and following
            and re.fullmatch(r"\s*(?:,|and|or|to|,\s*and)\s*", text[found.end : following.start])
        ):
            scale = following.scale  # "$1.2 and $3.4 billion"
        if (figure.scale, figure.percent) == (scale, found.percent):
            answers.append(("pass", scale or ("Percent" if found.percent else "As written")))
        elif scale is None and TABLE_ROW.search(text):
            answers.append(("unknown", "The table does not say which unit it uses."))
        else:
            answers.append(("fail", f"The filing says {found.shown}."))
    return _best(answers) if answers else ("unknown", "The unit is not clear.")


# Year


def _check_years(
    figures: Sequence[Figure], draft: Draft, passage: Passage, scope: Scope
) -> Finding:
    if not figures:
        return "pass", f"From the fiscal {scope.fiscal_year} report"
    claimed = years_of(figures, draft.sentence)
    named = [year for year in claimed if year]
    if named and not set(named) & set(scope.years):
        return "fail", f"The answer is about {named[0]}, not {_list(scope.years)}."
    findings = []
    for figure, year in zip(figures, claimed, strict=True):
        wanted = (year,) if year else scope.years
        findings.append(_check_year(figure, wanted, draft, passage, scope))
    return _worst(findings, "")


def _check_year(
    figure: Figure, wanted: tuple[int, ...], draft: Draft, passage: Passage, scope: Scope
) -> Finding:
    if figure.digits not in _numbers(passage.text):
        return "unknown", f"{figure.shown} is not in the passage."
    cells = _cells(figure, draft.quote, passage.table)
    if cells:
        return _best(_cell_year(c, wanted, passage.table) for c in cells)

    text = _around(figure, draft.quote, passage.text)
    in_text = find_figures(text)
    years = years_of(in_text, text)
    found = [y for f, y in zip(in_text, years, strict=True) if f.digits == figure.digits and y]
    if found:
        if set(found) & set(wanted):
            return "pass", f"Fiscal {next(y for y in found if y in wanted)}"
        return "fail", f"The filing gives {figure.shown} for {found[0]}."
    clear = not RESPECTIVELY.search(text) and "not readable" not in passage.section
    if scope.fiscal_year in wanted and clear:
        return "pass", f"From the fiscal {scope.fiscal_year} report"
    return "unknown", f"The filing does not say that {figure.shown} is for {_list(wanted)}."


def _cell_year(cell: Cell, wanted: tuple[int, ...], table: Table) -> Finding:
    if len(cell.row.values) != len(table.years) or table.years[cell.column] is None:
        return "unknown", f"The table does not make clear which year {cell.text} is for."
    year = table.years[cell.column]
    if year in wanted:
        return "pass", f"Fiscal {year}"
    return "fail", f"{cell.text} is in the column for {year}, not {_list(wanted)}."


def years_of(figures: Sequence[Figure], text: str) -> list[int | None]:
    """The year each figure belongs to, going by the words around it. None if it isn't said."""
    plain = DATE.sub(lambda m: " " * len(m[0]), text)
    years = [
        (m.start(), int(m[0]))
        for m in YEAR.finditer(plain)
        if not COMPARED_WITH.search(plain[: m.start()])
        or any(f.end <= m.start() and _joined(plain[f.end : m.start()]) for f in figures)
    ]
    if RESPECTIVELY.search(text):
        return _years_in_order(figures, text)

    result: list[int | None] = []
    for number, figure in enumerate(figures):
        before = figures[number - 1].end if number else 0
        after = figures[number + 1].start if number + 1 < len(figures) else len(text)
        following = [y for at, y in years if figure.end <= at < after]
        preceding = [y for at, y in years if before <= at < figure.start]
        result.append(following[0] if following else preceding[-1] if preceding else None)
    return result


def _years_in_order(figures: Sequence[Figure], text: str) -> list[int | None]:
    """For "5% and 6% in 2024 and 2023, respectively": 2024, then 2023. All None if unclear."""
    years = list(dict.fromkeys(int(y) for y in YEAR.findall(text)))
    groups: list[int] = []  # "$1 billion or 2%" is one group, for one year
    for number, figure in enumerate(figures):
        between = text[figures[number - 1].end : figure.start] if number else ""
        same = re.fullmatch(r"\W*or\W*", between, re.I)
        groups.append(groups[-1] if same else len(set(groups)))
    if not years or len(set(groups)) % len(years):
        return [None] * len(figures)
    return [years[group % len(years)] for group in groups]


def _joined(words: str) -> bool:
    """Only small words between a figure and a year, as in "5% in fiscal 2023"."""
    return bool(
        re.fullmatch(r"\W*(?:(?:in|for|during|at|the|fiscal|year|end|of)\W+)*", words, re.I)
    )


# Helpers


def _cells(figure: Figure, quote: str, table: Table | None) -> list[Cell]:
    """The cells that hold a figure. Cells in the quoted row win over the same figure elsewhere."""
    cells = [
        Cell(text=value, row=row, column=column)
        for row in (table.rows if table else ())
        for column, value in enumerate(row.values)
        if _digits(value) == figure.digits
    ]
    quoted = [c for c in cells if _is_quoted(c.row, quote)]
    return quoted or cells


def _is_quoted(row: TableRow, quote: str) -> bool:
    whole = " ".join([row.label, *row.values])
    return _contains(quote, whole) or _contains(whole, quote)


def _around(figure: Figure, quote: str, text: str) -> str:
    """The sentence that holds the figure, from the quote if it is there."""
    for source in (quote, text):
        for sentence in _sentences(source):
            if figure.digits in _numbers(sentence):
                return sentence
    return text


def _sentences(text: str) -> list[str]:
    """Sentences and table rows."""
    return re.split(r"(?<=[.!?])\s+(?=[A-Z])|\n", text)


def _tokens(text: str) -> list[str]:
    """Words, whole numbers and signs. Spaces, table bars and quote marks are left out."""
    text = re.sub(r"[|\"'“”‘’`]", " ", text).replace("−", "-").replace("–", "-")
    text = text.replace("—", "-").casefold()
    return re.findall(r"\d[\d,.]*\d|\d|[^\W\d_]+|[^\w\s]", text)


def _contains(text: str, quote: str) -> bool:
    wanted = _tokens(quote)
    while wanted and wanted[-1] in ".,;:":
        wanted.pop()
    if not any(re.search(r"\w", token) for token in wanted):
        return False
    inside = _tokens(text)
    size = len(wanted)
    return any(inside[i : i + size] == wanted for i in range(len(inside) - size + 1))


def _numbers(text: str) -> set[str]:
    return {_digits(n) for n in NUMBER.findall(text)}


def _digits(text: str) -> str:
    return re.sub(r"[^\d.]", "", text).strip(".")


def _worst(findings: Sequence[Finding], if_none: str) -> Finding:
    if not findings:
        return "pass", if_none
    return max(findings, key=lambda f: SEVERITY[f[0]])


def _best(findings: Iterable[Finding]) -> Finding:
    """The same figure can be in several cells. One that fits is enough."""
    return min(findings, key=lambda f: SEVERITY[f[0]])


def _list(years: Sequence[int]) -> str:
    return " or ".join(map(str, years))
