import pytest

from filingproof.answer.writer import BadReply, Correction, Writer, WriterError, parse_reply
from filingproof.config import Settings
from filingproof.models import Draft
from tests.fakes import passage

GOOD = "ANSWER: Sales were $66,952 million.\nPASSAGE: 2\nQUOTE: Net sales  $  66,952  $  72,559"
DRAFT = Draft(
    sentence="Sales were $66,952 million.",
    passage_number=2,
    quote="Net sales  $  66,952  $  72,559",
)


def test_a_reply_in_three_lines_is_read():
    assert parse_reply(GOOD) == DRAFT


def test_brackets_and_quote_marks_from_the_model_are_dropped():
    reply = GOOD.replace("PASSAGE: 2", "PASSAGE: [2]").replace("QUOTE: ", 'QUOTE: "') + '"'
    assert parse_reply(reply) == DRAFT


@pytest.mark.parametrize(
    "extra", ["\n\nANSWER: Again.", "\nNOT FOUND", "\nPASSAGE: 3", "\nNOTE: In millions."]
)
def test_reply_that_runs_on_after_the_quote_is_cut(extra):
    assert parse_reply(GOOD + extra) == DRAFT


@pytest.mark.parametrize("reply", ["NOT FOUND", "NOT FOUND.", "ANSWER: NOT FOUND\nPASSAGE: 1"])
def test_not_found_reply_is_none(reply):
    assert parse_reply(reply) is None


@pytest.mark.parametrize("reply", ["", "Sales were $5.", "ANSWER: Sales grew.\nQUOTE: grew"])
def test_any_other_reply_is_an_error(reply):
    with pytest.raises(BadReply):
        parse_reply(reply)


def test_the_model_sees_numbered_passages_and_its_first_reply():
    writer, seen = Writer(Settings()), []
    writer.send = lambda messages: seen.extend(messages) or "NOT FOUND"
    passages = [passage(1, "Risk text"), passage(2, "Sales text")]
    writer.write("How big?", passages, Correction(reply=GOOD, problem="The unit is wrong."))
    roles, texts = zip(*seen, strict=True)
    assert roles == ("system", "human", "ai", "human")
    assert "[2] Apple, annual report for fiscal year 2024, Risk Factors\nSales text" in texts[1]
    assert texts[1].endswith("Question: How big?")
    assert texts[2] == GOOD
    assert texts[3].startswith("The unit is wrong. Write all three lines again.")


def test_ollama_not_running_gives_a_clear_message():
    writer = Writer(Settings(ollama_url="http://127.0.0.1:1"))
    with pytest.raises(WriterError, match="Ollama isn't running. Start it with: ollama serve"):
        writer.write("How big?", [passage(1, "Text")])
