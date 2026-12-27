import json

import pytest
from fastapi.testclient import TestClient
from qdrant_client.http.exceptions import ResponseHandlingException

from filingproof import cli
from filingproof.answer.pipeline import Engine
from filingproof.answer.writer import WriterError
from filingproof.api.app import create_app
from filingproof.api.ask import Desk
from filingproof.config import Settings
from filingproof.search.store import NOT_RUNNING
from tests.fakes import empty_store, passage
from tests.tables import APPLE_2024
from tests.test_filings import write_filings


def page(tmp_path, models=lambda: ["ornith:9b"]):
    store = empty_store()
    store.save(APPLE_2024, [passage(1, "Sales in China fell.")])
    engine = Engine(store=store, rank=None, writer=None)
    settings = Settings(data_dir=tmp_path, evals_dir=tmp_path, web_dir=tmp_path / "dist")
    app = create_app(Desk(engine, settings), list_models=models)
    return TestClient(app, base_url="http://localhost")


def test_reports_say_which_are_ready(tmp_path):
    write_filings(tmp_path, [("2023-09-30", 2023), ("2024-09-28", 2024)])
    reports = page(tmp_path).get("/api/reports").json()
    assert [(r["ticker"], r["fiscal_year"], r["ready"]) for r in reports] == [
        ("AAPL", 2023, False),
        ("AAPL", 2024, True),
    ]
    assert {"company", "period_end", "filed", "url"} <= set(reports[0])
    assert "paths" not in reports[0]


def test_reports_in_the_database_are_listed_without_the_downloads(tmp_path):
    [report] = page(tmp_path).get("/api/reports").json()
    assert (report["ticker"], report["ready"]) == ("AAPL", True)


def test_a_report_whose_tables_could_not_be_read_says_so(tmp_path):
    client = page(tmp_path)
    assert client.get("/api/reports").json()[0]["tables_readable"] is True
    store = client.app.state.desk.engine.store
    store.save(APPLE_2024, [passage(1, "Sales", section="Results, tables not readable")])
    assert client.get("/api/reports").json()[0]["tables_readable"] is False


def test_a_stopped_database_is_named(tmp_path, monkeypatch):
    client = page(tmp_path)

    def stopped():
        raise ResponseHandlingException(ConnectionError("refused"))

    monkeypatch.setattr(client.app.state.desk.engine.store, "reports", stopped)
    reply = client.get("/api/reports")
    assert (reply.status_code, reply.json()) == (503, {"detail": NOT_RUNNING})


def test_results_put_both_versions_side_by_side(tmp_path):
    (tmp_path / "results").mkdir()
    about = {"targets": [{"name": "Right", "measure": "right"}], "sets": {"dev": {"title": "30"}}}
    (tmp_path / "about.json").write_text(json.dumps(about))
    for approach in "ab":
        run = {"set": "dev", "approach": approach, "scores": {"right": "1 of 1"}, "questions": []}
        (tmp_path / f"results/dev-{approach}.json").write_text(json.dumps(run))
    results = page(tmp_path).get("/api/results").json()
    assert results["targets"] == about["targets"]
    [dev] = results["sets"]
    assert (dev["name"], dev["title"], dev["plain"]["approach"]) == ("dev", "30", "a")
    assert dev["filingproof"]["scores"] == {"right": "1 of 1"}


def test_results_and_effect_are_empty_before_the_first_test_run(tmp_path):
    assert page(tmp_path).get("/api/results").json() == {"targets": [], "sets": []}
    assert page(tmp_path).get("/api/effect").json() == {"questions": []}


RANKING = {
    "id": 7,
    "question": "Why?",
    "meaning": [1, 2, 3],
    "keyword": [4, 1, 5],
    "scores": {"1": 0.1, "2": 0.9, "3": 0.2, "4": 0.3, "5": 0.8},
    "expected": [5],
}


@pytest.mark.parametrize(
    "choices, found",
    [
        ("", True),
        ("passages_read=2", True),
        ("passages_read=1", False),
        ("search_by=meaning", False),
        ("search_by=keyword&passages_read=1", True),
        ("rerank=false&passages_read=2", False),
    ],
)
def test_effect_ranks_the_saved_passages_again(tmp_path, choices, found):
    (tmp_path / "rankings.json").write_text(json.dumps([RANKING]))
    reply = page(tmp_path).get(f"/api/effect?{choices}").json()
    assert reply == {"questions": [{"id": 7, "question": "Why?", "found": found}]}


def test_effect_refuses_settings_out_of_range(tmp_path):
    assert page(tmp_path).get("/api/effect?candidates=500").status_code == 422


def test_models_come_from_ollama(tmp_path):
    models = page(tmp_path).get("/api/models").json()
    assert models == {"models": ["ornith:9b"], "chosen": "ornith:9b", "problem": None}


def test_models_say_when_ollama_is_not_running(tmp_path):
    def not_running():
        raise WriterError("Ollama isn't running.")

    models = page(tmp_path, not_running).get("/api/models").json()
    assert (models["models"], models["problem"]) == ([], "Ollama isn't running.")


def test_the_screens_are_served_when_they_are_built(tmp_path):
    assert "npm run build" in page(tmp_path).get("/").text
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist/index.html").write_text("<h1>FilingProof</h1>")
    assert page(tmp_path).get("/").text == "<h1>FilingProof</h1>"


def test_serve_listens_on_this_computer_only(monkeypatch, capsys):
    started = {}
    monkeypatch.setattr(cli, "open_store", lambda settings: empty_store())
    monkeypatch.setattr(cli, "load_engine", lambda s, store: Engine(store, None, None))
    monkeypatch.setattr("uvicorn.run", lambda app, **options: started.update(options))
    cli.main(["serve", "--port", "8123"])
    assert (started["host"], started["port"]) == ("127.0.0.1", 8123)
    assert "http://localhost:8123" in capsys.readouterr().out
