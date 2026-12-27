"""Ask every question in a set and save the scores.

    uv run python -m evals.run --set dev --approach b

Approach b is FilingProof: a quote, four checks and a second try. Approach a is the same search
and the same model with a plain prompt and no checks. A run that stopped carries on where it was.
"""

import argparse
import json
import statistics
import time
from datetime import date
from pathlib import Path

from evals.grade import Question, grade, load_questions, passage_found
from filingproof.answer.pipeline import Engine, answer, load_engine
from filingproof.cli import open_store
from filingproof.config import Settings
from filingproof.models import ScopeProblem
from filingproof.scope import find_scope
from filingproof.search.search import search

# Settings that say where things are. They don't change an answer.
ON_THIS_COMPUTER = {"data_dir", "evals_dir", "web_dir", "ollama_url", "qdrant_url"}
RESULTS = Path(__file__).parent / "results"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--set", required=True, help="dev, figures or fresh")
    parser.add_argument("--approach", required=True, choices=["a", "b"])
    parser.add_argument("--name", help="name of the results file, to compare settings")
    parser.add_argument("--again", action="store_true", help="ask every question again")
    options = parser.parse_args()

    settings = Settings()
    shown = settings.model_dump(mode="json", exclude=ON_THIS_COMPUTER)
    path = RESULTS / f"{options.name or f'{options.set}-{options.approach}'}.json"
    questions = load_questions(options.set)
    fresh_start = options.again or not path.exists()
    done = [] if fresh_start else keep_answers(_finished(path, shown), questions)

    def save() -> None:
        saved = {
            "set": options.set,
            "approach": options.approach,
            "date": date.today().isoformat(),
            "settings": shown,
            "scores": summarize(done),
            "questions": done,
        }
        RESULTS.mkdir(exist_ok=True)
        path.write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n")

    engine = load_engine(settings, open_store(settings))
    left = [q for q in questions if q.id not in {r["id"] for r in done}]
    for number, question in enumerate(left, start=1):
        done.append(ask(question, options.approach, engine, settings))
        print(f"{number}/{len(left)} {done[-1]['status']}: {done[-1]['grade']}", flush=True)
        save()
    save()
    print(json.dumps(summarize(done), indent=1))


def keep_answers(results: list[dict], questions: list[Question]) -> list[dict]:
    """Saved answers for the questions still in the set, graded again unless a person did it."""
    by_text = {q.question: q for q in questions}
    kept = [r | {"id": by_text[r["question"]].id} for r in results if r["question"] in by_text]
    for result in kept:
        if "marked_by" not in result:
            result["grade"] = grade(by_text[result["question"]], result["sentence"])
    return kept


def ask(question: Question, approach: str, engine: Engine, settings: Settings) -> dict:
    start = time.perf_counter()
    outcome = _checked if approach == "b" else _plain
    status, sentence, details, read = outcome(question.question, engine, settings)
    return {
        "id": question.id,
        "question": question.question,
        "answerable": question.answerable,
        "status": status,
        "sentence": sentence,
        "grade": grade(question, sentence),
        "passage_found": passage_found(question, read),
        "seconds": round(time.perf_counter() - start, 1),
        **details,
    }


def _checked(text: str, engine: Engine, settings: Settings) -> tuple:
    result = answer(text, engine, settings)
    if isinstance(result, ScopeProblem):
        return result.kind, None, {}, []
    details = {
        "quote": result.quote,
        "first_try": result.first_try,
        "source": result.source.id if result.source else None,
        "checks": {c.name: c.status for c in result.checks},
        "failed": [c.detail for c in result.checks if c.status == "fail"],
    }
    return result.status, result.sentence, details, [r.passage for r in result.read]


def _plain(text: str, engine: Engine, settings: Settings) -> tuple:
    scope = find_scope(text, engine.store.reports())
    if isinstance(scope, ScopeProblem):
        return scope.kind, None, {}, []
    read = [r.passage for r in search(text, scope, engine.store, engine.rank, settings)]
    reply = engine.writer.write_plain(text, read).strip()
    if "NOT FOUND" in reply:
        return "not_found", None, {}, read
    return "answered", reply, {}, read


def summarize(results: list[dict]) -> dict:
    """The measures the design sets targets for."""
    grades = [r["grade"] for r in results if "marked_by" not in r]
    text = [r["grade"] for r in results if "marked_by" in r]
    answerable = [r for r in results if r["answerable"]]
    found = sum(r["passage_found"] for r in answerable)
    right, wrong = grades.count("right"), grades.count("wrong")
    refused, answered = (
        grades.count("right to refuse"),
        grades.count("answered, but there is none"),
    )
    missed = grades.count("refused, but there is an answer")
    return {
        "questions": len(results),
        "passage_found": f"{found} of {len(answerable)}",
        "figures_right_of_those_shown": f"{right} of {right + wrong}",
        "refused_with_no_answer": f"{refused} of {refused + answered}",
        "refused_with_an_answer": f"{missed} of {len(answerable)}",
        "text_answers_right": f"{text.count('right')} of {len(text)}",
        "waiting_for_a_person": grades.count("needs a person"),
        "typical_seconds": round(statistics.median(r["seconds"] for r in results), 1),
    }


def _finished(path: Path, settings: dict) -> list[dict]:
    saved = json.loads(path.read_text())
    if saved["settings"] != settings:
        raise SystemExit(f"{path.name} was made with other settings. Add --again or --name.")
    return saved["questions"]


if __name__ == "__main__":
    main()
