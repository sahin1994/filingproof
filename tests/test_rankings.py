import json
from pathlib import Path

from filingproof.api.effect import load_rankings, still_found
from filingproof.config import SearchChoices

EVALS = Path("evals")


def test_saved_rankings_agree_with_the_real_run():
    rankings = load_rankings(EVALS)
    real = json.loads((EVALS / "results/dev-b.json").read_text())["questions"]
    found = {r.id for r in rankings if still_found(r, SearchChoices())}
    assert len(rankings) == 24
    assert found == {q["id"] for q in real if q["passage_found"]}
