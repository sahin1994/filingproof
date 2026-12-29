# Design: an agent that works across reports

Written on 29 December 2026, for version 2. It builds on [version 1](design.md), which answers from one report at a time.

## What it is and why

Version 1 can't answer "Compare Apple's and IBM's sales in 2025", because the answer isn't in any one report. Version 2 adds an agent: the model plans the steps, asks as many reports as it needs, and picks the results that answer the question.

The promise stays the same, with one new rule. **The model decides what to look up. Code writes every sentence that compares or calculates.**

## Goals

- Answer questions that need several reports, several years or a calculation.
- Every figure leads to an exact quote, or to a calculation made from figures that do.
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
- A change worked out from two figures that were counted in different ways.
- The model doing arithmetic.
- Using the SEC's structured figures in `data/eval_only`. Those are the test answers.

## Approaches considered

| | How it works | Trade-off |
|---|---|---|
| 1. Fixed split | Code asks each company the same question | Fast and simple, but only does comparisons |
| **2. Agent with checked tools (chosen)** | The model plans. Every fact comes from the version 1 engine, and code does the arithmetic | 10 to 40 seconds, but general, and each fact keeps its quote |
| 3. Free agent | The model searches and reads raw passages itself | Most flexible, but nothing ties a number to its source |

**Who writes the answer.** The first draft of this design let the model write it, and checked each sentence in code. A review showed that this leaks: "IBM's revenue was higher than Apple's, $67,535 million against $416,161 million" has two right numbers and is false. There is always another wording to miss. So the model only names the results to show, and code writes the sentences. The answers are plainer, and they can't misstate a result.

**The loop** is plain Python with LangChain's tool calling and Ollama. A framework such as LangGraph would add a second way to describe the same few steps, and the interesting part is the checking around the loop.

## What the trials showed

`ornith:9b` on this computer, with the five companies that are ready:

- **Numbers typed into a calculator:** 7 of 7 questions ended right, but in 4 of them the model first wrote a number no tool had returned.
- **IDs passed to a calculator:** 4 of 4 right at the first attempt, in 14 to 29 seconds.

## Which path a question takes

Code decides, with no model. The user can overrule it with a choice beside the question: **Choose for me**, **One report** or **Agent**.

| The question | Path |
|---|---|
| Compares two or more companies | Agent |
| Names two or more years that have reports | Agent |
| Asks to rank, or about growth, a margin or a ratio, or about many years or companies ("which company", "highest", "each year", "trend", "last five years") | Agent |
| Asks why about one company and at most one year | One report |
| Anything else | One report, exactly as in version 1 |

- A quarter, an empty question or one that is too long is refused first, as now.
- If no company the question names has a report ready, say so at once, without the model.
- A company picked on the screen is used when the question names none. If the question compares companies, the question wins.
- When one report has no answer, the answer page offers "Let the agent try".

## How the agent works

1. The model gets the question, the reports that are ready and four tools.
2. It asks for one or more tool calls. Code runs them in order and returns the results, or says plainly why it can't.
3. This repeats until the model calls `answer` with the results to show.

**Limits:** 8 rounds, 20 readings of a report and 3 minutes. Before the last round the model is told to answer now. At a limit, the page shows what was found so far, and says so.

The user's own settings (model, search, extra tries) apply inside the agent too. A model that can't call tools gives a clear message.

### `get_figure(ticker, measure, fiscal_years)`

Code writes the question for the version 1 engine: "What was Apple's **total revenue** in fiscal **2025**?" So the company, the measure and the year of every figure are known, and not guessed from a sentence. Each figure gets an ID:

> F1. Apple, total revenue, fiscal 2025: $416,161 million. The filing calls it "Total net sales".

**The amount is read from the filing, not from the model's sentence.** If the quote is a table row, code takes the cell in the column for that year, with the table's unit, and reads brackets as below zero. If the quote is a sentence, it must hold one amount, with its unit, and say what the measure *was*. "Rose by $5 million", "up to $5 million" and "expected to be $5 million" are marked as not confirmed.

**Several years come from the same row.** An annual report shows two or three years side by side, counted in the same way. Companies often restate older years: IBM first reported $73,620 million for 2020, and a year later $55,179 million, after it split off a business. So code reads the newest year asked for, takes the older years from that row, and moves back one report at a time, always with one year in common. If the year in common has two values, the company restated it. Then figures from the two sides are never compared, and a note says why. This also needs fewer readings: five years take two. If no report links two years, they are not compared either, because a restatement or a share split in between would not show. The same goes for margins: both amounts come from one report, and margins of two years are compared only if the amounts behind them can be.

**Losses.** "Net income" can be below zero. "Net loss" and "cash used" are sizes, so the company that used the most cash has the highest figure, although the filing prints it in brackets.

**A second question.** Version 1 sometimes answers from a table about one part of the company. If a figure is not confirmed, the agent asks once more for the "consolidated" figure.

A figure is **confirmed** when all four version 1 checks pass. An unconfirmed figure can be shown, with a mark, but not used in a calculation.

### `ask_report(ticker, fiscal_year, question)`

For anything that isn't a figure, such as reasons and risks. The version 1 engine answers in one checked sentence, with its quote. That sentence is shown as it is, never reworded.

### `calculate(operation, ids)`

| Operation | Result | Rules |
|---|---|---|
| `difference` | How far apart two figures are | One company: from the earlier year to the later. Two companies: the larger first |
| `percent_change` | Growth | One company, from the earlier year to the later |
| `share` | First as a percent of the second, such as a margin | One company and year, two measures |
| `times` | First divided by second | |
| `total`, `average` | Of all of them | |
| `highest`, `lowest` | All in order, with the winner first | Says how many were found, as in "4 of the 5" |

- Except for `share` and `times`, all figures must have the same measure.
- Rounding counts. $16.3 billion and $16,290 million are too close to rank, and $1.4 billion to $1.5 billion is too rounded for a percentage.
- Amounts at one date, such as total assets, are not added up over years. Amounts per share are not added up over companies.
- Money, percentages and plain counts don't mix, except money divided by a count. The gap between two percentages is in percentage points.
- A percent change from zero or from a loss is refused, because it would mislead.
- Each result gets an ID and a sentence written by code: "Apple's total revenue was $416,161 million in fiscal 2025, 6.2 times IBM's, which was $67,535 million."

### `answer(ids)`

The results that answer the question, most important first. Code checks that every company and year named in the question is covered. If not, it sends the model back once, and then adds a note and marks the answer as incomplete. A ranking over a span of years needs every year in it. If the model only lists one measure for several companies, it is reminded once that these can be compared. If the model writes text instead of calling `answer`, code takes the IDs from it and drops the words.

## Notes that code adds

- What found no answer, and which companies have no report.
- When the years being compared end more than a month apart: "Apple's fiscal 2025 ended on 27 September 2025, and IBM's on 31 December 2025."
- When a company restated a figure, with both values.

A half answer is shown as one: if one of two companies has no report, the other's figure is shown with a note, and there is no comparison.

**What the code can't tell.**
- Whether two companies count "operating income" in the same way. The rows' own names and quotes are side by side, so the reader can look.
- Whether version 1 picked the right row. In its own test, 18 of 241 figures were wrong with every check passed. An answer built on two figures carries that risk twice.
- Whether the model looked up the right things. The page says exactly what was looked up.

## Screens

Same style and rules as version 1. Yellow is still only for the logo and the words of a filing.

**Ask.** The path choice sits beside the company and year. There is a new group of example questions, "Across reports".

**Working.** The plan appears as the model makes it: one row for each lookup, with company, measure and year, and its state (waiting, reading, found, nothing found). Under each row is the tool call itself, such as `get_figure(ticker: "IBM", measure: "net income", fiscal_years: [2024])`. The row that runs now lists its steps: find the report, search, rank, write, check. A row fills in with its figure when it is found. Beside the plan is the passage map of the report being read now.

**Answer, left side**
1. The question, and the answer in large type. Each result has a small number that opens its source.
2. **Figures**: one row for each, with company, year, amount and the filing's own name for it. When they share a measure, bars show their size.
3. **Calculations**, written out in full, such as "$416,161 million − $67,535 million = $348,626 million".
4. Notes, and then what was checked.

**Answer, right side**
- *Source*: the filing text for the chosen figure, with the quote in yellow. Choosing a row or a source number changes it.
- *Steps*: every tool call, grouped by the decisions of the model, with times. This includes lookups that found nothing, calculations that were refused and answers that were sent back. A call opens to show what happened inside it, and the exact text the model got back. Code writes the arguments shown here from what it understood, and leaves out what makes no sense. Only the question for `ask_report` is in the model's own words.

**Phone:** the evidence comes below the answer, as now. **Recent** marks agent answers with a small label.

## What the browser receives

`POST /api/ask` takes one more field, `path`: `auto`, `one` or `agent`. One JSON object for each line, as now:

```
{"type": "path", "path": "agent", "why": "It compares companies."}
{"type": "start", "step": "plan"}
{"type": "tasks", "tasks": [{id, tool, title, ...}, ...]}
{"type": "start" | "done", "step": "scope" ... "check", "task": "T1", ...}   as in version 1
{"type": "task_done", "task": "T1", "found": "...", "problem": null | "..."}
{"type": "report", "report": {...}}                                         the last line
```

For a question that takes the one-report path, the lines after `path` are the same as in version 1.

## Parts

| Part | Job |
|---|---|
| `agent/path.py` | One report, or the agent |
| `agent/figures.py` | Amounts, units, signs and years, read from the quoted row or sentence |
| `agent/lookup.py` | `get_figure` across years, `ask_report`, and restated figures |
| `agent/calculate.py` | The eight operations and their sentences |
| `agent/planner.py` | The model, its prompt and its tools |
| `agent/run.py` | The loop, its limits, and the notes |
| `api/` | Sends the steps and the result |
| `web/` | The path choice, the working plan and the agent's answer page |

The version 1 engine doesn't change. Its scores still stand.

## Testing

- **Code tests** for paths, reading amounts, restated years, each operation and its sentence, the limits, and the loop with a scripted model. They need no model.
- **Development set:** 12 questions written by hand. The prompt may be changed to fix these.
- **Hidden set:** 48 questions made by code from the SEC's figures and run once: 40 with an answer (comparisons, changes, margins, rankings of companies and of years) and 8 without one (a company with no report, or a year no report covers). When a figure was restated, the expected value is the one in the newest report asked about.
- **Grading, by code:** the results shown must have the right value within 0.5%, the right companies and years, and the right winner or direction. All of it comes from the results' own fields, not from reading a sentence. One wrong figure anywhere in the answer makes it wrong, and so does a sentence where a calculation was asked for. The hidden set was made a second time when the grading changed, before anyone had read it or run it.

| Measure | Target |
|---|---|
| Right, of the questions with an answer | 75% |
| Wrong answers, of those shown | under 10% |
| No made-up answer when there is none | 90% |
| Typical time | under 30 seconds |

The first two are lower than for version 1, because most of these answers need two right figures. If a target is missed, publish the real number and say why.

## What the review changed

A fresh reviewer tried to make the agent say something false, before the hidden test. It found two false answers with the real model, both shown as checked, and more with scripts:

| Found | Now |
|---|---|
| A number of shares was multiplied by the table's "in millions" | The unit of a table is used only for money. A count is shown as printed, and marked as not confirmed |
| "Highest cash used" named the company that used less | A loss or an outflow is compared by its size |
| The rows for a region and for the whole company were joined into one trend | Two rows of one report that disagree are never compared |
| A year with no report was swapped for another one, with nothing said | The answer is marked as incomplete, and names the year |
| The grader marked every right "lowest year" answer as wrong | Fixed, with a test in the words of the real questions |

## Build order

1. Paths, amounts, calculations.
2. The loop, with a scripted model and then the real one.
3. The server and the screens.
4. Both question sets, the scores and the README.

Then, as separate work: all 100 companies' annual reports, quarterly reports, and a table of figures for questions over every company.

## Left to the builder

Function names, exact wording, the word lists behind each rule, and the layout of states not described.
