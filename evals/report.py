"""Writes docs/results.md from the saved scores.

uv run python -m evals.report
"""

import json
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

from evals.run import RESULTS

REPORT = Path("docs/results.md")
SETS = {
    "fresh": "60 fresh questions",
    "figures": "Figure questions made from the SEC's own numbers",
}
NOTES = {
    "fresh": "The questions were written before any score was seen, and asked once. A code review "
    "came afterwards. Its fixes to the checks are not in these numbers, because a set that has "
    "been seen is no longer a fair test. The text answers were marked by one person, the author, "
    "beside the filing's own words and without seeing which version wrote them.",
    "figures": "This isn't a blind test: its mistakes were used to find and fix faults in the "
    "checks. The fresh questions are the fair test. Two kinds of question were left out, because "
    "the SEC's number doesn't point to one clear row: ConocoPhillips' revenue and cost of sales, "
    "and IBM's cost of sales.",
}
# Each target: its name, how it is written, the measure, and the share that meets it.
TARGETS = [
    ("Expected passage in the top 8", "90%", "passage_found", 0.90),
    ("Correct figure and year", "95% of answers shown", "figures_right_of_those_shown", 0.95),
    ("Refuses when there is no answer", "90%", "refused_with_no_answer", 0.90),
    ("Refuses when there is an answer", "under 10%", "refused_with_an_answer", -0.10),
    ("Text answers a person marked right", "none set", "text_answers_right", None),
]
WHO_REFUSED = [
    "Rules that choose the report",
    "The model found no answer",
    "The checks blocked the answer",
    "The model's reply had no quote to check",
]
MOST_SECONDS = 8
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
    for name, title in SETS.items():
        if f"{name}-b" in runs:
            parts += [f"## {title}", _table(runs[f"{name}-b"], runs.get(f"{name}-a"))]
            parts += [NOTES[name]] if name in NOTES else []
            parts += [_about(runs[f"{name}-b"])]
            parts += [_refusals(runs[f"{name}-b"], runs.get(f"{name}-a"))]
    if "fresh-b-10" in runs and "fresh-b" in runs:
        parts += ["## 10 passages from each search instead of 50"]
        parts += [_table(runs["fresh-b-10"], runs["fresh-b"], ("10", "50"))]
    for name, title in SETS.items():
        if f"{name}-b" in runs:
            parts += [f"## Every failure: {title[0].lower()}{title[1:]}"]
            parts += [_failures(runs[f"{name}-b"]["questions"])]
    return "\n\n".join(parts) + "\n"


def _table(first: Mapping, second: Mapping | None, names=("FilingProof", "Plain prompt")) -> str:
    columns = [first] + ([second] if second else [])
    lines = [
        f"| Measure | Target | {' | '.join(names[: len(columns)])} |",
        "|---|---|" + "---|" * len(columns),
    ]
    for label, target, measure, needed in TARGETS:
        cells = [_cell(run["scores"].get(measure, "0 of 0"), needed) for run in columns]
        if any(cell != "none" for cell in cells):
            lines.append(f"| {label} | {target} | {' | '.join(cells)} |")
    times = [run["scores"]["typical_seconds"] for run in columns]
    cells = [f"{s} s" if s < MOST_SECONDS else f"**{s} s**" for s in times]
    lines.append(
        f"| Typical time per answer | under {MOST_SECONDS} seconds | {' | '.join(cells)} |"
    )
    return "\n".join(lines)


def _cell(score: str, needed: float | None) -> str:
    part, whole = (int(n) for n in score.split(" of "))
    if not whole:
        return "none"
    share = part / whole
    text = f"{share:.0%} ({score})"
    if needed is None:
        return text
    met = share < -needed if needed < 0 else share >= needed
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
    waiting = run["scores"]["waiting_for_a_person"]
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
        cells = [q["question"], why, q["sentence"] or "None", "yes" if q["passage_found"] else "no"]
        lines.append("| " + " | ".join(" ".join(c.split()).replace("|", "/") for c in cells) + " |")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
