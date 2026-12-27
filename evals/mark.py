"""Shows each text answer beside its quote and asks a person: right or wrong?

uv run python -m evals.mark evals/results/fresh-b.json evals/results/fresh-a.json
"""

import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from evals.run import summarize

GRADES = {"r": "right", "w": "wrong"}


def main() -> None:
    mark([Path(p) for p in sys.argv[1:]])


def mark(paths: Sequence[Path], ask: Callable[[str], str] = input) -> None:
    """Marks are saved after every answer, so it is fine to stop and carry on later."""
    for path in paths:
        saved = json.loads(path.read_text())
        waiting = [q for q in saved["questions"] if q["grade"] == "needs a person"]
        print(f"\n{path.stem}: {len(waiting)} answers to mark")
        for number, question in enumerate(waiting, start=1):
            print(f"\n{number}/{len(waiting)}  {question['question']}")
            print(f"Answer: {question['sentence']}")
            if question.get("quote"):
                print(f"Quote:  {question['quote']}")
            reply = _reply(ask)
            if reply == "q":
                return
            question.update(grade=GRADES[reply], marked_by="a person")
            saved["scores"] = summarize(saved["questions"])
            path.write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n")


def _reply(ask: Callable[[str], str]) -> str:
    while True:
        reply = ask("r = right, w = wrong, q = stop here: ").strip().lower()
        if reply in (*GRADES, "q"):
            return reply


if __name__ == "__main__":
    main()
