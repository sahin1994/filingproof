import re

import pytest
from lxml import html as lxml_html

from filingproof.ingest.passages import make_passages
from filingproof.ingest.sections import clean_html
from filingproof.models import Section
from tests.filings import reports, sections
from tests.tables import APPLE_2024, APPLE_SEGMENTS

RISKS = Section(name="Risk Factors", text="Prices may fall and demand may weaken. " * 5)


def count(text):
    """A stand-in for the real token counter: about 3 letters or digits to a token."""
    return sum(1 + len(word) // 3 for word in re.findall(r"\w+|[^\w\s]", text))


def make(*texts, name="Financial Statements and Notes"):
    return make_passages(APPLE_2024, [Section(name=name, text=t) for t in texts], count)


def long_table(rows):
    lines = [f"Product {n}  $  {n},100  $  {n},200" for n in range(1, rows + 1)]
    return "Net sales by product (in millions):\n\n2024  2023\n" + "\n".join(lines)


def test_label():
    [passage] = make_passages(APPLE_2024, [RISKS], count)
    assert passage.label.startswith("Apple, annual report for fiscal year 2024, Risk Factors")
    assert passage.url == APPLE_2024.url


def test_table_keeps_the_line_above_it():
    passages = make(f"The table shows sales (in millions):\n\n{APPLE_SEGMENTS}")
    table = next(p for p in passages if p.table)
    assert table.text.startswith("The table shows sales (in millions):\n2024  2023  2022\n")
    assert (table.table.unit, table.table.years) == ("millions", (2024, 2023, 2022))


def test_long_table_repeats_its_year_headings_and_never_splits_a_row():
    pieces = [p for p in make(long_table(120)) if p.table]
    assert len(pieces) > 1
    assert all("2024  2023" in p.text for p in pieces)
    found = [row.label for p in pieces for row in p.table.rows]
    assert found == [f"Product {n}" for n in range(1, 121)]


def test_every_piece_of_a_long_table_keeps_the_unit():
    pieces = [p for p in make(long_table(120)) if p.table]
    assert {(p.table.unit, p.table.years) for p in pieces} == {("millions", (2024, 2023))}


def test_a_piece_that_starts_inside_a_group_repeats_the_group_name():
    rows = "\n".join(f"Phone {n}  {n},100  {n},200" for n in range(1, 121))
    pieces = [p for p in make(f"2024  2023\nGreater China:\n{rows}") if p.table]
    assert len(pieces) > 1
    assert all("Greater China:" in p.text for p in pieces)


def test_label_and_text_fit_in_512_tokens():
    long_row = "2024  2023\n" + "\n".join([f"{'Very long name ' * 200}  1  2", *["Cash  3  4"] * 4])
    for passage in make(long_table(120), long_row, "Sales grew. " * 900, "9,123,456 " * 900):
        assert count(f"{passage.label}\n{passage.text}") <= 510


def test_stacked_years_become_separate_passages():
    second = APPLE_SEGMENTS.replace("2024  2023  2022", "2021  2020  2019")
    tables = [p.table for p in make(f"{APPLE_SEGMENTS}\n{second}") if p.table]
    assert [t.years for t in tables] == [(2024, 2023, 2022), (2021, 2020, 2019)]


def test_report_without_tables_is_marked():
    [passage] = make_passages(APPLE_2024, [RISKS], count)
    assert passage.section == "Risk Factors, tables not readable"
    assert all("not readable" not in p.section for p in make(RISKS.text, APPLE_SEGMENTS))


def test_ids_are_stable_and_unique():
    first, second = make(long_table(120), RISKS.text), make(long_table(120), RISKS.text)
    ids = [p.id for p in first]
    assert ids[:2] == ["AAPL-2024-0001", "AAPL-2024-0002"]
    assert len(set(ids)) == len(ids)
    assert first == second


# Do figures stay with their row name and years?


def plain(text):
    return re.sub(r"[^a-z0-9.]", "", text.lower())


def figures(report):
    """(years, row name, first figure) for every table with two or more years, from the HTML."""
    page = lxml_html.fromstring(clean_html(report.paths[0].read_text(errors="ignore")))
    for table in page.iter("table"):
        years, found = None, []
        for tr in table.iter("tr"):
            cells = [" ".join(c.text_content().split()) for c in tr if c.tag in ("td", "th")]
            cells = [c for c in cells if c and c not in ("$", ")", "%", "—")]
            in_row = list(dict.fromkeys(re.findall(r"\b20\d\d\b", " ".join(cells))))
            if years is None and len(in_row) >= 2:
                years = in_row[:2]
            elif years and len(cells) >= 3 and re.search("[A-Za-z]{3}", cells[0]):
                if re.fullmatch(r"\(?[\d,.]{3,}", cells[1]):
                    found.append((years, plain(cells[0]), plain(cells[1])))
        if len(found) >= 3:
            yield from found


def together(text, years, name, figure):
    for match in re.finditer(re.escape(name), text):
        at = text.find(figure, match.end(), match.end() + 80)
        if at >= 0 and all(year in text[:at] for year in years):
            return True
    return False


@pytest.mark.data
@pytest.mark.parametrize("ticker", ["AAPL", "WMT", "FDX"])
def test_figures_stay_with_their_row_and_year(ticker):
    year = max(reports(ticker))
    report = reports(ticker)[year]
    passages = make_passages(report, sections(ticker, year), count)
    texts = [plain(p.text) for p in passages]
    wanted = list(figures(report))
    assert len(wanted) > 100
    lost = [w for w in wanted if not any(together(t, *w) for t in texts)]
    assert lost == []
