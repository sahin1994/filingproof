from evals.report import make_report


def run(found, right, typical, questions=()):
    scores = {
        "questions": 60,
        "passage_found": f"{found} of 45",
        "figures_right_of_those_shown": f"{right} of 30",
        "refused_with_no_answer": "14 of 15",
        "refused_with_an_answer": "2 of 45",
        "text_answers_right": "0 of 0",
        "waiting_for_a_person": 13,
        "typical_seconds": typical,
    }
    settings = {"model": "ornith:9b", "candidates": 50, "read": 8}
    return {"date": "2026-12-27", "settings": settings, "scores": scores, "questions": questions}


FAILURE = dict(
    id=5,
    question="How many shares?",
    grade="wrong",
    status="answered",
    sentence="It bought 5 shares.",
    passage_found=False,
    failed=[],
)


def test_each_target_is_shown_as_met_or_missed():
    runs = {"fresh-a": run(40, 20, 3.0), "fresh-b": run(42, 27, 4.1, [FAILURE])}
    report = make_report(runs)
    assert "| 90% | 93% (42 of 45) | **89% (40 of 45)** |" in report
    assert "| **90% (27 of 30)** | **67% (20 of 30)** |" in report
    assert "missed" in report.lower()


def test_every_failure_is_listed():
    report = make_report({"fresh-b": run(42, 27, 4.1, [FAILURE])})
    assert "How many shares?" in report
    assert "It bought 5 shares." in report


def test_answers_waiting_for_a_person_are_counted():
    assert "13 text answers are waiting" in make_report({"fresh-b": run(42, 27, 4.1)})


def test_says_the_figure_set_is_not_blind_and_what_was_left_out():
    page = make_report({"figures-b": run(42, 27, 4.1), "fresh-b": run(42, 27, 4.1)})
    fresh, figures = page.split("## Figure questions")
    assert "isn't a blind test" in figures
    assert "ConocoPhillips" in figures and "IBM" in figures
    assert "blind" not in fresh.split("## 60 fresh questions")[1]


def test_says_who_refused():
    refusals = [
        FAILURE | {"grade": "right to refuse", "sentence": None, "status": status, "checks": checks}
        for status, checks in [
            ("no_report", {}),
            ("many_companies", {}),
            ("not_found", {}),
            ("not_found", {}),
            ("blocked", {"quote": "fail"}),
            ("blocked", {}),
        ]
    ]
    page = make_report({"fresh-b": run(42, 27, 4.1, refusals)})
    assert "| Rules that choose the report | 2 |" in page
    assert "| The model found no answer | 2 |" in page
    assert "| The checks blocked the answer | 1 |" in page
    assert "| The model's reply had no quote to check | 1 |" in page


def test_the_agent_has_scores_of_its_own():
    scores = {"steps_right": "30 of 40", "refused_with_no_answer": "8 of 8", "steps_seconds": 14.0}
    failure = {
        "question": "Which grew?",
        "grade": "wrong",
        "sentence": "IBM.",
        "status": "answered",
    }
    settings = {"model": "ornith:9b"}
    steps = {"date": "2026-12-29", "settings": settings, "scores": scores, "questions": [failure]}
    page = make_report({"steps-b": steps})
    assert "| Right from start to finish | 75% | 75% (30 of 40) |" in page
    assert "| Which grew? | Wrong | IBM. | not measured |" in page
    assert "Questions refused by" not in page
