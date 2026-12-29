import asyncio
import json
import threading

import pytest
from fastapi.testclient import TestClient
from qdrant_client.http.exceptions import ResponseHandlingException

from filingproof.answer.pipeline import Engine
from filingproof.answer.writer import WriterError
from filingproof.api.app import create_app
from filingproof.api.ask import Ask, Desk
from filingproof.api.shapes import figure_places
from filingproof.config import Settings
from tests.fakes import empty_store, passage
from tests.tables import APPLE_2024
from tests.test_pipeline import (
    GOOD,
    NEARBY,
    QUESTION,
    ROW,
    TEXTS,
    WRONG_NUMBER,
    FakeWriter,
    by_china,
)


def desk(*replies, writers=None):
    store = empty_store()
    store.save(APPLE_2024, [passage(n, t, table=b) for n, (t, b) in enumerate(TEXTS, start=1)])
    engine = Engine(store=store, rank=by_china, writer=FakeWriter(*replies))
    return Desk(engine, Settings(), writers or (lambda settings: engine.writer))


def client(*replies, **more):
    return TestClient(create_app(desk(*replies, **more)), base_url="http://localhost")


def ask(*replies, question=QUESTION, writers=None, **more):
    page = client(*replies, writers=writers)
    reply = page.post("/api/ask", json={"question": question, **more})
    assert reply.status_code == 200, reply.text
    path, *lines = [json.loads(line) for line in reply.text.splitlines()]
    assert path["type"] == "path"
    return lines


def test_every_step_is_sent_and_then_the_answer():
    lines = ask(GOOD)
    assert [(line["type"], line.get("step")) for line in lines] == [
        ("start", "scope"),
        ("done", "scope"),
        ("start", "search"),
        ("done", "search"),
        ("start", "rank"),
        ("done", "rank"),
        ("start", "write"),
        ("done", "write"),
        ("start", "check"),
        ("done", "check"),
        ("answer", None),
    ]
    assert lines[1]["scope"] == {
        "ticker": "AAPL",
        "company": "Apple",
        "fiscal_year": 2024,
        "years": [2024],
        "passages": 3,
    }
    assert sorted(lines[3]["positions"]) == [1, 2, 3]
    assert lines[5]["positions"][0] == 2
    assert [c["status"] for c in lines[9]["checks"]] == ["pass"] * 4


def test_the_answer_says_where_its_proof_is():
    answer = ask(GOOD)[-1]["answer"]
    assert (answer["status"], answer["sentence"]) == ("answered", "Sales were $66,952 million.")
    [source] = [p for p in answer["read"] if p["position"] == answer["source"]]
    assert source["text"][slice(*answer["highlight"])] == ROW
    assert [answer["sentence"][slice(*place)] for place in answer["figures"]] == ["$66,952 million"]
    assert (answer["company"], answer["fiscal_year"], answer["passages"]) == ("Apple", 2024, 3)
    assert answer["period_end"] == "2024-09-28"


def test_the_place_of_a_figure_leaves_out_the_spaces_around_it():
    text = "Costs rose by 23 basis points, or 7,000 jobs."
    assert [text[slice(*place)] for place in figure_places(text)] == ["23", "7,000"]


def test_the_answer_keeps_the_settings_it_was_made_with_and_no_others():
    settings = ask(GOOD, settings={"candidates": 20})[-1]["answer"]["settings"]
    assert (settings["candidates"], settings["passages_read"]) == (20, 8)
    assert not {"data_dir", "qdrant_url", "ollama_url"} & set(settings)


def test_a_corrected_answer_has_its_first_try():
    answer = ask(WRONG_NUMBER, GOOD)[-1]["answer"]
    assert (answer["status"], answer["first_try"]) == ("corrected", "Sales were $66.9 billion.")


def test_a_blocked_sentence_is_never_sent():
    lines = ask(WRONG_NUMBER, WRONG_NUMBER)
    answer = lines[-1]["answer"]
    assert (answer["status"], answer["sentence"], answer["highlight"]) == ("blocked", None, None)
    assert "Sales were" not in json.dumps(lines)


def test_the_filing_has_no_answer():
    answer = ask("NOT FOUND")[-1]["answer"]
    assert (answer["status"], answer["source"], answer["figures"]) == ("not_found", 2, [])


def test_a_problem_with_the_question_ends_it():
    lines = ask(question="What was revenue?")
    assert lines[-1]["type"] == "problem"
    assert lines[-1]["kind"] == "no_company"
    assert [line["type"] for line in lines] == ["start", "problem"]


def test_a_chosen_company_and_year_are_used():
    lines = ask(GOOD, question="What were sales in China?", company="AAPL", year=2024)
    assert lines[1]["scope"]["ticker"] == "AAPL"


def test_a_company_that_does_not_exist_is_a_problem_not_a_crash():
    assert ask(question="What were sales?", company="NOPE")[-1]["type"] == "problem"


def test_settings_reach_the_engine():
    assert ask(NEARBY, settings={"extra_tries": 0})[-1]["answer"]["status"] == "nearby"
    hidden = ask(NEARBY, settings={"extra_tries": 0, "show_nearby": False})
    assert hidden[-1]["answer"]["status"] == "blocked"


def test_another_model_gets_its_own_writer():
    made = []

    def writers(settings):
        made.append(settings.model)
        return FakeWriter(GOOD)

    ask(writers=writers, settings={"model": "other:7b"})
    assert made == ["other:7b"]


@pytest.mark.parametrize(
    "settings",
    [{"candidates": 500}, {"search_by": "magic"}, {"ollama_url": "http://elsewhere"}],
)
def test_settings_out_of_range_or_unknown_are_refused(settings):
    reply = client().post("/api/ask", json={"question": QUESTION, "settings": settings})
    assert reply.status_code == 422


def test_other_host_names_are_refused():
    reply = client().get("/api/models", headers={"host": "example.com"})
    assert reply.status_code == 400


@pytest.mark.parametrize(
    "error, message",
    [
        (WriterError("Ollama isn't running."), "Ollama isn't running."),
        (ResponseHandlingException(OSError()), "docker compose up -d"),
        (ZeroDivisionError("secret"), "Something went wrong"),
    ],
)
def test_an_error_is_the_last_line(error, message, caplog):
    last = ask(error)[-1]
    assert last["type"] == "error"
    assert message in last["message"]
    assert "secret" not in last["message"]


def test_the_engine_stops_when_the_browser_goes_away():
    reached, go_on = threading.Event(), threading.Event()

    class SlowWriter(FakeWriter):
        def write(self, *arguments):
            reached.set()
            go_on.wait(5)
            return super().write(*arguments)

    writer = SlowWriter(WRONG_NUMBER, GOOD)
    busy = desk(writers=lambda settings: writer)

    async def leave_half_way():
        lines = busy.stream(Ask(question=QUESTION, settings={"model": "slow"}))
        async for line in lines:
            if json.loads(line).get("step") == "write":
                break
        await asyncio.to_thread(reached.wait, 5)
        await lines.aclose()
        go_on.set()

    asyncio.run(leave_half_way())
    assert busy.free.acquire(timeout=5)
    assert len(writer.replies) == 1  # the second try was never asked for
