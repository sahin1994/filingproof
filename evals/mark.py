"""Shows text answers one by one and asks a person: right or wrong?

    uv run python -m evals.mark evals/results/fresh-b.json evals/results/fresh-a.json

Give the files of both versions together. Their answers are mixed and unnamed, so the person
can't tell which version wrote which one.
"""

import json
import random
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from evals.grade import load_questions
from evals.run import summarize

GRADES = {"r": "right", "w": "wrong"}


def main() -> None:
    mark([Path(p) for p in sys.argv[1:]])


def mark(
    paths: Sequence[Path],
    ask: Callable[[str], str] = input,
    look_for: Mapping[int, str | None] | None = None,
) -> None:
    """Marks are saved after every answer, so it is fine to stop and carry on later."""
    runs = {path: json.loads(path.read_text()) for path in paths}
    if look_for is None:
        names = {run["set"] for run in runs.values()}
        look_for = {q.id: q.expected_pattern for name in names for q in load_questions(name)}
    waiting = [
        (path, question)
        for path, run in runs.items()
        for question in run["questions"]
        if question["grade"] == "needs a person"
    ]
    random.shuffle(waiting)
    waiting.sort(key=lambda item: item[1]["id"])  # answers to the same question stay together
    print(f"{len(waiting)} answers to mark")
    for number, (path, question) in enumerate(waiting, start=1):
        reply = _reply(
            ask,
            f"\n{number}/{len(waiting)}  {question['question']}\n"
            f"The filing says: {look_for.get(question['id'])}\n"
            f"Answer: {question['sentence']}\n",
        )
        if reply == "q":
            return
        question.update(grade=GRADES[reply], marked_by="a person")
        runs[path]["scores"] = summarize(runs[path]["questions"])
        path.write_text(json.dumps(runs[path], indent=1, ensure_ascii=False) + "\n")


def _reply(ask: Callable[[str], str], shown: str) -> str:
    while True:
        reply = ask(f"{shown}r = right, w = wrong, q = stop here: ").strip().lower()
        if reply in (*GRADES, "q"):
            return reply


if __name__ == "__main__":
    main()
