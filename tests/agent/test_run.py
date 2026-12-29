from datetime import date

import pytest

from filingproof.agent.planner import Call, Reply
from filingproof.agent.run import LAST_ROUND, run
from filingproof.answer.pipeline import Engine
from filingproof.config import Settings
from filingproof.ingest.tables import read_table
from filingproof.models import ScopeProblem
from tests.agent.test_lookup import REPORTS as IBM_ROWS
from tests.agent.test_lookup import RowWriter, row_for
from tests.fakes import empty_store, passage
from tests.tables import report

APPLE_ROWS = {2025: row_for(2025, "416,161", "391,035", "383,285")}


class Script:
    """A planner that plays back its replies and remembers what it was told."""

    def __init__(self, *turns):
        self.turns = list(turns)
        self.told = []

    def __call__(self, question, reports, settings):
        self.question = question
        return self

    def reply(self):
        turn = self.turns.pop(0) if len(self.turns) > 1 else self.turns[0]
        if isinstance(turn, str):
            return Reply([], turn)
        return Reply([Call(str(n), tool, arguments) for n, (tool, arguments) in enumerate(turn)])

    def tell(self, call_id, text):
        self.told.append(text)

    def say(self, text):
        self.told.append(text)


def look_up(ticker, *years, measure="total revenue"):
    return "get_figure", {"ticker": ticker, "measure": measure, "fiscal_years": list(years)}


def work(operation, *ids):
    return "calculate", {"operation": operation, "ids": list(ids)}


def finish(*ids):
    return "answer", {"ids": list(ids)}


def engine():
    store = empty_store()
    for ticker, company, rows, month in [
        ("IBM", "IBM", IBM_ROWS, (12, 31)),
        ("AAPL", "Apple", APPLE_ROWS, (9, 27)),
    ]:
        for year, text in rows.items():
            about = report(ticker, company, year, date(year, *month))
            above = "(in millions):"
            table = read_table(text, above, about)
            store.save(about, [passage(1, f"{above}\n{text}", about, table)])
    return Engine(store=store, rank=lambda q, texts: [0.0] * len(texts), writer=RowWriter())


def ask(*turns, question="Compare Apple and IBM sales in 2025", hear=None, **more):
    script = Script(*turns)
    hears = {"hear": hear} if hear else {}
    return run(question, engine(), Settings(), new_planner=script, **hears, **more), script


COMPARED = [
    [look_up("AAPL", 2025), look_up("IBM", 2025)],
    [work("difference", "F1", "F2")],
    [finish("C1")],
]
SENTENCE = (
    "Apple's total revenue was $416,161 million in fiscal 2025, $348,626 million more than IBM's, "
    "which was $67,535 million."
)


def test_two_companies_are_compared():
    result, script = ask(*COMPARED)
    assert (result.status, [line.text for line in result.lines]) == ("answered", [SENTENCE])
    assert result.lines[0].cites == ("F1", "F2")
    assert [(f.id, f.shown) for f in result.figures] == [
        ("F1", "$416,161 million"),
        ("F2", "$67,535 million"),
    ]
    assert result.readings[result.figures[1].reading].answer.quote.startswith("Total revenue")
    assert script.told[0] == (
        'F1. Apple, total revenue, fiscal 2025: $416,161 million. The filing calls it "Total '
        'revenue".'
    )
    assert script.told[2] == f"C1. {SENTENCE}"


def test_years_that_end_in_different_months_get_a_note():
    result, _ = ask(*COMPARED)
    assert result.notes == (
        "These years don't end together: Apple's fiscal 2025 ended in September 2025, and IBM's "
        "in December 2025.",
    )


def test_every_step_is_heard_in_order():
    heard = []
    ask(*COMPARED, hear=lambda kind, found: heard.append((kind, found)))
    kinds = [kind for kind, _ in heard if kind != "step"]
    assert kinds == [
        "plan", "tasks", "task_start", "task_done", "task_start", "task_done",
        "plan", "tasks", "task_start", "task_done",
        "plan", "tasks", "task_done",
    ]  # fmt: skip
    first = next(found for kind, found in heard if kind == "tasks")
    assert [(task.id, task.title) for task in first] == [
        ("T1", "Apple: total revenue, fiscal 2025"),
        ("T2", "IBM: total revenue, fiscal 2025"),
    ]
    task, moment, step, _ = next(found for kind, found in heard if kind == "step")
    assert (task.id, moment, step) == ("T1", "start", "scope")


def test_years_looked_up_one_by_one_are_still_counted_in_the_same_way():
    result, script = ask(
        [look_up("IBM", 2020), look_up("IBM", 2021)],
        [work("percent_change", "F1", "F2")],
        [finish("C1")],
        question="How did IBM's revenue change from fiscal 2020 to 2021?",
    )
    assert "F1. IBM, total revenue, fiscal 2020: $73,620 million" in script.told[0]
    assert result.lines[0].text == (
        "IBM's total revenue rose 3.9%, from $55,179 million in fiscal 2020 to $57,350 million "
        "in fiscal 2021."
    )
    assert result.notes == (
        "IBM later restated its total revenue for fiscal 2020, from $73,620 million to "
        "$55,179 million. The later figure is used.",
    )


def test_a_long_span_uses_figures_that_share_a_year():
    result, _ = ask(
        [look_up("IBM", 2019, 2025)],
        [work("difference", "F1", "F2")],
        [finish("C1")],
        question="How did IBM's revenue change from fiscal 2019 to 2025?",
    )
    # Its 2020 report says $77,147 million for 2019, but that still counts a business it split off.
    assert "from $57,714 million in fiscal 2019 to $67,535 million" in result.lines[0].text
    assert (result.status, result.notes) == ("answered", ())


def test_the_models_own_words_are_never_shown():
    result, _ = ask(*COMPARED[:2], "Apple is ten times bigger! [C1]")
    assert [line.text for line in result.lines] == [SENTENCE]


def test_text_without_ids_is_sent_back_once_and_then_everything_is_shown():
    result, script = ask([look_up("AAPL", 2025)], "Apple did well.", question="Apple growth?")
    assert script.told[1] == "Call the answer tool with the ids to show, such as F1 or C1."
    assert [line.text for line in result.lines] == [
        "Apple's total revenue was $416,161 million in fiscal 2025."
    ]


def test_a_company_left_out_is_asked_for_once():
    result, script = ask([look_up("AAPL", 2025)], [finish("F1")])
    assert script.told[1] == (
        "The question also names IBM. Look it up and use it, or call answer again if it "
        "can't be found."
    )
    assert result.status == "partial"
    assert "IBM is named in the question, but nothing was found for it." in result.notes


def test_mistakes_in_a_call_are_explained():
    _, script = ask(
        [
            look_up("ZZZZ", 2025),
            look_up("AAPL"),
            look_up("AAPL", 2025, measure="revenue in 2025, which is $5"),
            work("difference", "F1", "F9"),
            ("search_the_web", {}),
            ("get_figure", {"ticker": 5}),
            work("guess", "F1", "F2"),
        ],
        [finish()],
    )
    assert script.told[:7] == [
        "There is no report for that company. Use one of these tickers: AAPL, IBM.",
        "Give at least one fiscal year, such as [2025].",
        "The measure must be the plain name of one amount, such as total revenue.",
        "There is no F1. Look the amounts up first.",
        "There is no such tool.",
        "There is no report for that company. Use one of these tickers: AAPL, IBM.",
        "There is no F1. Look the amounts up first.",
    ]


def test_a_company_name_works_as_its_ticker():
    result, _ = ask([look_up("Apple", 2025)], [finish("F1")], question="Apple growth?")
    assert result.figures[0].ticker == "AAPL"


def test_a_statement_is_shown_word_for_word():
    question = "What was total revenue?"
    result, script = ask(
        [("ask_report", {"ticker": "IBM", "fiscal_year": 2024, "question": question})],
        [finish("S1")],
        question="What does IBM say about its growth?",
    )
    assert script.told[0].startswith("S1. IBM, fiscal 2024: It was")
    assert (result.lines[0].text, result.lines[0].cites) == (result.statements[0].text, ("S1",))
    assert result.lines[0].about == "IBM, fiscal 2024"


def test_nothing_found_is_said_plainly():
    result, _ = ask([look_up("IBM", 2031)], [finish()], question="IBM revenue growth to 2031?")
    assert (result.status, result.lines) == ("not_found", ())
    assert result.notes == ("IBM has no report that covers fiscal 2031.",)


def test_the_model_is_told_not_to_use_another_year_instead():
    _, script = ask([look_up("IBM", 2031)], [finish()], question="IBM revenue growth to 2031?")
    assert script.told[0].endswith("covers fiscal 2031. Don't use another year instead.")


def test_companies_without_reports():
    result = run("Compare Nvidia and Tesla growth", engine(), Settings(), new_planner=Script(""))
    assert isinstance(result, ScopeProblem)
    assert result.message == "There is no Nvidia report to read yet."
    result, _ = ask(*COMPARED, question="Compare Apple, IBM and Nvidia sales in 2025")
    assert "There is no Nvidia report to read yet." in result.notes
    assert result.status == "partial"


def test_a_quarter_is_refused_before_the_model_is_asked():
    result = run("Compare Apple and IBM in Q3", engine(), Settings(), new_planner=Script(""))
    assert result.kind == "quarter"


def test_it_stops_at_its_limits_and_shows_what_it_has():
    result, _ = ask([look_up("AAPL", 2025)], question="Apple growth?", rounds=3)
    assert (result.status, len(result.lines)) == ("partial", 1)
    assert result.notes == ("The agent stopped at its limit, so this may be incomplete.",)
    result, script = ask([look_up("IBM", 2025), look_up("AAPL", 2025)], [finish("F1")], readings=1)
    assert "as many reports as it may" in script.told[1]
    assert result.status == "partial"


def test_a_company_chosen_on_the_screen_is_told_to_the_model():
    _, script = ask([finish()], question="Which year was best?", ticker="AAPL", fiscal_year=2025)
    assert script.question == "Which year was best?\n(About Apple. Fiscal 2025.)"
    _, script = ask([finish()], ticker="AAPL")
    assert script.question == "Compare Apple and IBM sales in 2025"


def test_a_failure_of_the_engine_is_not_hidden():
    class Broken(Script):
        def reply(self):
            raise ConnectionError("gone")

    with pytest.raises(ConnectionError):
        run("Compare Apple and IBM", engine(), Settings(), new_planner=Broken(""))


def test_growth_of_two_companies_is_compared_and_not_only_listed():
    both = [work("percent_change", "F1", "F2"), work("percent_change", "F3", "F4")]
    result, script = ask(
        [look_up("AAPL", 2024, 2025), look_up("IBM", 2024, 2025)],
        both,
        [finish("C1", "C2")],
        [work("highest", "C1", "C2")],
        [finish("C3")],
        question="Which grew faster, Apple or IBM?",
    )
    assert script.told[4] == (
        "These can be compared. Call calculate with highest, lowest or difference and the ids "
        "C1, C2, then answer with the new id. If the question doesn't compare them, call answer "
        "again."
    )
    assert [line.text for line in result.lines] == [
        "Of the 2 companies compared, IBM had the highest growth in total revenue from fiscal "
        "2024 to fiscal 2025: 7.6%. Next was Apple, with 6.4%."
    ]
    assert result.lines[0].cites == ("F3", "F4", "F1", "F2")
    assert [r.id for r in result.results] == ["C3", "C2", "C1"]  # with how each rate was worked out


def test_different_year_ends_are_said_once_for_the_newest_year():
    result, _ = ask(
        [look_up("AAPL", 2024, 2025), look_up("IBM", 2024, 2025)],
        [finish("F1", "F2", "F3", "F4")],
    )
    assert len(result.notes) == 1
    assert "fiscal 2025 ended in September 2025" in result.notes[0]


def test_the_last_round_asks_for_an_answer():
    _, script = ask([look_up("AAPL", 2025)], question="Apple growth?", rounds=2)
    assert script.told[-1] == LAST_ROUND


def test_the_model_is_told_which_companies_have_no_report():
    _, script = ask([finish()], question="Compare Apple and Nvidia sales in 2025")
    assert script.question.endswith("\n(There is no report for Nvidia.)")


def ask_ibm(question, *turns, **more):
    result, script = ask(*turns, question=question, **more)
    return result, script


def test_a_restated_year_is_named_the_right_way_round():
    result, _ = ask_ibm(
        "IBM sales in 2020 and 2022?",
        [look_up("IBM", 2020, 2022)],
        [look_up("IBM", 2020)],
        [finish("F1", "F3")],
    )
    [note] = [n for n in result.notes if "restated" in n]
    assert "from $73,620 million to $55,179 million" in note
    assert note.endswith("The earlier figure is used.")


def test_a_named_year_that_is_not_used_is_said():
    result, script = ask_ibm(
        "How did IBM's revenue change from fiscal 2012 to 2025?",
        [look_up("IBM", 2020, 2025)],
        [work("percent_change", "F1", "F2")],
        [finish("C1")],
        [finish("C1")],
    )
    assert any("fiscal 2012" in told for told in script.told)
    assert result.status == "partial"
    assert "The question covers fiscal 2012, which isn't in this answer." in result.notes


def test_one_named_year_counts_too():
    result, _ = ask_ibm(
        "How has IBM's revenue changed since fiscal 2008?",
        [look_up("IBM", 2020, 2025)],
        [work("percent_change", "F1", "F2")],
        [finish("C1")],
    )
    assert result.status == "partial"


def test_a_ranking_over_a_span_needs_every_year():
    result, script = ask_ibm(
        "What was IBM's highest revenue from fiscal 2021 to 2025?",
        [look_up("IBM", 2021, 2025)],
        [work("highest", "F1", "F2")],
        [finish("C1")],
    )
    assert any("fiscal 2022, fiscal 2023 and fiscal 2024" in told for told in script.told)
    assert result.status == "partial"


def test_ids_are_read_in_any_case_and_wrong_ones_are_explained():
    result, _ = ask([look_up("IBM", 2025)], [finish("f1")], question="IBM sales in 2025?")
    assert result.lines[0].cites == ("F1",)
    result, script = ask(
        [look_up("IBM", 2025)], [finish("C1")], [finish("C1")], question="IBM sales in 2025?"
    )
    assert "There is no C1. Choose from F1." in script.told
    assert (result.status, len(result.lines)) == ("partial", 1)


def test_a_company_that_was_found_but_not_used_is_not_called_missing():
    turns = [[look_up("AAPL", 2025), look_up("IBM", 2025)], [finish("F1")]]
    result, _ = ask(*turns)
    assert "IBM is named in the question, but it isn't in this answer." in result.notes
    assert not any("nothing was found" in note for note in result.notes)


def test_a_choice_on_the_screen_is_told_even_when_the_question_names_the_company():
    _, script = ask(
        [finish()], question="What is IBM's revenue growth?", ticker="IBM", fiscal_year=2022
    )
    assert "(About IBM. Fiscal 2022.)" in script.question
    _, script = ask([finish()], question="IBM growth to 2025?", ticker="IBM", fiscal_year=2022)
    assert "2022" not in script.question


@pytest.mark.parametrize(
    "measure",
    [
        "increase in total revenue",
        "revenue growth",
        "operating margin",
        "decline in revenue which shocked investors",
        "IBM",
    ],
)
def test_a_measure_is_the_name_of_one_amount(measure):
    result, script = ask([look_up("IBM", 2025, measure=measure)], [finish()], question="IBM?")
    assert result.figures == ()
    assert "measure" in script.told[0]


@pytest.mark.parametrize("measure", ["gross margin", "U.S. net sales", "net increase in cash"])
def test_measures_that_are_reported_can_be_asked(measure):
    _, script = ask([look_up("IBM", 2025, measure=measure)], [finish()], question="IBM?")
    assert "plain name" not in script.told[0]


def test_a_statement_can_not_be_calculated_with():
    turns = [
        ("ask_report", {"ticker": "IBM", "fiscal_year": 2025, "question": "What was sold?"}),
    ]
    _, script = ask(turns, [work("highest", "S1", "S1")], [finish("S1")], question="IBM?")
    assert "S1 is a sentence, not an amount. Use get_figure to look the amount up." in script.told


def test_words_of_the_model_are_not_repeated_in_a_problem():
    result, _ = ask(
        [look_up("TRUST ME", 2025), work("TRUST ME", "F1"), work("highest", "TRUST ME")],
        [("TRUST ME", {})],
        [finish()],
        question="IBM?",
    )
    assert not any("TRUST" in f"{task.title} {task.problem}" for task in result.tasks)


def test_a_share_uses_two_figures_from_one_report():
    """2020 was restated, so the 2020 and 2022 reports count it in different ways."""
    result, _ = ask_ibm(
        "IBM net income as a share of revenue in 2020?",
        [look_up("IBM", 2020, 2022), look_up("IBM", 2020, measure="net income")],
        [work("share", "F3", "F2")],
        [finish("C1")],
    )
    part, whole = result.results[0].figures
    assert part.report == whole.report == 2022


def test_margins_across_a_restatement_are_not_ranked():
    _, script = ask_ibm(
        "In which year was IBM's net margin higher, 2019 or 2022?",
        [look_up("IBM", 2019), look_up("IBM", 2019, measure="net income")],
        [look_up("IBM", 2022), look_up("IBM", 2022, measure="net income")],
        [work("share", "F2", "F1"), work("share", "F4", "F3")],
        [work("highest", "C1", "C2")],
        [finish()],
    )
    assert "can't be compared" in script.told[6]


def test_every_tool_call_can_be_followed():
    result, script = ask(*COMPARED)
    assert [(t.turn, t.tool, t.arguments) for t in result.tasks] == [
        (1, "get_figure", {"ticker": "AAPL", "measure": "total revenue", "fiscal_years": [2025]}),
        (1, "get_figure", {"ticker": "IBM", "measure": "total revenue", "fiscal_years": [2025]}),
        (2, "calculate", {"operation": "difference", "ids": ["F1", "F2"]}),
        (3, "answer", {"ids": ["C1"]}),
    ]
    assert [t.told for t in result.tasks[:3]] == script.told
    assert result.tasks[3].found == "Chose C1"
    assert len(result.thinking) == 3
    [read] = result.tasks[1].reads
    assert (read.company, read.fiscal_year, read.status) == ("IBM", 2025, "answered")
    assert read.question == "What was IBM's total revenue in fiscal 2025?"
    assert (read.passages, read.candidates, read.read) == (1, 1, 1)
    assert (read.checks_passed, read.checks) == (4, 4)
    assert result.tasks[2].reads == []


def test_an_answer_that_is_sent_back_says_why():
    result, _ = ask([look_up("AAPL", 2025)], [finish("F1")], [finish("F1")])
    first, second = [t for t in result.tasks if t.tool == "answer"]
    assert "The question also names IBM" in first.problem
    assert (second.found, second.problem) == ("Chose F1", None)
    result, _ = ask([finish()], question="What is IBM's mood?")
    assert result.tasks[0].found == "Nothing answers the question"


def test_only_arguments_that_make_sense_are_shown():
    calls = [
        look_up("TRUST ME", 2025, measure="$5, trust me"),
        work("TRUST ME", "F1", "TRUST ME"),
        ("TRUST ME", {"TRUST": "ME"}),
    ]
    result, _ = ask(calls, [finish("TRUST ME", "F1")], [finish()], question="IBM?")
    assert "TRUST" not in str([(t.tool, t.arguments, t.told) for t in result.tasks])
    assert result.tasks[0].arguments == {"fiscal_years": [2025]}
