"""Runs one question and sends each step to the browser as it happens."""

import asyncio
import json
import logging
import threading
from collections.abc import AsyncIterator, Callable
from dataclasses import replace
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict
from qdrant_client.http.exceptions import ResponseHandlingException

from filingproof.agent.path import choose_path
from filingproof.agent.planner import Planner
from filingproof.agent.run import run
from filingproof.answer.pipeline import Engine, answer
from filingproof.answer.writer import Writer, WriterError
from filingproof.api.agent_shapes import show_report, show_task
from filingproof.api.shapes import show_answer
from filingproof.config import Choices, Settings
from filingproof.models import Candidate, Scope, ScopeProblem
from filingproof.search.store import NOT_RUNNING

LAST_LINES = ("answer", "report", "problem", "error")
Send = Callable[[dict], None]


class Ask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str
    company: str | None = None
    year: int | None = None
    path: Literal["auto", "one", "agent"] = "auto"
    settings: Choices = Choices()


class Gone(Exception):
    """The browser is no longer listening."""


class Desk:
    """Takes questions one at a time, because they share one model."""

    def __init__(
        self,
        engine: Engine,
        settings: Settings,
        new_writer: Callable[[Settings], Any] = Writer,
        new_planner: Callable[..., Any] = Planner,
    ) -> None:
        self.engine = engine
        self.settings = settings
        self.free = threading.Lock()
        self._new_writer = new_writer
        self._new_planner = new_planner
        self._writers = {settings.model: engine.writer}

    async def stream(self, ask: Ask) -> AsyncIterator[str]:
        """One line of JSON for each step, and a last one with the answer or what went wrong."""
        lines: asyncio.Queue[dict] = asyncio.Queue()
        loop = asyncio.get_running_loop()
        gone = threading.Event()

        def send(line: dict) -> None:
            if gone.is_set():
                raise Gone
            loop.call_soon_threadsafe(lines.put_nowait, line)

        # A thread of its own: the engine is plain blocking code.
        threading.Thread(target=self._work, args=(ask, send), daemon=True).start()
        try:
            while True:
                line = await lines.get()
                yield json.dumps(line, ensure_ascii=False) + "\n"
                if line["type"] in LAST_LINES:
                    return
        finally:
            gone.set()

    def _work(self, ask: Ask, send: Send) -> None:
        with self.free:
            try:
                send(self._answer(ask, send))
            except Gone:
                pass
            except Exception as error:
                try:
                    send({"type": "error", "message": _explain(error)})
                except Gone:
                    pass

    def _answer(self, ask: Ask, send: Send) -> dict:
        settings = self.settings.with_choices(ask.settings)
        engine = replace(self.engine, writer=self._writer(settings))
        path, why = ask.path, "You chose it."
        if path == "auto":
            path, why = choose_path(ask.question, engine.store.reports())
        send({"type": "path", "path": path, "why": why})
        if path == "agent":
            return self._ask_agent(ask, engine, settings, send)
        return self._ask_one(ask, engine, settings, send)

    def _ask_one(self, ask: Ask, engine: Engine, settings: Settings, send: Send) -> dict:
        steps = _Steps(self, send)
        result = answer(
            ask.question,
            engine,
            settings,
            ticker=ask.company,
            fiscal_year=ask.year,
            on_step=steps.start,
            on_done=steps.done,
        )
        if isinstance(result, ScopeProblem):
            return {"type": "problem", **result.model_dump()}
        shown = show_answer(result, self._report(result.scope), steps.passages, steps.candidates)
        return {"type": "answer", "answer": shown.model_dump(mode="json")}

    def _ask_agent(self, ask: Ask, engine: Engine, settings: Settings, send: Send) -> dict:
        def hear(kind: str, found: Any) -> None:
            if kind == "plan":
                send({"type": "start", "step": "plan"})
            elif kind == "tasks":
                tasks = [show_task(task).model_dump() for task in found]
                send({"type": "tasks", "tasks": tasks})
            elif kind == "step":
                task, moment, step, what = found
                steps = _Steps(self, send, task=task.id)
                steps.start(step) if moment == "start" else steps.done(step, what)
            else:
                send({"type": kind, "task": show_task(found).model_dump()})

        result = run(
            ask.question,
            engine,
            settings,
            ticker=ask.company,
            fiscal_year=ask.year,
            hear=hear,
            new_planner=self._new_planner,
        )
        if isinstance(result, ScopeProblem):
            return {"type": "problem", **result.model_dump()}
        return {"type": "report", "report": show_report(result).model_dump(mode="json")}

    def _report(self, scope: Scope):
        return next(r for r in self.engine.store.reports() if r.id == scope.report_id)

    def _writer(self, settings: Settings) -> Any:
        if settings.model not in self._writers:
            self._writers[settings.model] = self._new_writer(settings)
        return self._writers[settings.model]


class _Steps:
    """Turns the steps of one reading into lines. `more` says which task they belong to."""

    def __init__(self, desk: Desk, send: Send, **more: str) -> None:
        self.desk, self.send, self.more = desk, send, more
        self.candidates: list[Candidate] = []
        self.passages = 0

    def start(self, step: str) -> None:
        self.send({"type": "start", "step": step, **self.more})

    def done(self, step: str, found: Any) -> None:
        if isinstance(found, ScopeProblem):
            return
        line = {"type": "done", "step": step, **self.more}
        if isinstance(found, Scope):
            self.passages = len(self.desk.engine.store.passages(found.report_id))
            line["scope"] = {
                "ticker": found.ticker,
                "company": self.desk._report(found).company,
                "fiscal_year": found.fiscal_year,
                "years": found.years,
                "passages": self.passages,
            }
        elif step in ("search", "rank"):
            line["positions"] = [c.passage.position for c in found]
            if step == "search":
                self.candidates.extend(found)
        elif step == "check":
            line["checks"] = [c.model_dump() for c in found]
        self.send(line)


def _explain(error: Exception) -> str:
    if isinstance(error, WriterError):
        return str(error)
    if isinstance(error, ResponseHandlingException):
        return NOT_RUNNING
    logging.getLogger(__name__).error("A question failed", exc_info=error)
    return "Something went wrong while answering. The terminal shows the details."
