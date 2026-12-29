# Build plan 3: the agent

**Goal:** questions across companies and years, answered by a model that plans and by code that reads, calculates and writes. The [design](agent-design.md) holds the rules and the reasons.

## Rules for every task

- The version 1 engine (`answer/`, `search/`, `checks.py`) keeps its behaviour. Its tests stay as they are.
- No new Python or web packages.
- No text written by the planning model ever reaches the browser as part of an answer.
- Tests need no model, network or downloaded data. Write the test first, watch it fail, then the code.
- Yellow is only for the logo and for text from the filing. Light and dark, from 320 pixels wide, by keyboard and with a screen reader.

## Inputs most likely to cause trouble

1. A restated year, and a report that shows no year in common (Task 2).
2. Losses, brackets, per-share amounts and tables with no unit (Task 1).
3. The model passes an ID, ticker or year that doesn't exist, or leaves an argument out (Task 4).
4. One of several companies has nothing (Tasks 3 and 4).
5. The browser leaves in the middle, or an answer saved by an older version is opened (Tasks 5 and 6).

## Tasks

Names and details that changed while building are in the [design](agent-design.md) and in the code.

1. **`agent/figures.py`**: `read_figures(answer, measure) -> dict[int, Figure]`, one for each year in the quoted row. `Figure` holds id, ticker, company, measure, year, period end, amount, kind (`money`, `percent`, `count`, `per_share`), how it is shown, the filing's name for it, whether it is confirmed, and the answer behind it.
2. **`agent/lookup.py`**: `find_figures_for(ticker, measure, years)` walks back through the reports with a year in common, and records breaks. `ask_report` gives one checked sentence.
3. **`agent/calculate.py`**: eight operations, their refusals, their sentences and the written-out sum.
4. **`agent/path.py`, `agent/planner.py`, `agent/run.py`**: the path rules, the four tools, the loop, its limits, coverage and notes. Tested with a scripted model, then tried with the real one.
5. **Server and command line**: `path` in `POST /api/ask`, the new lines, and `filingproof ask` using the same path rules.
6. **Screens**: path choice and examples, the working plan, the agent's answer page, saved answers of both kinds.
7. **Questions and scores**: `evals/steps.py` makes and grades both sets. Results on the Test results screen.
8. **Finish**: README, pictures, a check in a real browser, and an independent review.
