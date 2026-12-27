import json

from evals.mark import mark


def result(id, grade="needs a person", **more):
    return dict(
        id=id,
        question=f"Question {id}?",
        answerable=True,
        sentence="Sales grew.",
        quote="Sales grew",
        grade=grade,
        passage_found=True,
        seconds=4.0,
        **more,
    )


def save(path, *results):
    path.write_text(json.dumps({"scores": {}, "questions": list(results)}))
    return path


def test_only_text_answers_are_shown_and_marks_are_saved(tmp_path, capsys):
    path = save(tmp_path / "fresh-b.json", result(1), result(2, grade="right"), result(3))
    replies = iter(["r", "w"])
    mark([path], ask=lambda prompt: next(replies))
    saved = json.loads(path.read_text())
    assert [q["grade"] for q in saved["questions"]] == ["right", "right", "wrong"]
    assert [q.get("marked_by") for q in saved["questions"]] == ["a person", None, "a person"]
    assert saved["scores"]["text_answers_right"] == "1 of 2"
    assert saved["scores"]["figures_right_of_those_shown"] == "1 of 1"
    assert "Sales grew" in capsys.readouterr().out


def test_stopping_halfway_keeps_the_marks_so_far(tmp_path):
    path = save(tmp_path / "fresh-b.json", result(1), result(2))
    replies = iter(["what?", "r", "q"])
    mark([path], ask=lambda prompt: next(replies))
    grades = [q["grade"] for q in json.loads(path.read_text())["questions"]]
    assert grades == ["right", "needs a person"]
