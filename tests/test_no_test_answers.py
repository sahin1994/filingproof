from pathlib import Path


def test_app_code_never_mentions_the_test_answers():
    files = list(Path("src").rglob("*.py"))
    assert files
    assert [p for p in files if "eval_only" in p.read_text()] == []
