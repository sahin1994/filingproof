# FilingProof

[![Tests](https://github.com/sahin1994/filingproof/actions/workflows/tests.yml/badge.svg)](https://github.com/sahin1994/filingproof/actions/workflows/tests.yml)

**Ask about a company. See the exact line that proves it.**

FilingProof answers questions about large US companies from their own annual reports. Every answer comes with the quote behind it, and plain code checks that the quote and its numbers are really in the filing. If the filing doesn't answer the question, it says so.

It can also compare companies and years. An agent plans the work, reads the reports it needs, and shows every tool call and where each figure came from.

![A question is asked, the report's passages narrow down to one, and the answer appears beside the highlighted table row](docs/images/demo.gif)

Everything is open source and runs on one laptop, including the language model.

> **Status: in progress.** The app works on your own computer, and the pictures on this page come from it. It is tested on five companies. All 100 companies and a public demo come next.

**On this page:** [why](#why-i-built-it-this-way) | [how it works](#how-it-works) | [results](#results) | [try it](#try-it) | [find your way around](#find-your-way-around) | [limits](#limits)

## Why I built it this way

A language model can write a confident sentence with the wrong number in it. In finance that is worse than no answer. Asking a second model to judge the answer didn't help: in my trial, two models both approved a sentence that misread Apple's tax charge.

So the model has one narrow job: write one sentence and copy the quote that proves it. Code does the checking.

| Check | Example of what it stops |
|---|---|
| The quote is word for word in the filing | An invented or reworded quote |
| Every number in the answer is in that quote | $404.5 billion, when the filing says $404,548 million |
| The unit is right | $66,952 **billion** from a table in millions |
| The year is right | Last year's figure given as this year's |

The checks can't catch everything. A real figure from a similar but wrong row, such as cash that includes restricted cash, passes all four.

## How it works

```mermaid
flowchart LR
    Q[Question] --> S[Find the company<br>and year]
    S --> R[Search that report<br>by meaning and keyword]
    R --> K[Rank and keep<br>the best 8 passages]
    K --> W[Local model writes<br>one sentence and a quote]
    W --> C{Code checks the<br>quote and numbers}
    C -->|pass| A[Answer beside<br>its source]
    C -->|fail| T[Try once more]
    T --> C
    C -->|fails again| N[No answer shown,<br>only the closest passage]
```

**A check catches a slip.** The first try rounded the figure to a number the filing never uses, so the answer was written again.

![Apple's total assets, with a note showing the first answer that was corrected](docs/images/corrected.png)

**Settings show their effect at once.** Let the model read only 3 passages, and the test questions that would miss their source are marked straight away.

![Settings screen with a live count of test questions that still find their passage](docs/images/settings.png)

### Questions that need several reports

"Did IBM or Apple grow faster?" isn't answered in any one report. For these, the same local model works as an agent with four tools.

```mermaid
flowchart LR
    Q[Question] --> P{Rules choose<br>the path}
    P -->|one report is enough| O[The steps above,<br>about 5 seconds]
    P -->|several figures| M[Model plans<br>the next step]
    M -->|get_figure, ask_report| E[The steps above,<br>once for each report]
    M -->|calculate| C[Code does<br>the sum]
    E --> M
    C --> M
    M -->|answer| W[Code writes<br>the sentence]
```

**The model never writes a number.** It picks what to look up, which calculation to use and which results to show, by id. Code reads each amount from the quoted table row, does the sum and writes the sentence. In my first trial the model typed the numbers itself, and 4 of its 7 first drafts had one that no tool had returned.

Code also refuses sums that would mislead:

| Asked to | What the agent does |
|---|---|
| Compare IBM's sales in 2020 and 2021, each from its own report | Takes both from the 2021 report. IBM restated 2020 from $73,620 million to $55,179 million, so the first pair shows a fall that never happened |
| Compare Walmart's earnings per share across its share split | Uses the figure from the newer report, $1.42 instead of $4.27 |
| Work out a percent change from a loss | Refuses, and gives the change in dollars |
| Rank $16.3 billion against $16,290 million | Says they are too close to rank, because of the rounding |
| Compare a company that has no report | Shows the half it has, and says what is missing |

While it works, you see each tool call, and the steps inside the one that is running:

![The plan with its tool calls, beside a map of the passages in the report being read](docs/images/agent-plan.png)

The answer shows where every figure came from:

![The agent ranks five companies by net income. Each figure leads to its row in the filing](docs/images/agent.png)

The Steps tab shows every decision of the model, the tools it called, and what each one gave back:

![The first tool call opened: the report, the search, the passages read and the checks](docs/images/agent-steps.png)

### What it is built with

| Step | Tool |
|---|---|
| Read SEC filings | edgartools |
| Split text, keep tables whole | LangChain, plus a small rule of my own |
| Search by meaning | bge-large-en-v1.5 in Qdrant |
| Search by keyword | BM25 |
| Rank | ms-marco-MiniLM-L-6-v2 |
| Write the answer, plan for the agent | ornith:9b in Ollama, through LangChain |
| App | FastAPI, React, TypeScript |

## Results

### Questions that need several reports

48 questions made by code from the SEC's own numbers. The agent had never seen them, and each was asked once.

| | Result | Target |
|---|---|---|
| Right from start to finish: every figure, the calculation and the winner | 35 of 40 (88%) | 75% |
| Wrong, of the answers shown | 5 of 40 (12.5%), **missed** | under 10% |
| No answer made up when there is none | 8 of 8 | 90% |
| Typical time | 17 seconds | under 30 |

Most of the wrong answers come from one figure that couldn't be read or confirmed. Three of the five say on the page that something is missing. Before this test, an independent review tried to make the agent say something false, and [what it found](docs/agent-design.md#what-the-review-changed) was fixed.

### Questions about one report

The plain version uses the same search and the same model, with a simple prompt and no checks.

| | FilingProof | Plain version | Target |
|---|---|---|---|
| **60 fresh questions**, five companies | | | |
| The right passage was found | 41 of 45 | 41 of 45 | 90% |
| Figures right, of those shown | 29 of 30 | 31 of 32 | 95% |
| Refused when there is no answer | 15 of 15 | 15 of 15 | 90% |
| Refused when there is an answer | 5 of 45, **missed** | 2 of 45 | under 10% |
| **261 figure questions** from the SEC's own numbers | | | |
| Figures right, of those shown | 223 of 241 (93%), **missed** | 228 of 244 (93%) | 95% |

**What this says:** the checks don't make the model right more often. On figures, a plain prompt did as well. What they add is proof: each figure comes with its line in the filing, so a wrong one can be seen in seconds. The agent needs that proof too, because its code only calculates with figures it could confirm.

The mistakes in the 261 questions were used to improve the checks, so that set isn't a blind test. The text answers in the first set are still to be marked by a person. Every question and miss is on the Test results screen of the app. How the tests work: [evals/README.md](evals/README.md). What the first trial showed, including what didn't work: [docs/trial.md](docs/trial.md).

## Try it

**The mock-up** needs nothing installed. Download the project and open `mockup/index.html` in a browser.

**The app** needs [uv](https://docs.astral.sh/uv/), [Node](https://nodejs.org) 22 or newer, Docker and [Ollama](https://ollama.com), and about 16 GB of memory.

1. Install it, build the screens, start the database for the passages, and get the language model (about 6 GB):

   ```bash
   uv sync
   (cd web && npm ci && npm run build)
   docker compose up -d
   ollama pull ornith:9b
   ```

2. Download the filings from the SEC. It asks who is downloading, so use your own name and email. Leave out `TICKERS` to get all 100 companies: 600 annual and about 1,800 quarterly reports, 9 GB.

   ```bash
   export SEC_USER_AGENT="Your Name your@email.com"
   TICKERS="AAPL WMT" python3 scripts/download_filings.py
   ```

3. Read and store the reports, about 20 seconds for each report, then start the app and open <http://localhost:8000>:

   ```bash
   uv run filingproof index AAPL WMT
   uv run filingproof serve
   ```

The app only listens to your own computer. Questions and answers never leave it.

**Questions to start with**, once Apple and Walmart are stored:

- What were Apple's sales in Greater China in fiscal 2024?
- Which had the higher net income in fiscal 2024, Apple or Walmart?
- How did Walmart's total revenue change from fiscal 2022 to 2024?
- What do Apple and Walmart each say about tariffs in their fiscal 2025 reports?

**In the terminal**, the same engine answers with `uv run filingproof ask "What were Apple's sales in Greater China in fiscal 2024?"`:

```text
$66,952 million.

Quote:  Greater China: Net sales $66,952 $72,559 $74,200 Operating income $27,082 $30,328 $31,153

[ok]   The quote is word for word in the filing (Financial Statements and Notes)
[ok]   Every number is in the quote ($66,952 million)
[ok]   The unit is right (The table is in millions)
[ok]   The year is right (Fiscal 2024)

Source: Apple, annual report for fiscal year 2024, Financial Statements and Notes
        https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/aapl-20240928.htm
```

It takes comparisons too, and prints each tool call as it finishes: `uv run filingproof ask "Which had the higher net income in fiscal 2024, Apple or Walmart?"`

```text
  Apple: net income, fiscal 2024: $93,736 million
  Walmart: net income, fiscal 2024: $16.3 billion
  Work out the difference: $77.4 billion
  Choose what to show: Chose C1

Apple's net income was $93,736 million in fiscal 2024, $77.4 billion more than Walmart's, which was $16.3 billion.
Note: These years don't end together: Apple's fiscal 2024 ended in September 2024, and Walmart's in January 2024.
```

The source of each figure follows, with its link.

**The code tests** need no model, database or filings: `uv run pytest`, and `npm test` in `web/`. They also run on GitHub for every push.

## Find your way around

| Folder | What's in it |
|---|---|
| [`docs/design.md`](docs/design.md) | What it does, the choices made and why |
| [`docs/agent-design.md`](docs/agent-design.md) | How the agent works, and why code writes its sentences |
| [`docs/build-plan.md`](docs/build-plan.md) | The engine, in 13 tested steps |
| [`docs/web-plan.md`](docs/web-plan.md) | The web app, in 7 tested steps |
| [`docs/agent-plan.md`](docs/agent-plan.md) | The agent, in 8 tested steps |
| [`docs/trial.md`](docs/trial.md) | What was tested, what worked and what didn't |
| [`src/filingproof/ingest/`](src/filingproof/ingest/) | Filing to sections, tables and passages |
| [`src/filingproof/scope.py`](src/filingproof/scope.py) | Finds the company and year in a question |
| [`src/filingproof/search/`](src/filingproof/search/) | Stores the passages, searches and ranks them |
| [`src/filingproof/checks.py`](src/filingproof/checks.py) | The four checks |
| [`src/filingproof/answer/`](src/filingproof/answer/) | Asks the model, checks its answer and tries again |
| [`src/filingproof/agent/`](src/filingproof/agent/) | The agent: chooses the path, plans, looks figures up, calculates |
| [`src/filingproof/api/`](src/filingproof/api/) | The local server. It sends each step to the browser as it happens |
| [`web/`](web/) | The screens |
| [`evals/`](evals/) | 411 test questions, and the scores |
| [`mockup/`](mockup/) | The clickable mock-up the app was built from |
| [`scripts/`](scripts/) | Download the filings and check them |

## Next steps

- [x] Download and check the filings
- [x] Trial: splitting, search, quotes
- [x] Design and mock-up
- [x] Engine: answers in the terminal, with all four checks
- [x] Web app: ask, watch the steps, read the proof
- [x] Agent: compare companies and years, with every figure proved
- [x] Scores on 321 questions about one report and 48 about several
- [ ] A person marks the text answers
- [ ] All 100 companies, and a public demo with saved answers

## Limits

It covers annual reports only. The agent reads a report at most 20 times for one question, so it can't rank all 100 companies. It sometimes can't find a figure that is there, such as Apple's total sales for fiscal 2024, or can't confirm one because the table gives no unit. The checks prove that the words and numbers are in the filing, not that the sentence reads them correctly, so the source is always shown beside the answer. They look at figures. Years and dates in a sentence, such as when a loan ends, are not checked, and the app says so. An answer such as "No, the report doesn't mention that" is hard to prove with a quote, so read those with care. This is not investment advice.

## Licence

[MIT](LICENSE). The filings are public documents from [SEC EDGAR](https://www.sec.gov/edgar).
