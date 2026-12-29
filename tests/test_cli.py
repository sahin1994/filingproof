from dataclasses import replace

import pytest

from filingproof import cli
from filingproof.answer.pipeline import Engine
from filingproof.models import ScopeProblem
from tests.agent.test_run import COMPARED, SENTENCE, finish, look_up
from tests.agent.test_run import ask as ask_agent
from tests.fakes import empty_store
from tests.test_filings import write_filings
from tests.test_pipeline import GOOD, WRONG_NUMBER, FakeWriter, run


def test_index_saves_every_report(tmp_path, capsys):
    write_filings(tmp_path, [("2024-09-28", 2024), ("2025-09-27", 2025)])
    for path in tmp_path.glob("*.htm"):
        text = "<p>Net sales grew because more phones were sold in the year.</p>"
        path.write_text(path.read_text().replace("</html>", f"{text}</html>"))
    store = empty_store()
    cli.index(tmp_path, None, store, count_tokens=len)
    assert [r.id for r in store.reports()] == ["AAPL-2024", "AAPL-2025"]
    assert "Net sales grew" in store.passages("AAPL-2025")[0].text
    assert "AAPL-2025: 1 passages" in capsys.readouterr().out


def test_an_unknown_company_is_named(tmp_path):
    write_filings(tmp_path, [("2024-09-28", 2024)])
    with pytest.raises(SystemExit, match="XYZ"):
        cli.index(tmp_path, ["AAPL", "XYZ"], empty_store(), count_tokens=len)


def test_a_database_that_is_not_running_gives_a_clear_message(monkeypatch):
    monkeypatch.setenv("FILINGPROOF_QDRANT_URL", "http://127.0.0.1:1")
    monkeypatch.setattr(cli, "load_embedder", lambda settings: None)
    with pytest.raises(SystemExit, match="docker compose up -d"):
        cli.main(["index", "AAPL"])


def test_filings_that_are_not_downloaded_give_a_clear_message(tmp_path):
    with pytest.raises(SystemExit, match="scripts/download_filings.py"):
        cli.index(tmp_path, ["AAPL"], empty_store(), count_tokens=len)


def test_two_companies_get_a_hint_to_choose_one(capsys):
    problem = ScopeProblem(kind="many_companies", message="Ask about one company at a time.")
    assert "--company" in shown(problem, capsys)


def shown(result, capsys):
    cli.show(result)
    return capsys.readouterr().out


def test_an_answer_shows_its_quote_checks_and_source(capsys):
    result, _ = run(GOOD)
    out = shown(result, capsys)
    assert "Sales were $66,952 million." in out
    assert "Net sales  $  66,952" in out
    assert "Apple, annual report for fiscal year 2024" in out
    assert "https://www.sec.gov/filing.htm" in out
    assert out.count("[ok]") == 4


def test_a_corrected_answer_says_so(capsys):
    result, _ = run(WRONG_NUMBER, GOOD)
    assert "The first try said: Sales were $66.9 billion." in shown(result, capsys)


def test_a_blocked_answer_is_never_shown(capsys):
    result, _ = run(WRONG_NUMBER, WRONG_NUMBER)
    out = shown(result, capsys)
    assert "66.9" not in out.split("[no]")[0]
    assert "No answer is shown" in out


def test_no_answer_shows_the_closest_passage(capsys):
    result, _ = run("NOT FOUND")
    out = shown(result, capsys)
    assert "doesn't answer this" in out
    assert "Closest passage" in out


def test_a_problem_with_the_question_is_shown(capsys):
    problem = ScopeProblem(kind="no_company", message="Name one company.")
    assert shown(problem, capsys).strip() == "Name one company."


def test_ask_runs_the_whole_pipeline(monkeypatch, capsys):
    store = empty_store()
    engine = Engine(store=store, rank=None, writer=FakeWriter())
    monkeypatch.setattr(cli, "open_store", lambda settings: store)
    monkeypatch.setattr(cli, "load_engine", lambda settings, store: engine)
    cli.main(["ask", "What was revenue?"])
    assert "Name one company" in capsys.readouterr().out


def test_an_agent_answer_names_the_source_of_each_figure(capsys):
    result, _ = ask_agent(*COMPARED)
    cli.show_agent(result)
    out = capsys.readouterr().out
    assert SENTENCE in out
    assert "Note: These years don't end together" in out
    assert "IBM, total revenue, fiscal 2025: $67,535 million" in out
    assert "from IBM, annual report for fiscal year 2025" in out


def test_the_agent_says_what_is_not_confirmed(capsys):
    result, _ = ask_agent([look_up("IBM", 2025)], [finish("F1")], question="IBM sales in 2025?")
    [figure] = result.figures
    doubtful = figure.model_copy(update={"doubt": "No unit."})
    [line] = result.lines
    cli.show_agent(
        replace(result, figures=(doubtful,), lines=(line.model_copy(update={"doubt": "No unit."}),))
    )
    assert capsys.readouterr().out.lower().count("not confirmed: no unit.") == 2
