"""Makes questions about figures from the SEC's own numbers, so nobody has to mark them.

    uv run python -m evals.figures

The numbers are only used here, to test the app. The app itself never sees them.
"""

import json
import re
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path

from evals.grade import QUESTIONS, Question
from filingproof.ingest.filings import load_reports
from filingproof.models import Report

FIRST_FIVE = ["AAPL", "WMT", "IBM", "COP", "FDX"]
MEASURES = [
    ("What was {company}'s total revenue in fiscal {year}?",
     ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax"]),
    ("What was {company}'s net income or loss in fiscal {year}, without noncontrolling interests?",
     ["NetIncomeLoss"]),
    ("What were {company}'s total assets at the end of fiscal {year}?", ["Assets"]),
    ("What was {company}'s operating income in fiscal {year}?", ["OperatingIncomeLoss"]),
    ("What was {company}'s total cost of sales in fiscal {year}?",
     ["CostOfRevenue", "CostOfGoodsAndServicesSold"]),
    ("How much cash and cash equivalents did {company} have at the end of fiscal {year}?",
     ["CashAndCashEquivalentsAtCarryingValue"]),
    ("What was {company}'s shareholders' equity at the end of fiscal {year}, "
     "without noncontrolling interests?", ["StockholdersEquity"]),
    ("How much cash did {company}'s operating activities provide in fiscal {year}?",
     ["NetCashProvidedByUsedInOperatingActivities"]),
    ("What was {company}'s income tax expense or benefit in fiscal {year}?",
     ["IncomeTaxExpenseBenefit"]),
    ("What were {company}'s diluted earnings per share in fiscal {year}?",
     ["EarningsPerShareDiluted"]),
]  # fmt: skip
# Questions with no single right row. IBM's "Cost of sales" is only the products part of its cost.
# ConocoPhillips tags the oil and gas it buys to resell as its cost of sales. Its revenue tag means
# "total revenues and other income" in 2020 and 2021, but sales alone from 2022.
LEFT_OUT = {
    ("IBM", "CostOfRevenue"),
    ("IBM", "CostOfGoodsAndServicesSold"),
    ("COP", "CostOfGoodsAndServicesSold"),
    ("COP", "Revenues"),
    ("COP", "RevenueFromContractWithCustomerExcludingAssessedTax"),
}


def main() -> None:
    questions: list[Question] = []
    for report in load_reports(Path("data"), FIRST_FIVE):
        path = Path("data/eval_only") / f"{report.ticker}_facts.json"
        facts = json.loads(path.read_text())["facts"]["us-gaap"]
        questions += make_questions(report, facts, first_id=len(questions) + 1)
    path = QUESTIONS / "figures.json"
    path.write_text(json.dumps([q.model_dump() for q in questions], indent=1) + "\n")
    print(f"{len(questions)} questions saved in {path}")


def make_questions(report: Report, facts: Mapping, first_id: int) -> list[Question]:
    questions = []
    for wording, tags in MEASURES:
        value = annual_value(facts, [t for t in tags if (report.ticker, t) not in LEFT_OUT], report)
        if value is None:  # not every company reports every measure
            continue
        shown = f"{abs(value) / 1e6:,.0f}" if abs(value) > 1000 else f"{abs(value):.2f}"
        questions.append(
            Question(
                id=first_id + len(questions),
                ticker=report.ticker,
                fiscal_year=report.fiscal_year,
                question=wording.format(company=report.company, year=report.fiscal_year),
                answerable=True,
                expected_pattern=rf"(?<![\d,.]){re.escape(shown)}(?![\d,])",
                expected_value=value,
            )
        )
    return questions


def annual_value(
    facts: Mapping, tags: Sequence[str], report: Report, told_in: Report | None = None
) -> float | None:
    """The report's full-year or year-end value, from the first tag it uses.

    `told_in` is a later report that shows the same year again, perhaps restated.
    """
    source = told_in or report
    for tag in tags:
        for entries in facts.get(tag, {}).get("units", {}).values():
            for entry in entries:
                if entry["accn"] == source.accession and _covers_the_year(entry, report):
                    return entry["val"]
    return None


def _covers_the_year(entry: Mapping, report: Report) -> bool:
    end = date.fromisoformat(entry["end"])
    if end != report.period_end:
        return False
    if "start" not in entry:  # a balance on one day
        return True
    return 350 <= (end - date.fromisoformat(entry["start"])).days <= 380


if __name__ == "__main__":
    main()
