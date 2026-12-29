# Design: an agent that works across reports

Written on 29 December 2026, for version 2. It builds on [version 1](design.md), which answers from one report at a time.

## What it is and why

Version 1 can't answer "Compare Apple's and IBM's sales in 2025", because the answer isn't in any one report. Version 2 adds an agent: the model plans the steps, asks as many reports as it needs, and puts the results together.

The promise stays the same. **The model decides what to look up. Code decides what may be shown.**

## Goals

- Answer questions that need several reports, several years or a calculation.
- Every figure in the answer leads to an exact quote, or to a calculation made from figures that do.
- Show the plan and each step while it runs.
- Keep simple questions as fast as they are now, about 5 seconds.
- Measure it on new questions, and publish the misses.

## Not in this version

- Quarterly reports.
- Questions over all 100 companies at once, such as "which grew fastest?". Asking 100 reports one by one takes too long. That needs a table of figures.
- Chat with memory. Each question stands alone.
- Forecasts, opinions and investment advice.
- The web, or anything outside the filings.

## What would make it a failure

- A number on the screen that no filing and no calculation backs.
- A right number given to the wrong company or year.
- The model doing arithmetic.
- Using the SEC's structured figures in `data/eval_only`. Those are the test answers.

## Approaches considered

| | How it works | Trade-off |
|---|---|---|
| 1. Fixed split | Code asks each company the same question | Fast and simple, but only does comparisons |
| **2. Agent with checked tools (chosen)** | The model plans. Every fact comes from the version 1 engine, and code does the arithmetic | 10 to 40 seconds, but general, and each fact keeps its quote |
| 3. Free agent | The model searches and reads raw passages itself | Most flexible, but nothing ties a number to its source |

The loop is plain Python, about 100 lines, using LangChain's tool calling with Ollama. An agent framework such as LangGraph would add a second way to describe the same few steps, and the interesting part here is the checking around the loop.

## What the trials showed

`ornith:9b` on this computer, with the five companies that are ready:

- **Numbers typed into a calculator:** 7 of 7 questions ended right, but in 4 of them the model first wrote a number no tool had returned.
- **Fact IDs passed to a calculator:** 4 of 4 right at the first attempt, in 14 to 29 seconds. It chose a wrong operation twice before the right one, and forgot to cite 2 results.

So calculations take IDs, and code attaches the sources.

## Which path a question takes

Code decides, with no model. The user can overrule it with a choice beside the question: **Choose for me**, **One report** or **Agent**.

| The question | Path |
|---|---|
| Compares two or more companies | Agent |
| Names two or more years | Agent |
| Asks to rank or average, or about every company or year ("which company", "highest", "average", "each year", "trend", "last five years") | Agent |
| Anything else | One report, exactly as in version 1 |

- A quarter, an empty question or one that is too long is refused first, as now.
- If every company the question names has no report ready, say so at once, without the model.
- A company picked on the screen is used when the question names none. If the question compares companies, the question wins.
- When one report has no answer, the answer page offers "Let the agent try".

## How the agent works

1. The model gets the question, the reports that are ready and two tools.
2. It asks for one or more tool calls. Code runs them in order and returns the results.
3. This repeats until it writes an answer. Code checks the answer. If something fails, the model hears exactly what and writes again, at most twice.

**Limits:** 8 rounds, 12 different report questions and 3 minutes. At a limit, the model must answer from what it has.

### Tool 1: `ask_report(ticker, fiscal_year, question)`

Runs the version 1 engine on one report, with all its checks. An answer becomes a fact with an ID:

> F1. Apple, fiscal 2025 (year ended 27 September 2025). Total revenue was $416,161 million. Figures: F1 = $416,161 million

- A fact with several figures gives each its own ID: F1a, F1b.
- "Nothing found" and "hidden because it failed a check" are results too, and the model may ask in other words.
- Asking the same thing twice returns the same fact without running it again.
- Two figures that are the same amount ("$416,161 million, or $416.161 billion") count as one.

### Tool 2: `calculate(operation, ids)`

The model passes IDs, never numbers. Code knows each figure's amount, unit, company and year.

| Operation | Result |
|---|---|
| `difference` | First minus second |
| `percent_change` | From the earlier year to the later one. Code puts them in order |
| `share` | First as a percent of the second, such as a margin |
| `times` | First divided by second |
| `sum`, `average` | Of all of them |
| `rank` | Highest first |

- A result gets an ID too (C1), and says in words what was done: "C1. Apple is $348,626 million above IBM".
- Money, percentages and plain counts don't mix, except money divided by a count. The difference between two percentages is in percentage points.
- A money figure whose unit check didn't pass can't be used. The model is told why.
- A percent change from zero or from a loss is refused, because it would mislead.

## Checking the final answer

The model writes one to four sentences. Code reads them one by one.

| Check | Rule |
|---|---|
| **Numbers** | Every figure equals a fact or a calculation. Right rounding is fine: $93.7 billion for $93,736 million |
| **Sources** | Code attaches the source of each figure, and corrects a wrong ID. A sentence without a figure must cite a fact itself |
| **Company** | A figure belongs to the company it is written beside |
| **Year** | A figure belongs to the year it is written beside |
| **Order** | "Highest" and "lowest" need a `rank` result, and must name its first or last |
| **Direction** | "Rose" and "fell" must match the sign of the change |

A sentence that still fails after two rewrites is left out, and the page says how many were. If none is left, the page shows the facts and calculations without a summary. So the worst case is a dull answer, not a wrong one.

Code writes these notes itself:
- which questions found no answer, and which companies have no report
- when the years being compared end more than a month apart ("Apple's fiscal 2025 ended on 27 September 2025, and IBM's on 31 December 2025")

**What the checks can't do.**
- They can't tell whether two companies mean the same thing by "operating income". The quotes are side by side so the reader can look.
- They can't prove that a sentence without figures reads its source correctly.
- They can't tell whether the model asked the right questions.

## Screens

Same style and rules as version 1. Yellow is still only for the logo and the words of a filing.

**Ask.** The path choice sits beside the company and year. There is a new group of example questions, "Across reports".

**Working.** The plan appears as the model makes it: one row for each question to a report, with company, year and state (waiting, searching, answered, nothing found). A row fills in with its figure when it is answered. Calculations appear under the facts they use. Beside the plan is the passage map of the report being read now.

**Answer, left side**
1. The question, and the summary in large type. Each figure has a small number that opens its source.
2. **The figures**: one row for each fact, with company, year and figure. When the figures are the same kind, bars show their size.
3. **Calculations**: written out in full, such as "$416,161 million − $67,535 million = $348,626 million".
4. Notes, and then the checks.

**Answer, right side**
- *Source*: the filing text for the chosen fact, with the quote in yellow. Choosing a row, a figure or a source number changes it.
- *Steps*: what the agent did, in order, with times, including questions that found nothing and sentences sent back.

**Phone:** the evidence comes below the answer, as now. **Recent** marks agent answers with a small icon and a text label.

## What the browser receives

`POST /api/ask` takes one more field, `path`: `auto`, `one` or `agent`. One JSON object for each line, as now:

```
{"type": "path", "path": "agent", "why": "The question compares companies."}
{"type": "start", "step": "plan"}
{"type": "tasks", "tasks": [{id, tool: "ask_report", ticker, company, fiscal_year, question}, ...]}
{"type": "start" | "done", "step": "scope" ... "check", "task": "T1", ...}   as in version 1
{"type": "task_done", "task": "T1", "fact": {...} | null, "problem": null | "..."}
{"type": "task_done", "task": "T3", "result": {...}}                        a calculation
{"type": "start", "step": "review"}
{"type": "sent_back", "problems": ["..."]}
{"type": "report", "report": {...}}                                         the last line
```

For a question that takes the one-report path, the lines after `path` are the same as in version 1. A sentence that failed a check is never sent as part of the answer. The Steps tab shows what was wrong with it, not the sentence.

## Parts

| Part | Job |
|---|---|
| `agent/path.py` | One report, or the agent |
| `agent/facts.py` | Facts, their figures and IDs |
| `agent/calculate.py` | The seven operations |
| `agent/review.py` | The six checks on the final answer |
| `agent/planner.py` | The model, its prompt and its tools |
| `agent/run.py` | The loop and its limits |
| `api/` | Sends the steps and the result |
| `web/` | The path choice, the working plan and the agent's answer page |

The version 1 engine doesn't change. Its scores still stand.

## Testing

- **Code tests** for paths, units, each operation, each check, the limits, and the loop with a scripted model. They need no model.
- **Development set:** 12 questions written by hand. The prompt may be changed to fix these.
- **Hidden set:** 48 questions made by code from the SEC's figures, before the prompt is finished, and run once: 40 with an answer (comparisons, changes, margins, rankings of companies and of years, totals) and 8 without one (a company or year that isn't there). Code grades them.
- **What the checks are worth:** the first answer is graded too, before any check. The difference is what the checks add.

| Measure | Target |
|---|---|
| Right, of the questions with an answer | 85% |
| Wrong answers shown | under 5% |
| No made-up answer when there is none | 90% |
| Typical time | under 30 seconds |

If a target is missed, publish the real number and say why.

## Build order

1. Paths, facts, calculations and checks.
2. The loop, with a scripted model and then the real one.
3. The server and the screens.
4. Both question sets, the scores and the README.

Then, as separate work: all 100 companies' annual reports, quarterly reports, and a table of figures for questions over every company.

## Left to the builder

Function names, exact wording, the word lists behind each rule, and the layout of states not described.
