from filingproof.config import Settings
from filingproof.models import Scope
from filingproof.search.search import QUESTION_PREFIX, merge, search
from tests.fakes import embed, empty_store, passage
from tests.tables import APPLE_2024

SCOPE = Scope(ticker="AAPL", fiscal_year=2024, years=(2024,))
TEXTS = [
    "Lawsuit filed in court.",
    "China sales fell.",
    "Risk from tax law.",
    "Assets and more assets.",
    "Sales by segment. Greater China 66,952",
]


def store():
    filled = empty_store()
    filled.save(APPLE_2024, [passage(n, text) for n, text in enumerate(TEXTS, start=1)])
    return filled


def by_length(question, texts):
    return [float(len(text)) for text in texts]


def run(question, rank=by_length, **changes):
    return search(question, SCOPE, store(), rank, Settings(**changes))


def positions(ranked):
    return [r.passage.position for r in ranked]


def test_merge_rewards_passages_found_by_both():
    assert merge([["a", "b"], ["b", "c"]])[0] == "b"


def test_merge_of_one_list_keeps_its_order():
    assert merge([["c", "a", "b"]]) == ["c", "a", "b"]


def test_both_searches_are_used():
    best = run("Sales in China 66,952", rerank=False)[0]
    assert best.passage.position == 5
    assert (best.meaning_rank is not None, best.keyword_rank) == (True, 1)


def test_keyword_search_finds_an_exact_figure():
    assert positions(run("66,952", search_by="keyword", rerank=False))[0] == 5


def test_keyword_search_leaves_out_passages_that_share_no_word():
    ranked = run("66,952", search_by="keyword", rerank=False)
    assert positions(ranked) == [5]


def test_search_by_one_method_skips_the_other():
    assert {r.keyword_rank for r in run("China", search_by="meaning")} == {None}
    assert {r.meaning_rank for r in run("China", search_by="keyword")} == {None}


def test_ranking_puts_the_highest_score_first():
    ranked = run("China sales")
    scores = [r.score for r in ranked]
    assert scores == sorted(scores, reverse=True)
    assert ranked[0].passage.position == 5


def test_ranking_off_keeps_the_merged_order():
    def fail(question, texts):
        raise AssertionError("the ranker should not run")

    assert positions(run("China sales", rank=fail, rerank=False))[0] in (2, 5)


def test_returns_only_the_number_to_read():
    assert len(run("China sales", passages_read=2)) == 2


def test_the_embedding_model_gets_its_question_prefix():
    seen = []
    filled = store()
    filled.embed = lambda texts: seen.extend(texts) or embed(texts)
    search("China sales", SCOPE, filled, by_length, Settings())
    assert seen == [QUESTION_PREFIX + "China sales"]
