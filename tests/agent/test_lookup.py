import re
from datetime import date

import pytest

from filingproof.agent.lookup import Lookup, OutOfReadings
from filingproof.answer.pipeline import Engine
from filingproof.config import Settings
from filingproof.ingest.tables import read_table
from tests.fakes import empty_store, passage
from tests.tables import report


class RowWriter:
    """Answers from the revenue row, for the year in the question."""

    def __init__(self):
        self.asked = []

    def write(self, question, passages, correction=None):
        self.asked.append((question, passages[0].report_id))
        row = next((r for r in passages[0].text.splitlines() if r.startswith("Total")), None)
        if row is None:
            return "NOT FOUND"
        year = re.search(r"fiscal (\d{4})", question)
        years = passages[0].text.splitlines()[1].split("  ")
        if year and year[1] not in years:
            return "NOT FOUND"
        column = years.index(year[1]) if year else 0
        amount = row.replace("$  ", "").split("  ")[1 + column]
        return f"ANSWER: It was ${amount} million.\nPASSAGE: 1\nQUOTE: {row}"


def ibm(year):
    return report("IBM", "IBM", year, date(year, 12, 31))


def row_for(year, *amounts):
    heading = "  ".join(str(year - n) for n in range(len(amounts)))
    return f"{heading}\nTotal revenue  $  " + "  $  ".join(amounts)


REPORTS = {
    2020: row_for(2020, "73,620", "77,147", "79,591"),
    2021: row_for(2021, "57,350", "55,179", "57,714"),
    2022: row_for(2022, "60,530", "57,350", "55,179"),
    2023: row_for(2023, "61,860", "60,530", "57,350"),
    2024: row_for(2024, "62,753", "61,860", "60,530"),
    2025: row_for(2025, "67,535", "62,753", "61,860"),
}


def lookup(reports=REPORTS, **more):
    store = empty_store()
    for year, text in reports.items():
        about = ibm(year)
        above = "(in millions):"
        table = read_table(text, above, about) if "$" in text else None
        store.save(about, [passage(1, f"{above}\n{text}", about, table)])
    writer = RowWriter()
    engine = Engine(store=store, rank=lambda q, texts: [0.0] * len(texts), writer=writer)
    return Lookup(engine, Settings(), **more), writer


def amounts(found):
    return {f.year: round(f.amount / 1e6) for f in found.figures}


def texts(found):
    return [missing.text for missing in found.missing]


def test_one_year_comes_from_its_own_report():
    look, writer = lookup()
    found = look.figures("IBM", "total revenue", [2024])
    assert amounts(found) == {2024: 62_753}
    assert writer.asked == [("What was IBM's total revenue in fiscal 2024?", "IBM-2024")]
    assert (found.missing, found.restated) == ([], [])


def test_years_side_by_side_come_from_the_newest_report():
    look, writer = lookup()
    found = look.figures("IBM", "total revenue", [2020, 2021])
    assert amounts(found) == {2021: 57_350, 2020: 55_179}  # 2020 as restated, not 73,620
    assert len(writer.asked) == 1


def test_five_years_take_two_readings_with_one_year_in_common():
    look, writer = lookup()
    found = look.figures("IBM", "total revenue", [2021, 2022, 2023, 2024, 2025])
    assert list(amounts(found)) == [2025, 2024, 2023, 2022, 2021]
    assert [asked[1] for asked in writer.asked] == ["IBM-2025", "IBM-2023"]
    assert {f.basis for f in found.figures} == {0}


def test_a_restated_year_splits_the_figures():
    look, _ = lookup({y: REPORTS[y] for y in (2020, 2021, 2022)})
    found = look.figures("IBM", "total revenue", [2019, 2022])
    assert amounts(found) == {2022: 60_530, 2019: 77_147}
    assert [f.basis for f in found.figures] == [0, 1]
    [restated] = found.restated
    assert (restated.year, restated.newer.shown, restated.older.shown) == (
        2020,
        "$55,179 million",
        "$73,620 million",
    )


def test_a_year_before_the_first_report_comes_from_the_next_one():
    look, writer = lookup({y: REPORTS[y] for y in (2020, 2021)})
    assert amounts(look.figures("IBM", "total revenue", [2019])) == {2019: 77_147}
    assert writer.asked[0][1] == "IBM-2020"


def test_a_year_no_report_covers_is_missing():
    look, writer = lookup()
    found = look.figures("IBM", "total revenue", [2015, 2030, 2024])
    assert amounts(found) == {2024: 62_753}
    assert texts(found) == [
        "IBM has no report that covers fiscal 2030.",
        "IBM has no report that covers fiscal 2015.",
    ]
    assert len(writer.asked) == 1


def test_a_company_without_reports_is_missing():
    look, writer = lookup()
    found = look.figures("NVDA", "total revenue", [2024])
    assert (found.figures, texts(found)) == ([], ["There is no Nvidia report to read yet."])
    assert writer.asked == []


def test_a_report_without_the_answer_is_missing_but_the_others_are_kept():
    look, _ = lookup({2025: REPORTS[2025], 2022: "Nothing here.", 2021: REPORTS[2021]})
    found = look.figures("IBM", "total revenue", [2025, 2022, 2021])
    assert amounts(found) == {2025: 67_535, 2021: 57_350}
    assert texts(found) == ["IBM's fiscal 2022 report gave no clear amount for total revenue."]
    assert found.not_linked == [(2023, 2021)]


def test_the_same_reading_is_not_done_twice():
    look, writer = lookup()
    first = look.figures("IBM", "total revenue", [2024])
    again = look.figures("IBM", "Total Revenue", [2024])
    assert (len(writer.asked), len(look.readings)) == (1, 1)
    assert first.figures[0].reading == again.figures[0].reading == "R1"


def test_there_is_a_limit_to_the_readings():
    look, _ = lookup(most=1)
    look.figures("IBM", "total revenue", [2024])
    with pytest.raises(OutOfReadings):
        look.figures("IBM", "total revenue", [2021])


def test_a_statement_is_the_checked_sentence():
    look, _ = lookup()
    statement, problem = look.statement("IBM", 2024, "What was total revenue?")
    assert (statement.text, statement.year, problem) == ("It was $62,753 million.", 2024, None)
    assert look.readings[statement.reading].answer.quote.startswith("Total revenue")
    assert look.statement("IBM", 2012, "Why?") == (
        None,
        "There is no IBM report for fiscal 2012. Choose a year from 2020 to 2025.",
    )


def test_an_unclear_answer_is_asked_for_once_more_as_the_consolidated_figure():
    look, writer = lookup()
    plain = writer.write

    def write(question, passages, correction=None):
        reply = plain(question, passages, correction)
        return reply if "consolidated" in question else "NOT FOUND"

    writer.write = write
    found = look.figures("IBM", "total revenue", [2024])
    assert (amounts(found), found.missing) == ({2024: 62_753}, [])
    assert [asked[0] for asked in writer.asked] == [
        "What was IBM's total revenue in fiscal 2024?",
        "What was IBM's consolidated total revenue in fiscal 2024?",
    ]


def test_a_year_missing_from_the_row_is_asked_of_the_same_report_first():
    """Walmart split its shares, so $4.27 in one report became $1.42 in the next."""
    says = {
        2023: "Total revenue was $427 million in 2023.",
        2024: "Total revenue was $191 million in 2024 and $142 million in 2023.",
    }
    look, writer = lookup(says)

    def write(question, passages, correction=None):
        text = passages[0].text.splitlines()[1]
        writer.asked.append(passages[0].report_id)
        year = re.search(r"fiscal (\d{4})", question)[1]
        amount = re.search(rf"\$(\d+) million in {year}", text)[1]
        return f"ANSWER: It was ${amount} million.\nPASSAGE: 1\nQUOTE: {text}"

    writer.write = write
    found = look.figures("IBM", "total revenue", [2023, 2024])
    assert amounts(found) == {2024: 191, 2023: 142}
    assert {f.basis for f in found.figures} == {0}
    assert set(writer.asked) == {"IBM-2024"}


def test_years_from_separate_reports_are_not_counted_alike():
    look, _ = lookup({2023: "2023\nTotal revenue  $  427", 2024: "2024\nTotal revenue  $  191"})
    found = look.figures("IBM", "total revenue", [2023, 2024])
    assert amounts(found) == {2024: 191, 2023: 427}
    assert [f.basis for f in found.figures] == [0, 1]
    assert found.not_linked == [(2024, 2023)]
