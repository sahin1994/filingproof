"""Chooses between one report, which is fast, and the agent, which can use several. No model."""

import re
from collections.abc import Sequence
from typing import Literal, NamedTuple

from filingproof.models import Report
from filingproof.scope import companies_in, is_a_comparison, years_in

PathName = Literal["one", "agent"]
NEEDS_WORK = re.compile(
    r"\b(?:which (?:company|companies|years?|one)"
    r"|(?:each|every|all) (?:company|companies|years?|of)"
    r"|highest|lowest|rank(?:ed|ing)?|best|worst|average\b.*\bover|trends?|over time"
    r"|(?:last|past) (?:\w+ )?years"
    r"|grow|growing|grew|grown|growth|margins?|ratio"
    r"|(?:what|which) (?:percent|percentage|share|proportion) of|as an? (?:percent\w*|share) of"
    r"|since (?:fiscal )?(?:19|20)\d\d|percent change|how many times)\b",
    re.I,
)
ASKS_WHY = re.compile(r"^\W*(?:why|what (?:caused|drove|lifted|led|explains))\b", re.I)


class Path(NamedTuple):
    name: PathName
    why: str


def choose_path(question: str, reports: Sequence[Report]) -> Path:
    found = companies_in(question)
    if len(found) > 1 and is_a_comparison(question, found):
        return Path("agent", "It compares companies.")
    about = [r for r in reports if r.ticker in found] or list(reports)
    if about:
        newest = max(about, key=lambda r: r.fiscal_year)
        years = [y for y in years_in(question, newest) if y <= newest.fiscal_year]
        if len(years) > 1:
            return Path("agent", "It names several years.")
    if NEEDS_WORK.search(question) and not (ASKS_WHY.search(question) and len(found) == 1):
        return Path("agent", "It asks for a calculation or a ranking.")
    return Path("one", "One report can answer it.")
