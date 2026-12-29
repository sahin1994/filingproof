"""Ask questions about companies and see the line of the filing that proves the answer."""

import argparse
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import ResponseHandlingException

from filingproof.agent.path import choose_path
from filingproof.agent.run import AgentAnswer, run
from filingproof.answer.pipeline import Engine, answer, load_engine
from filingproof.answer.writer import WriterError
from filingproof.config import Settings
from filingproof.ingest.filings import load_reports
from filingproof.ingest.passages import CountTokens, make_passages
from filingproof.ingest.sections import read_sections
from filingproof.models import Answer, ScopeProblem
from filingproof.search.local_models import load_model
from filingproof.search.store import NOT_RUNNING, Store, WrongModelError, load_embedder

MARKS = {"pass": "[ok]", "fail": "[no]", "nearby": "[near]", "unknown": "[?]"}
CHECK_NAMES = {
    "quote": "The quote is word for word in the filing",
    "numbers": "Every number is in the quote",
    "unit": "The unit is right",
    "year": "The year is right",
}
MOST_SHOWN = 600  # characters of a passage


def main(arguments: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="filingproof", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    index_command = commands.add_parser("index", help="read filings and save their passages")
    index_command.add_argument("tickers", nargs="*", help="such as AAPL WMT. Default: all")
    ask_command = commands.add_parser("ask", help="answer one question")
    ask_command.add_argument("question")
    ask_command.add_argument("--company", help="ticker, such as AAPL")
    ask_command.add_argument("--year", type=int, help="fiscal year of the report")
    ask_command.add_argument(
        "--path", choices=["auto", "one", "agent"], default="auto", help="one report, or the agent"
    )
    serve_command = commands.add_parser("serve", help="open the web app on this computer")
    serve_command.add_argument("--port", type=int, default=8000)
    options = parser.parse_args(arguments)

    settings = Settings()
    try:
        store = open_store(settings)
        if options.command == "index":
            index(settings.data_dir, options.tickers, store, token_counter(settings))
        elif options.command == "serve":
            serve(load_engine(settings, store), settings, options.port)
        else:
            ask(options, load_engine(settings, store), settings)
    except ResponseHandlingException:
        sys.exit(NOT_RUNNING)
    except (WrongModelError, WriterError) as error:
        sys.exit(str(error))


def open_store(settings: Settings) -> Store:
    client = QdrantClient(url=settings.qdrant_url, timeout=60, check_compatibility=False)
    return Store(client, load_embedder(settings), settings.embedding_model)


def token_counter(settings: Settings) -> CountTokens:
    from transformers import AutoTokenizer, logging

    logging.set_verbosity_error()  # it warns about long texts, which are counted to be split
    tokenizer = load_model(AutoTokenizer.from_pretrained, settings.embedding_model)
    return lambda text: len(tokenizer.encode(text, add_special_tokens=False))


def index(
    data_dir: Path, tickers: Sequence[str] | None, store: Store, count_tokens: CountTokens
) -> None:
    """Read the reports, cut them into passages and save them. Safe to run again."""
    if not (data_dir / "manifest.json").exists():
        sys.exit("Download the filings first, with scripts/download_filings.py. See the README.")
    reports = load_reports(data_dir, tickers or None)
    missing = set(tickers or []) - {r.ticker for r in reports}
    if missing:
        sys.exit(f"No downloaded reports for {', '.join(sorted(missing))}.")
    for report in reports:
        start = time.perf_counter()
        passages = make_passages(report, read_sections(report), count_tokens)
        store.save(report, passages)
        seconds = time.perf_counter() - start
        print(f"{report.id}: {len(passages)} passages in {seconds:.0f} s", flush=True)


def serve(engine: Engine, settings: Settings, port: int) -> None:
    import uvicorn

    from filingproof.api.app import create_app
    from filingproof.api.ask import Desk

    app = create_app(Desk(engine, settings))
    print(f"FilingProof is ready at http://localhost:{port}. Press Ctrl+C to stop it.", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


def ask(options: argparse.Namespace, engine: Engine, settings: Settings) -> None:
    path = options.path
    if path == "auto":
        path = choose_path(options.question, engine.store.reports()).name
    if path == "one":
        return show(answer(options.question, engine, settings, options.company, options.year))

    def hear(kind: str, found: Any) -> None:
        if kind == "task_done":
            print(f"  {found.title}: {found.found or found.problem}", flush=True)

    result = run(options.question, engine, settings, options.company, options.year, hear)
    show_agent(result)


def show_agent(result: AgentAnswer | ScopeProblem) -> None:
    """Print what the agent found, and the line of the filing behind each figure."""
    if isinstance(result, ScopeProblem):
        return print(result.message)
    print()
    for line in result.lines:
        print(f"{line.about}: {line.text}" if line.about else line.text)
        if line.doubt:
            print(f"  Not confirmed: {line.doubt}")
    if not result.lines:
        print("No answer was found.")
    for note in result.notes:
        print(f"Note: {note}")
    if result.figures:
        print()
    for figure in result.figures:
        source = result.readings[figure.reading].answer.source
        print(f"{figure.company}, {figure.measure}, fiscal {figure.year}: {figure.shown}")
        if figure.doubt:
            print(f"        not confirmed: {figure.doubt}")
        print(f"        from {source.label}\n        {source.url}")
    print(f"\n{result.seconds:.1f} seconds")


def show(result: Answer | ScopeProblem) -> None:
    """Print an answer with its proof, or say why there is none."""
    if isinstance(result, ScopeProblem):
        print(result.message)
        if result.kind == "many_companies":
            print("Or choose whose report to read, such as: --company AAPL")
        return
    print()
    if result.sentence:
        print(result.sentence)
        if result.first_try:
            print(f"\nThe first try said: {result.first_try}")
        print(f"\nQuote:  {result.quote}")
    elif result.status == "not_found":
        print("The filing doesn't answer this.")
    else:
        print("No answer is shown, because the one the model wrote failed a check.")
    if result.checks:
        print()
        for check in result.checks:
            print(f"{MARKS[check.status]:7}{CHECK_NAMES[check.name]} ({check.detail})")
    if result.source:
        if not result.sentence:
            print(f"\nClosest passage:\n{result.source.text[:MOST_SHOWN]}")
        print(f"\nSource: {result.source.label}\n        {result.source.url}")
    print(f"\n{sum(result.seconds.values()):.1f} seconds")
