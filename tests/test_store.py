import pytest
from qdrant_client import QdrantClient

from filingproof.ingest.tables import read_table
from filingproof.search.store import WrongModelError
from tests.fakes import embed, empty_store, passage
from tests.tables import APPLE_2024, APPLE_2026, APPLE_SEGMENTS

[CHINA] = embed(["china sales"])


def test_a_passage_comes_back_the_same():
    store = empty_store()
    table = read_table(APPLE_SEGMENTS, "(in millions)", APPLE_2024)
    passages = [passage(1, "China sales", table=table), passage(2, "Risk of lawsuit")]
    store.save(APPLE_2024, passages)
    assert store.passages("AAPL-2024") == passages


def test_reports_come_back_the_same():
    store = empty_store()
    store.save(APPLE_2026, [passage(1, "China", APPLE_2026)])
    store.save(APPLE_2024, [passage(1, "China")])
    assert store.reports() == [APPLE_2024, APPLE_2026]


def test_an_empty_store_has_no_reports():
    assert empty_store().reports() == []


def test_nearest_comes_first():
    store = empty_store()
    store.save(APPLE_2024, [passage(1, "Lawsuit risk"), passage(2, "Sales in China")])
    assert store.nearest("AAPL-2024", CHINA, 2) == ["AAPL-2024-0002", "AAPL-2024-0001"]


def test_search_never_leaves_the_report():
    store = empty_store()
    store.save(APPLE_2024, [passage(1, "Lawsuit risk")])
    store.save(APPLE_2026, [passage(1, "China sales", APPLE_2026)])
    assert store.nearest("AAPL-2024", CHINA, 5) == ["AAPL-2024-0001"]


def test_indexing_twice_leaves_no_old_passages():
    store = empty_store()
    store.save(APPLE_2024, [passage(n, f"China {n}") for n in range(1, 6)])
    store.save(APPLE_2024, [passage(1, "Sales")])
    assert [p.text for p in store.passages("AAPL-2024")] == ["Sales"]
    assert len(store.reports()) == 1


def test_long_reports_come_back_whole_and_in_order():
    store = empty_store()
    store.save(APPLE_2024, [passage(n, f"China {n}") for n in range(1, 701)])
    assert [p.position for p in store.passages("AAPL-2024")] == list(range(1, 701))


def test_another_embedding_model_is_refused():
    client = QdrantClient(":memory:")
    empty_store("small-model", client).save(APPLE_2024, [passage(1, "China")])
    with pytest.raises(WrongModelError, match="small-model.*filingproof index"):
        empty_store("other-model", client)
