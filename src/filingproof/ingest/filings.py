"""Lists the downloaded annual reports and works out each one's fiscal year."""

import json
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from pathlib import Path

from filingproof.models import Report

HERE = Path(__file__).parent
COMPANIES: dict[str, str] = json.loads((HERE / "companies.json").read_text())
# Reports where the company left the tag out or typed the wrong year.
CORRECTIONS: dict[str, int] = json.loads((HERE / "fiscal_year_corrections.json").read_text())

YEAR_TAG = re.compile(
    r'<ix:nonnumeric[^>]*name="dei:DocumentFiscalYearFocus"[^>]*>(.*?)</ix:nonnumeric>', re.I | re.S
)


class FiscalYearError(ValueError):
    """A report whose fiscal year is missing or can't be right."""


def load_reports(
    data_dir: Path,
    tickers: Sequence[str] | None = None,
    corrections: Mapping[str, int] = CORRECTIONS,
) -> list[Report]:
    """Annual reports in the download list, by company and then oldest first."""
    filings = defaultdict(list)
    for entry in json.loads((data_dir / "manifest.json").read_text()):
        if entry["form"] == "10-K" and (tickers is None or entry["ticker"] in tickers):
            filings[entry["ticker"], entry["accession"]].append(entry)

    reports = [_report(data_dir, parts, corrections) for parts in filings.values()]
    reports.sort(key=lambda r: (r.ticker, r.period_end))
    _check_years(reports)
    return reports


def column_year(end: date, report_end: date, report_year: int) -> int:
    """The fiscal year of a table column that is headed with a date.

    Companies number their years differently, so this follows the report's own numbering.
    """
    return _calendar_year(end) + report_year - _calendar_year(report_end)


def _calendar_year(end: date) -> int:
    """Some years end in the first days of January. Count those as the year before."""
    return (end - timedelta(days=10)).year


def _report(data_dir: Path, parts: list[dict], corrections: Mapping[str, int]) -> Report:
    main, *exhibits = sorted(parts, key=lambda p: p.get("part", "main") != "main")
    # The download list writes paths as data/..., wherever the folder really is.
    paths = tuple(data_dir / Path(p["path"]).relative_to("data") for p in [main, *exhibits])
    key = f"{main['ticker']} {main['period']}"
    year = corrections.get(key) or _tagged_year(paths[0])
    if year is None:
        raise FiscalYearError(f"{key} has no fiscal year. Add it to fiscal_year_corrections.json.")
    return Report(
        ticker=main["ticker"],
        company=COMPANIES.get(main["ticker"], main["ticker"]),
        fiscal_year=year,
        period_end=main["period"],
        filed=main["filed"],
        accession=main["accession"],
        url=main["url"],
        paths=paths,
    )


def _tagged_year(path: Path) -> int | None:
    found = YEAR_TAG.search(path.read_text(errors="ignore"))
    text = re.sub(r"<[^>]+>", "", found[1]).strip() if found else ""
    return int(text) if text.isdigit() else None


def _check_years(reports: Sequence[Report]) -> None:
    """Fiscal years must move forward in step with the dates the years end on."""
    for before, after in zip(reports, reports[1:], strict=False):
        if before.ticker != after.ticker:
            continue
        expected = column_year(after.period_end, before.period_end, before.fiscal_year)
        if after.fiscal_year != expected:
            raise FiscalYearError(
                f"{after.ticker} {after.period_end} says fiscal {after.fiscal_year}, but the "
                f"report before it points to {expected}. Check fiscal_year_corrections.json."
            )
