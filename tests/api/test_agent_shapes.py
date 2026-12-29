from filingproof.api.agent_shapes import show_report
from tests.agent.test_run import ask, finish


def test_the_doubt_about_a_statement_is_sent():
    look = ("ask_report", {"ticker": "IBM", "fiscal_year": 2025, "question": "What was sold?"})
    result, _ = ask([look], [finish("S1")], question="IBM?")
    [statement] = result.statements
    doubtful = statement.model_copy(update={"doubt": "No unit."})
    object.__setattr__(result, "statements", (doubtful,))
    assert show_report(result).statements[0].doubt == "No unit."
