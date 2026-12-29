"""The model that plans: its instructions, its four tools and its side of the conversation."""

from collections.abc import Sequence
from typing import Any, NamedTuple

from filingproof.answer.writer import WriterError, clear_errors
from filingproof.config import Settings
from filingproof.models import Report

PROMPT = """\
You plan how to answer a question about companies from their annual reports, using the tools.
You never write the answer yourself. The tools write it.

Reports you can read:
{reports}

How to work:
1. Look up every amount with get_figure. One call covers all the years of one company and measure. \
Make one call for each company. Make all the calls you can at once.
2. Use ask_report only for what is not an amount, such as reasons, risks or events.
3. Use calculate for every comparison, change, margin, total or ranking. Never do it yourself.
4. Call answer with the ids that answer the question. If the question compares or ranks, that is \
the id of a calculation, such as C1. If nothing was found, call answer with no ids.

Choosing a calculation:
- "compare" or "more than": difference. Growth or change over years of one company: percent_change.
- A margin or part of a whole: share, with the part first.
- "which", "most", "highest", "fastest": highest, with all the ids at once.
- To compare margins or growth, calculate one for each company, then compare those ids.

"Fiscal 2025" is the year of the report named 2025. With no year in the question, use the latest."""


def _tool(name: str, about: str, **arguments: dict) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": about,
            "parameters": {
                "type": "object",
                "properties": arguments,
                "required": list(arguments),
            },
        },
    }


IDS = {"type": "array", "items": {"type": "string"}}
TOOLS = [
    _tool(
        "get_figure",
        "Look up one amount for one company, for one or more years. Returns an id for each year.",
        ticker={"type": "string", "description": "such as AAPL"},
        measure={
            "type": "string",
            "description": "the plain name of one amount, such as total revenue, net income, "
            "operating income, total assets or research and development expense. "
            "No company, no year, and not a margin or growth.",
        },
        fiscal_years={"type": "array", "items": {"type": "integer"}},
    ),
    _tool(
        "ask_report",
        "Ask one report a question whose answer is not an amount. Returns one sentence with an id.",
        ticker={"type": "string"},
        fiscal_year={"type": "integer"},
        question={"type": "string", "description": "one simple question"},
    ),
    _tool(
        "calculate",
        "Work with amounts by their ids. difference: two amounts. percent_change: one company in "
        "two years. share: the first as a percent of the second. times: the first divided by the "
        "second. total, average, highest, lowest: two or more.",
        operation={
            "type": "string",
            "enum": [
                "difference",
                "percent_change",
                "share",
                "times",
                "total",
                "average",
                "highest",
                "lowest",
            ],
        },
        ids=IDS | {"description": 'such as ["F1", "F2"]'},
    ),
    _tool(
        "answer",
        "Finish. Show the results that answer the question, the most important first.",
        ids=IDS | {"description": 'such as ["C1"]'},
    ),
]


class Call(NamedTuple):
    id: str
    tool: str
    arguments: dict[str, Any]


class Reply(NamedTuple):
    calls: list[Call]
    text: str = ""


class Planner:
    """One conversation. `reply` asks the model, `tell` gives it what a tool returned."""

    def __init__(self, question: str, reports: Sequence[Report], settings: Settings) -> None:
        self.settings = settings
        self.messages: list[Any] = [
            ("system", PROMPT.format(reports=_list_reports(reports))),
            ("human", question),
        ]
        self._model = None

    def reply(self) -> Reply:
        try:
            with clear_errors(self.settings.model):
                message = self._load().invoke(self.messages)
        except WriterError as error:
            if "does not support tools" in str(error):
                raise WriterError(
                    f"The model {self.settings.model} can't use tools, so it can't plan. "
                    "Choose another model in Settings, or ask about one report."
                ) from error
            raise
        self.messages.append(message)
        calls = [Call(c["id"], c["name"], c["args"] or {}) for c in message.tool_calls]
        return Reply(calls, message.content or "")

    def tell(self, call_id: str, text: str) -> None:
        from langchain_core.messages import ToolMessage

        self.messages.append(ToolMessage(text, tool_call_id=call_id))

    def say(self, text: str) -> None:
        self.messages.append(("human", text))

    def _load(self):
        if self._model is None:
            from langchain_ollama import ChatOllama

            self._model = ChatOllama(
                model=self.settings.model,
                base_url=self.settings.ollama_url,
                temperature=0,
                reasoning=False,
                num_ctx=16384,
                num_predict=900,
            ).bind_tools(TOOLS)
        return self._model


def _list_reports(reports: Sequence[Report]) -> str:
    years: dict[tuple[str, str], list[int]] = {}
    for report in reports:
        years.setdefault((report.company, report.ticker), []).append(report.fiscal_year)
    return "\n".join(
        f"- {company} ({ticker}): fiscal {min(own)} to {max(own)}"
        for (company, ticker), own in years.items()
    )
