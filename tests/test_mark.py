import json

from evals.mark import mark


def result(id, grade="needs a person", **more):
    return {
        "id": id,
        "question": f"Question {id}?",
        "answerable": True,
        "sentence": "Sales grew.",
        "quote": "Sales grew",
        "grade": grade,
        "passage_found": True,
        "seconds": 4.0,
        **more,
    }


def save(path, *results):
    path.write_text(json.dumps({"set": "fresh", "scores": {}, "questions": list(results)}))
    return path


def read(path):
    return json.loads(path.read_text())


def test_only_text_answers_are_marked_and_saved(tmp_path):
    path = save(tmp_path / "fresh-b.json", result(1), result(2, grade="right"), result(3))
    mark([path], ask=lambda prompt: "r", look_for={1: "sales grew", 3: "sales grew"})
    saved = read(path)
    assert [q["grade"] for q in saved["questions"]] == ["right", "right", "right"]
    assert [q.get("marked_by") for q in saved["questions"]] == ["a person", None, "a person"]
    assert saved["scores"]["text_answers_right"] == "2 of 2"
    assert saved["scores"]["figures_right_of_those_shown"] == "1 of 1"


def test_the_person_cannot_see_which_version_wrote_an_answer(tmp_path):
    first = save(tmp_path / "fresh-b.json", result(1, sentence="It rose."))
    second = save(tmp_path / "fresh-a.json", result(1, sentence="It fell.", quote=None))
    prompts = []

    def ask(prompt):
        prompts.append(prompt)
        return "r" if "It rose." in prompt else "w"

    mark([first, second], ask=ask, look_for={1: "sales grew"})
    assert read(first)["questions"][0]["grade"] == "right"
    assert read(second)["questions"][0]["grade"] == "wrong"
    assert not any("fresh-" in p or "Quote" in p for p in prompts)  # only one version has quotes


def test_the_words_to_look_for_are_shown(tmp_path):
    path = save(tmp_path / "fresh-b.json", result(1))
    prompts = []
    mark([path], ask=lambda prompt: prompts.append(prompt) or "r", look_for={1: "sales grew"})
    assert "sales grew" in prompts[0]


def test_stopping_halfway_keeps_the_marks_so_far(tmp_path):
    path = save(tmp_path / "fresh-b.json", result(1), result(2))
    replies = iter(["what?", "r", "q"])
    mark([path], ask=lambda prompt: next(replies), look_for={1: "a", 2: "b"})
    grades = [q["grade"] for q in read(path)["questions"]]
    assert sorted(grades) == ["needs a person", "right"]
