"""Saves passages in Qdrant and loads them again."""

import uuid
import warnings
from collections.abc import Callable, Sequence

import numpy as np
from qdrant_client import QdrantClient, models

from filingproof.config import Settings
from filingproof.models import NOT_READABLE, Passage, Report
from filingproof.search.local_models import half_precision, load_model

PASSAGES, REPORTS = "passages", "reports"
NOT_RUNNING = "The Qdrant database isn't running. Start it with: docker compose up -d"
PAGE = 500  # points sent or read in one request

Embed = Callable[[list[str]], np.ndarray]


class WrongModelError(RuntimeError):
    """The saved passages were made with another embedding model."""


class Store:
    """Passages and the reports they came from. `embed` turns texts into vectors."""

    def __init__(self, client: QdrantClient, embed: Embed, embedding_model: str) -> None:
        self.client = client
        self.embed = embed
        self.embedding_model = embedding_model
        self._check_model()

    def save(self, report: Report, passages: Sequence[Passage]) -> None:
        """Replace everything stored for this report.

        The report itself is saved last, so one that stopped half way is never listed.
        """
        vectors = self.embed([f"{p.label}\n{p.text}" for p in passages])
        self._create_collections(vectors.shape[1])
        self.client.delete(REPORTS, [_point_id(report.id)])
        self.client.delete(PASSAGES, models.FilterSelector(filter=_only(report.id)))
        points = [
            models.PointStruct(
                id=_point_id(p.id), vector=v.tolist(), payload=p.model_dump(mode="json")
            )
            for p, v in zip(passages, vectors, strict=True)
        ]
        for start in range(0, len(points), PAGE):
            self.client.upsert(PASSAGES, points[start : start + PAGE])
        payload = {
            "report": report.model_dump(mode="json"),
            "embedding_model": self.embedding_model,
        }
        point = models.PointStruct(id=_point_id(report.id), vector={}, payload=payload)
        self.client.upsert(REPORTS, [point])

    def reports(self) -> list[Report]:
        """Every report that can be searched, by company and then oldest first."""
        if not self.client.collection_exists(REPORTS):
            return []
        reports = [Report.model_validate(p["report"]) for p in self._read(REPORTS)]
        return sorted(reports, key=lambda r: (r.ticker, r.fiscal_year))

    def with_unreadable_tables(self) -> set[str]:
        """Ids of reports that have tables whose years and units couldn't be worked out."""
        if not self.client.collection_exists(PASSAGES):
            return set()
        match = models.FieldCondition(key="section", match=models.MatchText(text=NOT_READABLE))
        payloads = self._read(PASSAGES, models.Filter(must=[match]))
        return {payload["report_id"] for payload in payloads}

    def passages(self, report_id: str) -> list[Passage]:
        """All passages of a report, in the order they appear in it."""
        payloads = self._read(PASSAGES, _only(report_id))
        return sorted(map(Passage.model_validate, payloads), key=lambda p: p.position)

    def nearest(self, report_id: str, question_vector: np.ndarray, limit: int) -> list[str]:
        """Ids of the passages closest in meaning, best first, from this report only."""
        found = self.client.query_points(
            PASSAGES,
            query=question_vector.tolist(),
            query_filter=_only(report_id),
            limit=limit,
            with_payload=["id"],
        )
        return [point.payload["id"] for point in found.points]

    def _read(self, collection: str, only: models.Filter | None = None) -> list[dict]:
        payloads, page = [], None
        while True:
            points, page = self.client.scroll(collection, only, limit=PAGE, offset=page)
            payloads += [point.payload for point in points]
            if page is None:
                return payloads

    def _create_collections(self, size: int) -> None:
        if not self.client.collection_exists(PASSAGES):
            vectors = models.VectorParams(size=size, distance=models.Distance.COSINE)
            self.client.create_collection(PASSAGES, vectors_config=vectors)
            with warnings.catch_warnings():  # the in-memory version has no use for an index
                warnings.simplefilter("ignore", UserWarning)
                self.client.create_payload_index(PASSAGES, "report_id", "keyword")
        if not self.client.collection_exists(REPORTS):
            self.client.create_collection(REPORTS, vectors_config={})

    def _check_model(self) -> None:
        if not self.client.collection_exists(REPORTS):
            return
        for payload in self._read(REPORTS):
            saved = payload["embedding_model"]
            if saved != self.embedding_model:
                raise WrongModelError(
                    f"The passages were saved with {saved}, but the settings say "
                    f"{self.embedding_model}. Change the setting back, or clear the database "
                    "(docker compose down -v) and run: filingproof index"
                )


def load_embedder(settings: Settings) -> Embed:
    from sentence_transformers import SentenceTransformer

    model = load_model(SentenceTransformer, settings.embedding_model, **half_precision())

    def embed(texts: list[str]) -> np.ndarray:
        return model.encode(texts, normalize_embeddings=True, batch_size=32)

    return embed


def _only(report_id: str) -> models.Filter:
    match = models.MatchValue(value=report_id)
    return models.Filter(must=[models.FieldCondition(key="report_id", match=match)])


def _point_id(name: str) -> str:
    """Qdrant needs a UUID. The same name always gives the same one."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, name))
