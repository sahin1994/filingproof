from filingproof.api.agent_shapes import show_report
from tests.agent.test_run import ask, finish


def test_the_doubt_about_a_statement_is_sent():
    look = ("ask_report", {"ticker": "IBM", "fiscal_year": 2025, "question": "What was sold?"})
    result, _ = ask([look], [finish("S1")], question="IBM?")
    [statement] = result.statements
    doubtful = statement.model_copy(update={"doubt": "No unit."})
    object.__setattr__(result, "statements", (doubtful,))
    assert show_report(result).statements[0].doubt == "No unit."


def test_the_tool_calls_are_sent():
    look = ("get_figure", {"ticker": "IBM", "measure": "total revenue", "fiscal_years": [2025]})
    result, _ = ask([look], [finish("F1")], question="IBM?")
    shown = show_report(result).model_dump(mode="json")
    first, last = shown["tasks"]
    assert first["arguments"]["ticker"] == "IBM"
    assert first["told"].startswith("F1. IBM, total revenue")
    assert first["reads"][0]["checks_passed"] == 4
    assert (last["tool"], last["turn"], len(shown["thinking"])) == ("answer", 2, 2)
