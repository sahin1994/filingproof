import json

from fastapi.testclient import TestClient

from filingproof.api.app import create_app
from filingproof.api.ask import Desk
from filingproof.config import Settings
from tests.agent.test_run import COMPARED, SENTENCE, Script, engine, finish, look_up


def ask(*turns, question="Compare Apple and IBM sales in 2025", **more):
    loaded = engine()
    script = Script(*turns)
    desk = Desk(loaded, Settings(), lambda settings: loaded.writer, new_planner=script)
    page = TestClient(create_app(desk), base_url="http://localhost")
    reply = page.post("/api/ask", json={"question": question, **more})
    assert reply.status_code == 200, reply.text
    return [json.loads(line) for line in reply.text.splitlines()]


def test_a_comparison_takes_the_agents_path():
    lines = ask(*COMPARED)
    assert lines[0] == {"type": "path", "path": "agent", "why": "It compares companies."}
    assert lines[1] == {"type": "start", "step": "plan"}
    assert [task["title"] for task in lines[2]["tasks"]] == [
        "Apple: total revenue, fiscal 2025",
        "IBM: total revenue, fiscal 2025",
    ]
    assert lines[-1]["type"] == "report"


def test_the_steps_of_a_reading_say_which_task_they_belong_to():
    lines = ask(*COMPARED)
    steps = [line for line in lines if line["type"] in ("start", "done") and "task" in line]
    assert {line["task"] for line in steps} == {"T1", "T2"}
    scope = next(line for line in steps if line.get("scope"))
    assert (scope["task"], scope["scope"]["company"], scope["scope"]["passages"]) == (
        "T1",
        "Apple",
        1,
    )
    done = [line["task"] for line in lines if line["type"] == "task_done"]
    assert [(task["id"], task["found"], task["problem"]) for task in done] == [
        ("T1", "$416,161 million", None),
        ("T2", "$67,535 million", None),
        ("T3", "$348,626 million", None),
        ("T4", "Chose C1", None),
    ]


def test_the_report_leads_from_the_answer_to_the_filing():
    report = ask(*COMPARED)[-1]["report"]
    [line] = report["lines"]
    assert (line["text"], line["cites"], line["result"]) == (SENTENCE, ["F1", "F2"], "C1")
    ibm = next(f for f in report["figures"] if f["id"] == "F2")
    reading = next(r for r in report["readings"] if r["id"] == ibm["reading"])
    quoted = reading["text"][slice(*reading["highlight"])]
    assert ibm["cell"] in quoted.replace("$  ", "$")
    [result] = report["results"]
    assert result["sentence"] == SENTENCE
    assert result["formula"].endswith("= $348,626 million")
    assert report["settings"]["model"] == "ornith:9b"


def test_the_path_can_be_chosen():
    lines = ask([look_up("AAPL", 2025)], [finish("F1")], question="Apple sales?", path="agent")
    assert lines[0] == {"type": "path", "path": "agent", "why": "You chose it."}
    lines = ask([finish()], path="one")
    assert (lines[0]["path"], lines[-1]["kind"]) == ("one", "many_companies")


def test_a_company_without_reports_ends_at_once():
    lines = ask([finish()], question="Compare Nvidia and Intel growth")
    assert lines[-1]["type"] == "problem"
    assert lines[-1]["message"].startswith("There is no")


def test_words_of_the_planning_model_never_reach_the_browser():
    lines = ask(*COMPARED[:2], "IBM is a wonderful company. [C1]")
    assert "wonderful" not in json.dumps(lines)
    assert lines[-1]["report"]["lines"][0]["text"] == SENTENCE
