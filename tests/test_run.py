from evals.grade import Question
from evals.run import ask, keep_answers, summarize
from filingproof.answer.pipeline import Engine
from filingproof.config import Settings
from tests.fakes import empty_store, passage
from tests.tables import APPLE_2024
from tests.test_pipeline import GOOD, QUESTION, TABLE, FakeWriter, by_china

CHINA = Question(
    id=12,
    ticker="AAPL",
    fiscal_year=2024,
    question=QUESTION,
    answerable=True,
    expected_pattern=r"66,952",
    expected_value=66_952_000_000,
)


def engine(*replies):
    store = empty_store()
    text = "Greater China\nNet sales  $  66,952  $  72,559  $  74,200"
    store.save(APPLE_2024, [passage(1, text, table=TABLE)])
    writer = FakeWriter(*replies)
    writer.write_plain = writer.write
    return Engine(store=store, rank=by_china, writer=writer)


def test_the_checked_version_is_scored():
    result = ask(CHINA, "b", engine(GOOD), Settings())
    assert (result["grade"], result["status"], result["passage_found"]) == (
        "right",
        "answered",
        True,
    )
    assert result["checks"] == dict.fromkeys(["quote", "numbers", "unit", "year"], "pass")


def test_the_plain_version_uses_the_same_search():
    result = ask(CHINA, "a", engine("Sales were $66,952 million."), Settings())
    assert (result["grade"], result["status"], result["passage_found"]) == (
        "right",
        "answered",
        True,
    )
    assert ask(CHINA, "a", engine("NOT FOUND"), Settings())["status"] == "not_found"


def test_a_question_that_is_out_of_scope_is_a_refusal():
    unclear = CHINA.model_copy(update={"question": "What were sales?"})
    result = ask(unclear, "b", engine(), Settings())
    assert (result["status"], result["grade"]) == ("no_company", "refused, but there is an answer")


def test_summary():
    def one(grade, answerable=True, found=True, seconds=4.0):
        return dict(grade=grade, answerable=answerable, passage_found=found, seconds=seconds)

    scores = summarize(
        [
            one("right"),
            one("right", seconds=6.0),
            one("wrong", found=False),
            one("refused, but there is an answer"),
            one("needs a person"),
            one("right to refuse", answerable=False, found=False),
        ]
    )
    assert scores["passage_found"] == "4 of 5"
    assert scores["figures_right_of_those_shown"] == "2 of 3"
    assert scores["refused_with_no_answer"] == "1 of 1"
    assert scores["refused_with_an_answer"] == "1 of 5"
    assert scores["waiting_for_a_person"] == 1
    assert scores["typical_seconds"] == 4.0


def test_saved_answers_are_graded_again_and_follow_their_question():
    old = dict(id=3, question=QUESTION, sentence="Sales were $66,952 million.", grade="wrong")
    removed = dict(id=4, question="An old question?", sentence="Yes.", grade="right")
    marked = dict(
        id=5, question="Why?", sentence="Sales grew.", grade="right", marked_by="a person"
    )
    why = CHINA.model_copy(update={"id": 13, "question": "Why?", "expected_value": None})
    kept = keep_answers([old, removed, marked], [CHINA, why])
    assert [(r["id"], r["grade"]) for r in kept] == [(12, "right"), (13, "right")]
