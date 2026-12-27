import pytest
from pydantic import ValidationError

from filingproof.config import Settings


def test_defaults_are_the_tested_setup():
    s = Settings()
    assert (s.search_by, s.candidates, s.rerank, s.passages_read) == ("both", 50, True, 8)
    assert (s.model, s.extra_tries, s.show_nearby) == ("ornith:9b", 1, True)


def test_out_of_range_settings_are_refused():
    with pytest.raises(ValidationError):
        Settings(passages_read=0)
    with pytest.raises(ValidationError):
        Settings(candidates=500)


def test_settings_can_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("FILINGPROOF_PASSAGES_READ", "5")
    assert Settings().passages_read == 5
