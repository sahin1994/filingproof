"""Small stand-ins for the models, so the tests need no download."""

import numpy as np
from qdrant_client import QdrantClient

from filingproof.models import Passage, Report
from filingproof.search.store import Store
from tests.tables import APPLE_2024

WORDS = ["china", "risk", "sales", "assets", "lawsuit", "tax"]


def embed(texts):
    """One number per known word, so texts that share words are close."""
    rows = [[text.lower().count(word) for word in WORDS] + [0.1] for text in texts]
    array = np.array(rows, dtype=float)
    return array / np.linalg.norm(array, axis=1, keepdims=True)


def passage(position, text, report: Report = APPLE_2024, table=None, section="Risk Factors"):
    return Passage(
        id=f"{report.id}-{position:04}",
        report_id=report.id,
        section=section,
        position=position,
        label=f"{report.company}, annual report for fiscal year {report.fiscal_year}, {section}",
        text=text,
        url=report.url,
        table=table,
    )


def empty_store(model="small-model", client=None):
    return Store(client or QdrantClient(":memory:"), embed, model)
