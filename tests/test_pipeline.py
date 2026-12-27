import pytest

from filingproof.answer.pipeline import Engine, answer
from filingproof.answer.writer import WriterError
from filingproof.config import Settings
from filingproof.ingest.tables import read_table
from filingproof.models import ScopeProblem
from tests.fakes import empty_store, passage
from tests.tables import APPLE_2024, APPLE_SEGMENTS

QUESTION = "What were Apple's sales in Greater China in fiscal 2024?"
TABLE = read_table(APPLE_SEGMENTS, "(in millions):", APPLE_2024)
ROW = "Net sales  $  66,952  $  72,559  $  74,200"
TEXTS = [
    ("Apple faces risk from a lawsuit.", None),
    (f"Greater China sales (in millions):\n{APPLE_SEGMENTS}", TABLE),
    ("Gross profit rate rose 23 basis points. Pricing in China drove sales.", None),
]


def reply(sentence, quote=ROW, number=1):
    return f"ANSWER: {sentence}\nPASSAGE: {number}\nQUOTE: {quote}"


GOOD = reply("Sales were $66,952 million.")
WRONG_NUMBER = reply("Sales were $66.9 billion.")
WRONG_YEAR = reply("Sales were $72,559 million.")
NEARBY = reply("It rose 23 basis points.", "Pricing in China drove sales.")


class FakeWriter:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.corrections = []

    def write(self, question, passages, correction=None):
        self.corrections.append(correction)
        next_reply = self.replies.pop(0)
        if isinstance(next_reply, Exception):
            raise next_reply
        return next_reply


def by_china(question, texts):
    return [float(text.count("China")) for text in texts]


def run(*replies, question=QUESTION, on_step=lambda step: None, on_done=None, **settings):
    store = empty_store()
    store.save(APPLE_2024, [passage(n, t, table=b) for n, (t, b) in enumerate(TEXTS, start=1)])
    writer = FakeWriter(*replies)
    engine = Engine(store=store, rank=by_china, writer=writer)
    hears = {"on_step": on_step} | ({"on_done": on_done} if on_done else {})
    result = answer(question, engine, Settings(**settings), **hears)
    return result, writer


def test_good_first_try_is_answered():
    result, _ = run(GOOD)
    assert (result.status, result.sentence) == ("answered", "Sales were $66,952 million.")
    assert (result.quote, result.first_try) == (ROW, None)
    assert result.source.position == 2
    assert [c.status for c in result.checks] == ["pass"] * 4
    assert len(result.read) == 3


def test_failed_check_then_good_is_corrected():
    result, writer = run(WRONG_NUMBER, GOOD)
    assert (result.status, result.first_try) == ("corrected", "Sales were $66.9 billion.")
    assert result.sentence == "Sales were $66,952 million."
    assert writer.corrections[1].reply == WRONG_NUMBER
    assert "$66.9 billion is not in the quote" in writer.corrections[1].problem


def test_the_second_try_is_told_which_line_to_copy():
    _, writer = run(reply("Sales were $66,952 million.", "Net sales | 66,952"), GOOD)
    assert f'Quote this whole line: "{ROW}"' in writer.corrections[1].problem


def test_failed_twice_is_blocked_with_no_sentence():
    result, _ = run(WRONG_YEAR, WRONG_YEAR)
    assert (result.status, result.sentence, result.quote) == ("blocked", None, None)
    assert result.first_try is None
    assert result.source == result.read[0].passage
    assert any(c.status == "fail" for c in result.checks)


def test_not_found_shows_the_closest_passage():
    result, _ = run("NOT FOUND")
    assert (result.status, result.sentence) == ("not_found", None)
    assert result.source == result.read[0].passage


def test_nearby_follows_the_setting():
    shown, _ = run(NEARBY, NEARBY)
    assert (shown.status, shown.sentence) == ("nearby", "It rose 23 basis points.")
    hidden, _ = run(NEARBY, NEARBY, show_nearby=False)
    assert (hidden.status, hidden.sentence) == ("blocked", None)


def test_a_nearby_first_try_is_kept_when_the_second_is_worse():
    result, _ = run(NEARBY, WRONG_YEAR)
    assert (result.status, result.sentence) == ("nearby", "It rose 23 basis points.")


def test_bad_format_counts_as_a_failed_try():
    result, writer = run("Sales were big.", GOOD)
    assert (result.status, result.first_try) == ("corrected", None)
    assert "three lines" in writer.corrections[1].problem
    assert run("Sales were big.", "Still big.")[0].status == "blocked"


def test_no_extra_tries_when_they_are_turned_off():
    result, writer = run(WRONG_NUMBER, extra_tries=0)
    assert (result.status, len(writer.corrections)) == ("blocked", 1)


def test_the_passage_that_holds_the_quote_is_the_source():
    result, _ = run(reply("Sales were $66,952 million.", number=3))
    assert (result.status, result.source.position) == ("answered", 2)


def test_a_passage_number_that_does_not_exist_is_handled():
    result, _ = run(reply("Sales were $66,952 million.", "made up", 40), extra_tries=0)
    assert result.status == "blocked"


def test_a_question_out_of_scope_stops_before_the_model():
    problem, writer = run(question="What was revenue?")
    assert isinstance(problem, ScopeProblem)
    assert writer.corrections == []


def test_steps_arrive_in_order():
    steps = []
    run(WRONG_NUMBER, GOOD, on_step=steps.append)
    assert steps == ["scope", "search", "rank", "write", "check", "write", "check"]


def test_time_is_recorded_for_each_step():
    result, _ = run(GOOD)
    assert set(result.seconds) == {"scope", "search", "rank", "write", "check"}


def test_an_error_from_the_model_is_passed_on():
    with pytest.raises(WriterError, match="not running"):
        run(WriterError("not running"))


def test_each_step_says_what_it_found():
    found = []
    result, _ = run(WRONG_NUMBER, GOOD, on_done=lambda step, what: found.append((step, what)))
    names = [step for step, _ in found]
    assert names == ["scope", "search", "rank", "write", "check", "write", "check"]
    [scope, candidates, ranked, _, first_checks, _, last_checks] = [what for _, what in found]
    assert scope == result.scope
    assert {c.passage.position for c in candidates} == {1, 2, 3}
    assert tuple(ranked) == result.read
    assert "fail" in [c.status for c in first_checks]
    assert tuple(last_checks) == result.checks


def test_a_problem_with_the_question_is_heard_as_what_scope_found():
    found = []
    problem, _ = run(question="What was revenue?", on_done=lambda *step: found.append(step))
    assert found == [("scope", problem)]
