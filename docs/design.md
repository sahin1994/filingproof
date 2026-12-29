# FilingProof: design for version 1

Approved on 27 December 2026. To see the screens, open [`mockup/index.html`](../mockup/index.html) in a browser.

## What it is and why

FilingProof answers questions about large US companies from their own SEC filings. Every answer comes with the exact quote behind it, and code checks that the quote and its numbers are really in the filing. If the filing doesn't answer the question, the app says so.

Most question-answering demos show an answer and hope it is right. This one is built around the opposite idea: an answer that can't be proved from the filing is not shown.

## Goals

- Answer questions about one company and one annual report at a time, with a quote the reader can check.
- Refuse when the filing has no answer.
- Measure every step, and show the results in the app, including the failures.
- Use only open-source tools and models, running on one laptop (Apple M5 Pro, 48 GB memory).

## Not in version 1

- Quarterly reports. They are already downloaded, but the trial had none, and one table can have two columns with the same year (three months and nine months), so a wrong figure could pass the checks. They come next, with their own trial.
- Comparing companies, or one company across many reports. ([Version 2](agent-design.md) does this.)
- Calculations, forecasts and investment advice.
- Chat with memory, and user accounts. Recent questions, marks and settings are kept in the browser only.
- An agent that plans its own steps. (Also version 2.)
- A separate store of figures (see Approaches).

## What would make it a failure

- Showing a number that is not in the filing.
- Showing a figure from the wrong year as if it were the right one.
- Hiding weak results.
- Letting the app read the SEC's structured figures in `data/eval_only`. Those are the test answers.

## Approaches considered

| | What it does | Trade-off |
|---|---|---|
| A. Search and answer | Find passages, let the model answer | Quickest to build, but nothing stops a wrong number. Built first, as the baseline to beat |
| **B. Search, answer with a quote, check (chosen)** | As A, plus an exact quote and checks in code | More work, but it is the point of the project |
| C. Agent | The model plans several searches | Handles comparisons, but slower and harder to test. A later version |

An earlier sketch of B also had a separate table of figures. Version 1 leaves it out, because table passages already work well: with the table rule, every one of 774 test figures stayed with its row name and year. Add it later only if the tests show wrong figures.

## How a question is answered

1. **Work out the scope.** Find the company and fiscal year in the question, using a list of names and tickers and simple rules. No model is used.
   - No company found: ask the user to choose one.
   - No year: use the latest annual report.
   - Several years: use the latest one named, since a report also shows earlier years.
   - A quarter is named, or more than one company: say that version 1 doesn't cover it.
   - The scope is always shown, and the user can change it.
2. **Search inside that report only.** Take 50 passages by meaning (`bge-large-en-v1.5`) and 50 by keyword (BM25 over that report's passages), and merge the two lists with reciprocal rank fusion.
3. **Rank.** `ms-marco-MiniLM-L-6-v2` scores the best 50. Keep 8.
4. **Answer.** `ornith:9b`, temperature 0, replies in three lines: one sentence, the passage number, and the shortest quote that proves it. Or it replies NOT FOUND.
5. **Check, in code:**
   - The quote appears word for word in that passage. Spaces, table separators and quotation mark styles are ignored.
   - Every number in the answer appears in the quote, digit for digit. Years and dates are left to the year check.
   - The unit is right. Tables give their scale in the heading ("in millions"), so store it with the table. "$66,952 billion" must fail.
   - The year is right:
     - *Table:* the figure sits in the column for a year the question asks about. Match on the period end stored for each column, because a heading may say "2025", "January 31, 2026" or only a calendar year.
     - *Text with years in it:* a year the question asks about is named. For "5.5% and 7.0% in fiscal 2024 and 2023, respectively", match by position.
     - *Text with no year in it:* pass, because the search was limited to that year's report. Show "From the fiscal 2025 report" instead of "The year matches". Most risk and business text is like this.
   - *Change questions* ("from 2023 to 2024"): answer if the one report shows both years, and check each figure against its own year. Give both figures. Only state a difference if the filing states it.
6. **If a check fails,** tell the model what was wrong and try once more. If a number is still missing from the quote but is in the same passage, highlight that line too and mark it "found nearby". Otherwise show no answer, only the closest passage.

The model replies in plain lines, not JSON: Ollama ignored the fixed JSON format for this model with thinking off. Its reply can run on after the quote, so stop at the end of the quote.

**What the checks can't do.** They prove that the words and numbers are in the filing. They don't prove that the sentence reads them correctly. Asking a model to judge this did not work: `ornith` and `qwen3.5` both approved a sentence that misread Apple's tax charge. Short, single-sentence answers beside the highlighted quote lower this risk, and the app should say plainly that the reader is the final check.

## Preparing the filings

1. Remove the hidden data tags, and turn special spaces (`\xa0`) into normal ones.
2. Read sections and tables with **edgartools**.
3. Split text with **LangChain's** `RecursiveCharacterTextSplitter`: about 2,000 characters, 200 overlap. A small rule of our own keeps tables whole, repeats the year headings when a long table must be split, and keeps the line above the table.
4. Put a label on each passage, such as "Apple, annual report for fiscal year 2024, Risk Factors".
5. Keep every passage under 512 tokens with its label, because the embedding model cuts off the rest. In the trial, 1% were too long.
6. Store passages in **Qdrant** with company, fiscal year, period end, section and the sec.gov link. For tables, also store the scale, the cells, and the period end of each column.

**Fiscal year.** Don't take it from the end date: at least 24 annual reports differ (Target's year ending January 2026 is fiscal 2025). Use the SEC's fiscal year tag, then check that each company's years follow one another. In a test on all 600 annual reports, this left 10 to settle by hand: 2 with no tag (Wells Fargo 2025, Airbnb 2020) and 8 around three wrong tags (Honeywell for 2021, Salesforce for January 2026, Freeport-McMoRan for 2024). Keep the answers in a small corrections file. Reading this one tag is allowed, since it isn't a figure. Counting how often a report says "fiscal 20XX" was also tried, but 338 of the 600 never use the phrase.

**Known hard cases:** IBM and Wells Fargo keep their figures in a separate exhibit. ConocoPhillips reports filed in 2021 and early 2022 have no real tables (2 annual reports): load their text and mark them as "tables not readable". `sec2md` can rebuild some of these tables, but it dropped the year headings from the balance sheet and left most figures outside table rows, so don't use it for them without a fix. FedEx changed its year end in 2026, so its later reports need care when quarterlies are added. Leave amended reports (10-K/A) out of version 1.

**Size.** Start with Apple, Walmart, IBM, ConocoPhillips and FedEx: 30 annual reports, about 7,000 passages. All 100 companies have 600 annual reports, or roughly 140,000 passages. At the trial's speed, embedding them takes about 20 minutes.

## Screens

The mock-up is the reference for layout, wording and states. It is a clickable app with the 30 trial questions and their real answers, passages and search rankings (in [`mockup/`](../mockup/)). It is still a design: React replaces it in the build.

**Frame:** a sidebar with Ask, Filings, Test results, Settings and recent questions. It folds to icons, and becomes a bottom bar on a phone. Cmd+K or Ctrl+K searches questions, companies and screens.

- **Ask:** the question box with company and year choices, and example questions in groups.
- **While working:** the five real steps, beside a map with one square for each passage in the report. Squares darken as the search narrows, and the one with the quote turns yellow. This is the one big animation.
- **Answer:** the scope, the figure in large type if there is one, one sentence and the checks. Clicking the source marker, or a number in the sentence, jumps to it in the filing. "Was this right?" saves the user's own mark.
- **Evidence, beside the answer:** three tabs. *Source* shows the passage with the quote highlighted and the figure outlined. *Passages* lists what the model read, in order, with scores. *Steps* shows the map and the time each step took.
- **Other answer states:** corrected by a check, one number found nearby, no answer in the filing, and an answer hidden because it failed a check.
- **Filings:** every company and its annual reports, with sec.gov links.
- **Test results:** the latest scores, and every question with a filter for the ones a check caught or the search missed. Read from the test run's output file.
- **Settings:** see below.

**Settings.** Saved in the browser. The tested values are the defaults, and one button brings them back.

| Setting | Choices | Default |
|---|---|---|
| Search by | Both, meaning, keyword | Both |
| Passages from each search | 10 to 50 | 50 |
| Rank them again | On, off | On |
| Passages the model reads | 1 to 12 | 8 |
| Model | Models set up on the computer | `ornith:9b` |
| Extra tries after a failed check | 0, 1, 2 | 1 |
| A number only near the quote | Show and mark it, hide the answer | Show |
| Theme, text size, animations, search scores | | System, medium, on, shown |

Two things can't be turned off: searching only the chosen report, and requiring an exact quote. Changing a search setting shows at once how many of the 24 test questions still find their passage, worked out from saved rankings, with no model call. If the settings would leave out the passage behind a saved answer, the answer page says so. In the real app, each answer also stores the settings it was made with.

Not drawn, for the builder to add in the same style: "the model isn't running", approach A beside B, each target with its real score, and a filing marked "tables not readable".

Rules: yellow is used only for the logo and for text that comes from the filing. It works in light and dark, from 320 pixels wide, by keyboard and with a screen reader. The typeface is Schibsted Grotesk, with Literata for filing text.

## Parts

| Part | Job | Built with |
|---|---|---|
| `ingest` | Filing to labelled passages | edgartools, LangChain splitter |
| `index` | Store and search passages | Qdrant, sentence-transformers |
| `scope` | Question to company and year | Python |
| `answer` | Passages to answer and quote | LangChain with Ollama |
| `checks` | Accept, retry or refuse | Python, no model |
| `evals` | Run test questions and write scores | pytest, plain scripts |
| `api` | One endpoint for asking (streams the steps, takes the settings), one for scope lists, one for test results | FastAPI, Pydantic |
| `web` | The screens | React, TypeScript, Vite |

Model names are settings, so a new model can be tried by changing one line. A new embedding model also means building the index again.

## Testing

- **Development set:** the 30 questions from the trial, in [`evals/questions/dev.json`](../evals/questions/dev.json). The prompt was tuned on them, so they can't prove quality.
- **Fresh set:** 60 new questions on all five companies, about 15 with no answer. Written before the prompt is changed again, and not used for tuning. Each has its expected quote. Code grades figures and refusals. A person marks the text answers right or wrong, because using a model as the judge failed in the trial.
- **Figure set:** about 300 questions made automatically from the SEC figures in `data/eval_only`, such as revenue, net income and total assets.
- **Code tests:** scope rules, table splitting, fiscal year, units and each check, including the failures already seen.

Compare approach A with B on the same questions. Targets on the fresh and figure sets:

| Measure | Target |
|---|---|
| Expected passage in the top 8 | 90% |
| Correct figure and year | 95% of answers shown |
| Refuses when there is no answer | 90% |
| Refuses when there is an answer | under 10% |
| Time per answer | under 8 seconds |

If a target is missed, publish the real number and say why.

## What the trial showed

Twelve Apple and Walmart annual reports, 2,730 passages, 30 questions. The trial checked quotes and numbers. It did not test the unit check or the year check, so those are still unproven. Without quotes, close to approach A, the same model got 23 of 24 main answers right, with 2 clear mistakes.

| Test | Result |
|---|---|
| Figure, row name and year kept together: edgartools with LangChain and the table rule | 100% of 774 |
| Same: `sec2md` with LangChain and a table rule | 99.9%. A good backup, but its own splitter got stuck on 2 of 5 reports |
| Same: LlamaIndex 83.5%, Docling 35.3% | Not chosen |
| Expected passage in the top 8: keyword 10, meaning 20, full setup 23 | of 24 |
| Quotes that were word for word in the filing | 24 of 24 |
| Correct main answers with the quote method | 24 of 24 |
| Refused when there was no answer | 6 of 6 |
| Answers flagged by the number check | 3: two real slips, one false alarm on a date |
| Second try | Fixed 1 of the 2 slips |
| Typical time per answer | About 4 seconds |

**Found while making the mock-up.** Two of the three balance sheet answers for Walmart and Apple (Walmart's total assets, fiscal 2025 and 2026) come from a passage that never says "in millions", yet the model wrote "million". It was right, but the unit check can't confirm it from the passage, so store the scale when the filing is read. Also, taking 10 passages from each search found as many expected passages as 50 when the model reads 8 (23 of 24), and more when it reads 3 (21 against 19). That is only 24 questions, so test it again on the fresh set before changing the default.

## Running and sharing it

- Docker Compose runs the app and Qdrant. Ollama and index building run directly on the computer, because Docker on a Mac can't use the graphics chip.
- GitHub Actions runs the code tests, which need no model.
- A public demo can't run a local model for free. The public page will show saved answers from the test sets, clearly marked as saved, and anyone can run the full app from the README.

## Build order

1. Prepare and index the five companies.
2. Search, the test sets, and approach A as the baseline.
3. Quotes, checks and retry. Compare with A.
4. API and screens.
5. All 100 companies, Docker, GitHub Actions, README and saved demo.

Each stage ends with something that runs and a score.

## Left to the builder

File layout, function names, exact scope rules, Qdrant settings, streaming method, and the wording of states not drawn.
