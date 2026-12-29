"""Writes docs/results.md from the saved scores.

uv run python -m evals.report
"""

import json
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

from evals.run import RESULTS

REPORT = Path("docs/results.md")
ABOUT = json.loads((RESULTS.parent / "about.json").read_text())  # the screens read it too
SETS = {name: ABOUT["sets"][name] for name in ("fresh", "steps", "figures")}
WHO_REFUSED = [
    "Rules that choose the report",
    "The model found no answer",
    "The checks blocked the answer",
    "The model's reply had no quote to check",
]
FOUND = {True: "yes", False: "no", None: "not measured"}  # the agent reads several reports
BAD = {"wrong", "refused, but there is an answer", "answered, but there is none"}


def main() -> None:
    runs = {path.stem: json.loads(path.read_text()) for path in sorted(RESULTS.glob("*.json"))}
    REPORT.write_text(make_report(runs))
    print(f"Wrote {REPORT}")


def make_report(runs: Mapping[str, Mapping]) -> str:
    parts = [
        "# Results",
        "This page is written by `python -m evals.report` from the files in "
        "[`evals/results`](../evals/results). FilingProof is approach B. Approach A uses the same "
        "search and the same model, with a plain prompt and no checks. "
        "**Bold** marks a missed target. For both, a figure counts as right if any figure the "
        "answer gives for the year is right. That favours the plain prompt a little, because its "
        "answers are longer.",
    ]
    for name, about in SETS.items():
        if f"{name}-b" in runs:
            parts += [f"## {about['title']}", _table(runs[f"{name}-b"], runs.get(f"{name}-a"))]
            parts += [about["note"]]
            parts += [_about(runs[f"{name}-b"])]
            if name != "steps":
                parts += [_refusals(runs[f"{name}-b"], runs.get(f"{name}-a"))]
    if "fresh-b-10" in runs and "fresh-b" in runs:
        parts += ["## 10 passages from each search instead of 50"]
        parts += [_table(runs["fresh-b-10"], runs["fresh-b"], ("10", "50"))]
    for name, about in SETS.items():
        if f"{name}-b" in runs:
            title = about["title"]
            parts += [f"## Every failure: {title[0].lower()}{title[1:]}"]
            parts += [_failures(runs[f"{name}-b"]["questions"])]
    return "\n\n".join(parts) + "\n"


def _table(first: Mapping, second: Mapping | None, names=("FilingProof", "Plain prompt")) -> str:
    columns = [first] + ([second] if second else [])
    lines = [
        f"| Measure | Target | {' | '.join(names[: len(columns)])} |",
        "|---|---|" + "---|" * len(columns),
    ]
    for target in ABOUT["targets"]:
        cells = [_cell(run["scores"].get(target["measure"], "0 of 0"), target) for run in columns]
        if any(cell != "none" for cell in cells):
            lines.append(f"| {target['name']} | {target['shown']} | {' | '.join(cells)} |")
    return "\n".join(lines)


def _cell(score: str | float, target: Mapping) -> str:
    """A share such as "41 of 45", or a time in seconds. Bold when the target is missed."""
    if isinstance(score, str):
        part, whole = (int(n) for n in score.split(" of "))
        if not whole:
            return "none"
        value, text = part / whole, f"{part / whole:.0%} ({score})"
    else:
        value, text = score, f"{score} s"
    met = value >= target.get("at_least", 0) and value < target.get("under", float("inf"))
    return text if met else f"**{text}**"


def _refusals(first: Mapping, second: Mapping | None) -> str:
    """Who said no, whether that was right or not."""
    counts = [
        Counter(_who_refused(q) for q in run["questions"] if q["sentence"] is None)
        for run in ([first, second] if second else [first])
    ]
    names = " | ".join(["FilingProof", "Plain prompt"][: len(counts)])
    lines = [f"| Questions refused by | {names} |", "|---|" + "---|" * len(counts)]
    for who in WHO_REFUSED:
        if any(count[who] for count in counts):
            lines.append(f"| {who} | {' | '.join(str(count[who]) for count in counts)} |")
    return "\n".join(lines)


def _who_refused(question: Mapping) -> str:
    rules, model, checks, no_quote = WHO_REFUSED
    if question["status"] == "not_found":
        return model
    if question["status"] in ("blocked", "nearby"):
        return checks if question.get("checks") else no_quote
    return rules


def _about(run: Mapping) -> str:
    text = f"Run on {run['date']} with `{run['settings']['model']}`."
    waiting = run["scores"].get("waiting_for_a_person")
    if waiting:
        text += f" {waiting} text answers are waiting for a person to mark them."
    return text


def _failures(questions) -> str:
    failures = [q for q in questions if q["grade"] in BAD]
    if not failures:
        return "None."
    lines = ["| Question | What happened | Answer shown | Passage found |", "|---|---|---|---|"]
    for q in failures:
        why = q["grade"][0].upper() + q["grade"][1:]
        if q.get("failed"):
            why += f". {' '.join(q['failed'])}"
        cells = [q["question"], why, q["sentence"] or "None", FOUND[q.get("passage_found")]]
        lines.append("| " + " | ".join(" ".join(c.split()).replace("|", "/") for c in cells) + " |")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
