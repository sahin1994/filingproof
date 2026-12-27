from pathlib import Path

import pytest

DATA = Path("data")


def pytest_collection_modifyitems(items):
    """Skip tests that need the filings when they haven't been downloaded."""
    if (DATA / "manifest.json").exists():
        return
    skip = pytest.mark.skip(reason="run scripts/download_filings.py first")
    for item in items:
        if "data" in item.keywords:
            item.add_marker(skip)
