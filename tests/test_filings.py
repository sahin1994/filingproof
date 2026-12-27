import json
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from filingproof.ingest.filings import COMPANIES, FiscalYearError, column_year, load_reports

FIVE = ["AAPL", "WMT", "IBM", "COP", "FDX"]


def write_filings(folder, reports, ticker="AAPL"):
    """Make a small data folder. Each report is (period end, fiscal year tag or None)."""
    manifest = []
    for period, year in reports:
        path = folder / f"{ticker}-{period}.htm"
        tag = f'<ix:nonNumeric contextRef="c" name="dei:DocumentFiscalYearFocus">{year}'
        path.write_text(f"<html>{tag}</ix:nonNumeric></html>" if year else "<html></html>")
        manifest.append(
            dict(ticker=ticker, form="10-K", filed="2026-03-01", period=period, accession=period)
            | dict(url=f"https://www.sec.gov/{period}", path=f"data/{path.name}")
        )
    (folder / "manifest.json").write_text(json.dumps(manifest))
    return manifest


def test_fiscal_year_comes_from_the_sec_tag(tmp_path):
    write_filings(tmp_path, [("2026-01-31", 2025)], "WMT")
    [report] = load_reports(tmp_path)
    assert (report.id, report.company) == ("WMT-2025", "Walmart")


def test_year_that_breaks_the_sequence_is_an_error(tmp_path):
    write_filings(tmp_path, [("2021-09-25", 2021), ("2022-09-24", 2021), ("2023-09-30", 2023)])
    with pytest.raises(FiscalYearError, match="AAPL.*2022-09-24"):
        load_reports(tmp_path)


def test_missing_tag_is_an_error(tmp_path):
    write_filings(tmp_path, [("2022-09-24", None)])
    with pytest.raises(FiscalYearError, match="AAPL 2022-09-24"):
        load_reports(tmp_path)


def test_a_gap_in_the_downloaded_years_is_fine(tmp_path):
    write_filings(tmp_path, [("2021-09-25", 2021), ("2023-09-30", 2023)])
    assert [r.fiscal_year for r in load_reports(tmp_path)] == [2021, 2023]


def test_a_correction_wins_over_the_tag(tmp_path):
    write_filings(tmp_path, [("2024-09-28", 2023)])
    [report] = load_reports(tmp_path, corrections={"AAPL 2024-09-28": 2024})
    assert report.fiscal_year == 2024


def test_exhibits_join_their_report_and_other_forms_are_left_out(tmp_path):
    manifest = write_filings(tmp_path, [("2025-12-31", 2025)], "IBM")
    (tmp_path / "ex.htm").write_text("<html></html>")
    manifest.insert(0, manifest[0] | {"part": "EX-13", "path": "data/ex.htm", "url": "exhibit"})
    manifest.append(manifest[1] | {"form": "10-Q", "accession": "other"})
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    [report] = load_reports(tmp_path)
    assert [p.name for p in report.paths] == ["IBM-2025-12-31.htm", "ex.htm"]
    assert report.url == "https://www.sec.gov/2025-12-31"


def test_column_year():
    target = dict(report_end=date(2026, 1, 31), report_year=2025)
    assert column_year(date(2026, 1, 31), **target) == 2025
    assert column_year(date(2025, 2, 1), **target) == 2024
    # a year ending just after New Year belongs to the year before
    end = date(2023, 1, 1)
    assert column_year(end, report_end=date(2023, 12, 31), report_year=2023) == 2022


def test_all_100_companies_have_a_name():
    assert len(COMPANIES) == 100


@pytest.mark.data
def test_first_five_companies_have_six_reports_each():
    assert Counter(r.ticker for r in load_reports(Path("data"), FIVE)) == dict.fromkeys(FIVE, 6)


@pytest.mark.data
def test_every_company_has_a_report_for_each_year():
    reports = load_reports(Path("data"))
    assert (len(reports), len({r.id for r in reports})) == (600, 600)
