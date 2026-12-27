"""The reports a user can ask about, and the test results."""

import json
from datetime import date
from pathlib import Path

from pydantic import BaseModel

from filingproof.ingest.filings import load_reports
from filingproof.models import Report
from filingproof.search.store import Store


class ShownReport(BaseModel):
    ticker: str
    company: str
    fiscal_year: int
    period_end: date
    filed: date
    url: str
    ready: bool  # its passages are in the database
    tables_readable: bool


def downloaded(data_dir: Path) -> list[Report]:
    return load_reports(data_dir) if (data_dir / "manifest.json").exists() else []


def list_reports(on_disk: list[Report], store: Store) -> list[ShownReport]:
    """Every report, by company and then oldest first."""
    ready = {r.id: r for r in store.reports()}
    unreadable = store.with_unreadable_tables()
    reports = {r.id: r for r in on_disk} | ready
    return [
        ShownReport(
            **r.model_dump(exclude={"paths", "accession"}),
            ready=r.id in ready,
            tables_readable=r.id not in unreadable,
        )
        for r in sorted(reports.values(), key=lambda r: (r.company.casefold(), r.fiscal_year))
    ]


def list_results(evals_dir: Path) -> dict:
    """The saved test runs, with FilingProof and the plain prompt side by side."""
    if not (evals_dir / "about.json").exists():
        return {"targets": [], "sets": []}
    about = json.loads((evals_dir / "about.json").read_text())
    sets = []
    for name, texts in about["sets"].items():
        runs = {
            version: _run(evals_dir / f"results/{name}-{approach}.json")
            for version, approach in (("filingproof", "b"), ("plain", "a"))
        }
        if runs["filingproof"]:
            sets.append({"name": name, **texts, **runs})
    return {"targets": about["targets"], "sets": sets}


def _run(path: Path) -> dict | None:
    return json.loads(path.read_text()) if path.exists() else None
