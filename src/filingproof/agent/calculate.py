"""Works with figures, and writes the sentence that says what came out.

The model only chooses the operation and the figures. What would mislead is refused, with a reason
the model can act on.
"""

import re
from collections.abc import Callable, Sequence
from typing import Literal

from filingproof.agent.figures import Figure, Kind, show
from filingproof.agent.lookup import possessive
from filingproof.models import Frozen

Operation = Literal[
    "difference", "percent_change", "share", "times", "total", "average", "highest", "lowest"
]
IN_PAIRS = {"difference", "percent_change", "share", "times"}
# Counted at one date, so two years of it can't be added up.
AT_ONE_DATE = re.compile(
    r"\b(?:assets|liabilities|equity|debt|cash and cash equivalents|inventor(?:y|ies)|receivables?"
    r"|payables?|goodwill|outstanding|employees|stores|backlog)\b",
    re.I,
)


class Refused(ValueError):
    """Why something can't be calculated, in words for the model and the reader."""


class Result(Frozen):
    id: str = ""
    operation: Operation
    figures: tuple[Figure, ...]  # in the order they were used; the winner first in a ranking
    amount: float
    shown: str
    sentence: str
    formula: str | None
    figure: Figure | None = None  # a margin or a growth rate can be compared again


def calculate(operation: str, figures: Sequence[Figure]) -> Result:
    if operation not in OPERATIONS:
        raise Refused(f"There is no such operation. Use {', '.join(OPERATIONS)}.")
    _refuse_doubtful(figures)
    if operation in IN_PAIRS:
        if len(figures) != 2:
            raise Refused(f"{operation} needs two figures.")
        if _which(figures[0]) == _which(figures[1]):
            raise Refused("These are the same figure.")
    else:
        figures = list({_which(f): f for f in figures}.values())
        if len(figures) < 2:
            raise Refused(f"{operation} needs at least two different figures.")
    return OPERATIONS[operation](figures)


# Two figures


def _difference(figures: Sequence[Figure]) -> Result:
    a, b = figures
    _same_kind(figures)
    if _over_time(a, b):
        old, new = sorted(figures, key=lambda f: f.year)
        if new.amount == old.amount:
            return _result("difference", (new, old), 0, _gap(0, figures), _stayed(old, new), "−")
        _refuse_too_close(old, new)
        amount = new.amount - old.amount
        gap = _gap(abs(amount), figures)
        if min(old.amount, new.amount) < 0:
            change = f"went from {old.shown} {_when(old)} to {new.shown} {_when(new)}"
            sentence = f"{_named(new)} {change}, a change of {_gap(amount, figures)}."
        else:
            verb = "rose" if amount > 0 else "fell"
            sentence = (
                f"{_named(new)} {verb} by {gap}, from {old.shown} {_when(old)} "
                f"to {new.shown} {_when(new)}."
            )
        return _result("difference", (new, old), amount, _gap(amount, figures), sentence, "−")
    larger, smaller = _larger_first(figures)
    _comparable(larger, smaller)
    _refuse_too_close(larger, smaller)
    amount = larger.amount - smaller.amount
    gap = _gap(amount, figures)
    if amount == 0:
        sentence = f"{_said(larger)}, the same as {_other(larger, smaller)}."
    else:
        sentence = f"{_said(larger)}, {gap} more than {_other(larger, smaller)}."
    return _result("difference", (larger, smaller), amount, gap, sentence, "−")


def _percent_change(figures: Sequence[Figure]) -> Result:
    if not _over_time(*figures):
        raise Refused(
            "percent_change needs one measure of one company in two years. "
            "To compare companies, use difference or times."
        )
    _same_kind(figures)
    old, new = sorted(figures, key=lambda f: f.year)
    if new.kind == "percent":
        raise Refused("These are percentages already. Use difference.")
    if old.amount <= 0 or new.amount < 0:
        raise Refused("A percent change from zero or a loss would mislead. Use difference.")
    amount = (new.amount / old.amount - 1) * 100
    step = _percent_step(new, old)
    if amount == 0:
        sentence = _stayed(old, new)
    elif step > 1 or step * 5 > abs(amount) * 10:
        raise Refused(
            "The change is too small, or the amounts too rounded, for a percentage. Use difference."
        )
    else:
        verb = "rose" if amount > 0 else "fell"
        sentence = (
            f"{_named(new)} {verb} {show(abs(amount), step, 'percent')}, from {old.shown} "
            f"{_when(old)} to {new.shown} {_when(new)}."
        )
    growth = _made(new, f"growth in {new.measure}", amount, step, since=old.year)
    formula = f"{new.shown} ÷ {old.shown} − 1 = {show(amount, step, 'percent')}"
    return Result(
        operation="percent_change",
        figures=(new, old),
        amount=amount,
        shown=show(amount, step, "percent"),
        sentence=sentence,
        formula=formula,
        figure=growth,
    )


def _share(figures: Sequence[Figure]) -> Result:
    part, whole = figures
    if (part.ticker, part.year, part.since) != (whole.ticker, whole.year, whole.since):
        raise Refused("share needs two measures of one company and one year. Or use times.")
    _same_kind(figures)
    if whole.amount <= 0:
        raise Refused(f"{whole.measure} is zero or below, so a share of it would mislead.")
    amount = part.amount / whole.amount * 100
    step = _percent_step(part, whole)
    if step > 1:
        raise Refused("These are too rounded to give a share.")
    shown = show(amount, step, "percent")
    sentence = (
        f"{_named(part)} {_was(part.measure)} {shown} of its {whole.measure} {_when(part)}: "
        f"{part.shown} of {whole.shown}."
    )
    margin = _made(part, f"{part.measure} as a share of {whole.measure}", amount, step)
    result = _result("share", (part, whole), amount, shown, sentence, "÷")
    return result.model_copy(update={"figure": margin})


def _times(figures: Sequence[Figure]) -> Result:
    a, b = figures
    if {a.kind, b.kind} == {"money", "count"}:
        return _for_each(figures)
    _same_kind(figures)
    if _over_time(a, b):
        first, second = sorted(figures, key=lambda f: -f.year)
    else:
        first, second = _larger_first(figures)
        _comparable(first, second)
    if second.amount <= 0 or first.amount < 0:
        raise Refused("One of these is zero or a loss, so it can't be divided. Use difference.")
    _refuse_too_close(first, second)
    amount = first.amount / second.amount
    shown = f"{amount:,.{1 if amount >= 2 else 2}f} times"
    sentence = f"{_said(first)}, {shown} {_other(first, second)}."
    return _result("times", (first, second), amount, shown, sentence, "÷")


def _for_each(figures: Sequence[Figure]) -> Result:
    money, count = sorted(figures, key=lambda f: f.kind, reverse=True)
    if (money.ticker, money.year) != (count.ticker, count.year):
        raise Refused("Money for each one needs one company and one year.")
    if count.amount <= 0:
        raise Refused("There are none to divide by.")
    amount = money.amount / count.amount
    shown = show(amount, 1 if amount >= 100 else 0.01, "money")
    sentence = (
        f"{_said(money)} and its {count.measure} {_was(count.measure)} {count.shown}. "
        f"That is {shown} for each one."
    )
    return _result("times", (money, count), amount, shown, sentence, "÷")


# Two or more figures


def _total(figures: Sequence[Figure]) -> Result:
    return _added("total", figures, sum(f.amount for f in figures))


def _average(figures: Sequence[Figure]) -> Result:
    return _added("average", figures, sum(f.amount for f in figures) / len(figures))


def _added(operation: Operation, figures: Sequence[Figure], amount: float) -> Result:
    _same_measure(figures)
    if figures[0].kind == "percent":
        raise Refused(f"A {operation} of percentages would mislead.")
    one_company = len({f.ticker for f in figures}) == 1
    if figures[0].kind == "per_share" and not one_company:
        raise Refused(f"A {operation} of amounts per share of different companies means nothing.")
    if operation == "total" and one_company and AT_ONE_DATE.search(figures[0].measure):
        raise Refused(f"{figures[0].measure} is counted at one date, so years can't be added up.")
    figures = sorted(figures, key=lambda f: (f.year, f.company))
    first = figures[0]
    shown = show(amount, max(f.step for f in figures), first.kind)
    if one_company:
        subject = _named(first)
        when = f"over fiscal {_list([str(f.year) for f in figures])}"
    elif len({(f.year, f.since) for f in figures}) == 1:
        subject = f"The {first.measure} of {_list([f.company for f in figures])}"
        when = _when(first)
    else:
        subject = f"The {first.measure} in these {len(figures)} figures"
        when = "together"
    plural = _was(first.measure) == "were"
    verb = "averaged" if operation == "average" else f"add{'' if plural else 's'} up to"
    signs = " + ".join(f.shown for f in figures)
    formula = f"({signs}) ÷ {len(figures)}" if operation == "average" else signs
    return Result(
        operation=operation,
        figures=tuple(figures),
        amount=amount,
        shown=shown,
        sentence=f"{subject} {verb} {shown} {when}.",
        formula=f"{formula} = {shown}",
    )


def _highest(figures: Sequence[Figure]) -> Result:
    return _ranked("highest", sorted(figures, key=lambda f: -f.amount))


def _lowest(figures: Sequence[Figure]) -> Result:
    return _ranked("lowest", sorted(figures, key=lambda f: f.amount))


def _ranked(word: Operation, figures: Sequence[Figure]) -> Result:
    _same_measure(figures)
    first, second = figures[:2]
    companies = len({f.ticker for f in figures}) > 1
    years = len({(f.year, f.since) for f in figures}) > 1

    def name(f: Figure) -> str:
        if companies and years:
            return f"{f.company} {_when(f)}"
        return f.company if companies else _when(f).removeprefix("in ")

    tied = [f for f in figures if f.amount == first.amount]
    close = [f for f in figures if f == first or _too_close(f, first)]
    measure = first.measure
    if len(close) > 1:
        whose = "" if companies else f" for {first.company}"
        when = "" if years else f" {_when(first)}"
        names = _list([name(f) for f in close])
        names = names[0].upper() + names[1:]
        if close == tied:
            sentence = f"{names} tie for the {word} {measure}{whose}{when}, with {first.shown}."
        else:
            sentence = (
                f"{names} are too close to say which had the {word} {measure}{whose}{when}, once "
                f"rounding is allowed for: {_list([f.shown for f in close])}."
            )
    elif companies:
        what = "figures" if years else "companies"
        had = f"had the {word} {measure}"
        sentence = (
            f"Of the {len(figures)} {what} compared, {first.company} {had} {_when(first)}: "
            f"{first.shown}. Next was {name(second)}, with {second.shown}."
        )
    else:
        sentence = (
            f"Of the {len(figures)} years compared, {_named(first)} {_was(measure)} {word} "
            f"{_when(first)}, at {first.shown}. Next was {name(second)}, with {second.shown}."
        )
    return Result(
        operation=word,
        figures=tuple(figures),
        amount=first.amount,
        shown=first.shown,
        sentence=sentence,
        formula=None,
    )


OPERATIONS: dict[str, Callable[[Sequence[Figure]], Result]] = {
    "difference": _difference,
    "percent_change": _percent_change,
    "share": _share,
    "times": _times,
    "total": _total,
    "average": _average,
    "highest": _highest,
    "lowest": _lowest,
}


# What may be put together


def _refuse_doubtful(figures: Sequence[Figure]) -> None:
    for f in figures:
        if f.doubt:
            raise Refused(
                f"{_named(f)} for fiscal {f.year} is not confirmed: {f.doubt} "
                "Look it up in other words, or leave it out."
            )
    basis: dict[tuple[str, str], int] = {}
    for f in figures:
        if basis.setdefault((f.ticker, f.measure), f.basis) != f.basis:
            raise Refused(
                f"These years of {_named(f)} can't be compared. They come from separate reports, "
                "and the figure was restated in between, or may have been."
            )


def _too_close(a: Figure, b: Figure) -> bool:
    """Rounding could hide which one is larger."""
    return a == b or abs(a.amount - b.amount) < (a.step + b.step) / 2 * (1 - 1e-9)


def _refuse_too_close(a: Figure, b: Figure) -> None:
    if a.amount != b.amount and _too_close(a, b):
        raise Refused(
            f"{a.shown} and {b.shown} are the same once rounding is allowed for, so the "
            "difference between them is not known."
        )


def _percent_step(a: Figure, b: Figure) -> float:
    """How precisely a ÷ b is known, in percent. Rounding can move both."""
    ratio = abs(a.amount / b.amount)
    off = 100 * (a.step / 2 + ratio * b.step / 2) / abs(b.amount)
    return 0.1 if off <= 0.5 else 1 if off <= 5 else 10


def _same_kind(figures: Sequence[Figure]) -> None:
    if len({f.kind for f in figures}) > 1:
        kinds = _list(sorted({KINDS[f.kind] for f in figures}))
        raise Refused(f"These are {kinds}, which can't be mixed.")


def _same_measure(figures: Sequence[Figure]) -> None:
    _same_kind(figures)
    if len({f.measure for f in figures}) > 1:
        raise Refused(
            f"These are different measures: {_list(sorted({f.measure for f in figures}))}. "
            "Use share or times for two measures."
        )


def _comparable(a: Figure, b: Figure) -> None:
    """Two companies with one measure, or two measures of one company and year."""
    if a.ticker == b.ticker:
        if (a.year, a.since) != (b.year, b.since):
            raise Refused("Two measures can only be compared in the same year.")
    else:
        _same_measure((a, b))


def _over_time(a: Figure, b: Figure) -> bool:
    return (a.ticker, a.measure) == (b.ticker, b.measure) and a.since is None and b.since is None


def _larger_first(figures: Sequence[Figure]) -> list[Figure]:
    return sorted(figures, key=lambda f: -f.amount)


def _which(f: Figure) -> tuple:
    return f.ticker, f.measure, f.year, f.since


# Words

KINDS: dict[Kind, str] = {
    "money": "amounts of money",
    "percent": "percentages",
    "per_share": "amounts per share",
    "count": "plain numbers",
}


def _result(
    operation: Operation,
    figures: tuple[Figure, Figure],
    amount: float,
    shown: str,
    sentence: str,
    sign: str,
) -> Result:
    first, second = figures
    return Result(
        operation=operation,
        figures=figures,
        amount=amount,
        shown=shown,
        sentence=sentence,
        formula=f"{first.shown} {sign} {_in_brackets(second.shown)} = {shown}",
    )


def _made(f: Figure, measure: str, amount: float, step: float, since: int | None = None) -> Figure:
    """A percentage worked out from other figures, ready to be compared itself."""
    return f.model_copy(
        update={
            "measure": measure,
            "since": since,
            "amount": amount,
            "step": step,
            "kind": "percent",
            "shown": show(amount, step, "percent"),
            "cell": "",
            "called": None,
            "basis": 0,
        }
    )


def _gap(amount: float, figures: Sequence[Figure]) -> str:
    step, kind = max(f.step for f in figures), figures[0].kind
    if kind == "percent":
        return f"{show(amount, max(step, 0.1), 'percent').removesuffix('%')} percentage points"
    return show(amount, step, kind)


def _stayed(old: Figure, new: Figure) -> str:
    return f"{_named(new)} stayed at {new.shown} from fiscal {old.year} to {new.year}."


def _said(f: Figure) -> str:
    return f"{_named(f)} {_was(f.measure)} {f.shown} {_when(f)}"


def _other(first: Figure, second: Figure) -> str:
    if first.ticker == second.ticker and first.measure == second.measure:
        return f"the {second.shown} of fiscal {second.year}"
    whose = f"its {second.measure}"
    if first.ticker != second.ticker:
        whose = possessive(second.company)
    same_time = (first.year, first.since) == (second.year, second.since)
    when = "" if same_time else f" {_when(second)}"
    return f"{whose}, which {_was(second.measure)} {second.shown}{when}"


def _when(f: Figure) -> str:
    return f"from fiscal {f.since} to fiscal {f.year}" if f.since else f"in fiscal {f.year}"


def _named(f: Figure) -> str:
    return f"{possessive(f.company)} {f.measure}"


def _was(measure: str) -> str:
    """ "Total assets were", but "number of employees was"."""
    head = measure
    for joint in (" of ", " per ", " from ", " in ", " as ", " for ", " to ", " by ", " before "):
        head = head.split(joint)[0]
    head = re.sub(r" (?:paid|outstanding|attributable|used|provided|issued)$", "", head)
    return "were" if head.endswith("s") and not head.endswith("ss") else "was"


def _list(names: Sequence[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _in_brackets(shown: str) -> str:
    return f"({shown})" if shown.startswith("−") else shown


def say(f: Figure) -> str:
    """One figure on its own, as a sentence."""
    return f"{_said(f)}."
