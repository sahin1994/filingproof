"""Asks the local model for one sentence and the quote that proves it."""

import re
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import NamedTuple

from filingproof.config import Settings
from filingproof.models import Draft, Passage

PROMPT = """\
You answer questions about companies using only the numbered passages from their annual reports.
Reply in exactly three lines:
ANSWER: one sentence that directly answers the question and adds nothing else. \
Copy numbers exactly, with their units.
PASSAGE: the number of the one passage you used
QUOTE: the shortest text copied word for word from that passage that proves the answer. \
For a table, copy the whole row.
If the passages do not contain the answer, reply only: NOT FOUND"""

TRY_AGAIN = (
    "Write all three lines again. Use only numbers that appear in the quote, copied digit for "
    "digit, or choose a quote that contains every number."
)

# The plain version without quotes or checks. It is only used to compare against.
PLAIN_PROMPT = """\
You answer questions about companies using only the numbered passages from their annual reports.
Answer in one or two sentences.
If the passages do not contain the answer, reply only: NOT FOUND"""

NOT_RUNNING = "Ollama isn't running. Start it with: ollama serve"
THREE_LINES = re.compile(
    r"ANSWER:\s*(?P<sentence>.+?)\s*PASSAGE:\s*\[?(?P<number>\d+)\]?[^\n]*\s*QUOTE:\s*(?P<quote>.+)",
    re.S,
)
NEXT_PART = re.compile(r"\n\s*(?:ANSWER|PASSAGE|QUOTE|NOTE|NOT FOUND)")


class BadReply(ValueError):
    """The model did not write the three lines."""


class WriterError(RuntimeError):
    """The model can't be reached. The message says what to do."""


class Correction(NamedTuple):
    """The reply that failed, and what was wrong with it."""

    reply: str
    problem: str


def parse_reply(text: str) -> Draft | None:
    """The draft in a reply. None means the model found no answer."""
    text = text.strip()
    if re.match(r"(?:ANSWER:\s*)?NOT FOUND", text):
        return None
    found = THREE_LINES.search(text)
    if not found:
        raise BadReply("Your reply did not have the three lines.")
    quote = NEXT_PART.split(found["quote"])[0].strip()
    if len(quote) > 1 and quote[0] in '"“' and quote[-1] in '"”':
        quote = quote[1:-1]
    return Draft(
        sentence=found["sentence"].strip(), passage_number=int(found["number"]), quote=quote
    )


def list_models(settings: Settings) -> list[str]:
    """The models Ollama has on this computer."""
    from httpx import TransportError
    from ollama import Client

    try:
        found = Client(settings.ollama_url, timeout=5).list().models
    except (ConnectionError, TransportError) as error:
        raise WriterError(NOT_RUNNING) from error
    return sorted(m.model.removesuffix(":latest") for m in found if m.model)


@contextmanager
def clear_errors(model: str) -> Iterator[None]:
    """Turns what can go wrong with Ollama into a message that says what to do."""
    from httpx import TransportError
    from ollama import ResponseError

    try:
        yield
    except (ConnectionError, TransportError) as error:
        raise WriterError(NOT_RUNNING) from error
    except ResponseError as error:
        if error.status_code == 404:
            message = f"The model {model} isn't here yet. Get it with: ollama pull {model}"
            raise WriterError(message) from error
        raise WriterError(f"Ollama could not answer: {error.error}") from error


class Writer:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._model = None

    def write(
        self, question: str, passages: Sequence[Passage], correction: Correction | None = None
    ) -> str:
        messages = [("system", PROMPT), ("human", _ask(question, passages))]
        if correction:
            messages.append(("ai", correction.reply))
            messages.append(("human", f"{correction.problem} {TRY_AGAIN}"))
        return self.send(messages)

    def write_plain(self, question: str, passages: Sequence[Passage]) -> str:
        return self.send([("system", PLAIN_PROMPT), ("human", _ask(question, passages))])

    def send(self, messages: list[tuple[str, str]]) -> str:
        with clear_errors(self.settings.model):
            return self._load().invoke(messages).content

    def _load(self):
        if self._model is None:
            from langchain_ollama import ChatOllama

            self._model = ChatOllama(
                model=self.settings.model,
                base_url=self.settings.ollama_url,
                temperature=0,
                reasoning=False,
                num_ctx=16384,
                num_predict=260,
                stop=["\nNOT FOUND", "\n\nANSWER"],
            )
        return self._model


def _ask(question: str, passages: Sequence[Passage]) -> str:
    numbered = "\n\n".join(
        f"[{number}] {p.label}\n{p.text}" for number, p in enumerate(passages, start=1)
    )
    return f"Passages:\n\n{numbered}\n\nQuestion: {question}"
