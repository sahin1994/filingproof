# Build plan 1: the engine

**Goal:** ask a question in the terminal and get a one-sentence answer with a checked quote, or a clear "the filing doesn't say", plus scores that show how often it is right.

**How it fits together:** each filing becomes labelled passages stored in Qdrant. A question is matched to one report, the best 8 passages go to a local model, and plain Python code checks the reply before anyone sees it. The evaluation scripts call the same function as the terminal command.

**Design:** [design.md](design.md). **Trial results behind it:** [trial.md](trial.md).

This plan covers build stages 1 to 3. The screens (stage 4) and the full 100 companies with the public demo (stage 5) get their own plans, because they depend on the scores from this one.

## Rules for every task

- Python 3.12. Versions that worked in the trial: `edgartools==6.7.0`, `langchain-text-splitters==1.2.0`, `qdrant-client==1.21.0`, `sentence-transformers==6.3.0`, `rank-bm25==0.2.2`. Added now: `langchain-ollama`, `pydantic`, `pydantic-settings`, `pytest`, `ruff`. `uv.lock` pins them all.
- Open-source tools and models only: `BAAI/bge-large-en-v1.5`, `cross-encoder/ms-marco-MiniLM-L-6-v2`, `ornith:9b` in Ollama.
- Annual reports only (10-K and their EX-13 exhibits). First companies: AAPL, WMT, IBM, COP, FDX.
- Nothing in `src/` may read `data/eval_only`. Those are the test answers. A test enforces this.
- Tests need no model, network or downloaded data, so they run on GitHub. Tests that need the filings are marked `@pytest.mark.data` and skip themselves when `data/` is missing.
- Write the test first, watch it fail, write the code, watch it pass, commit.

## Inputs most likely to cause trouble

Each has a test in the task named.

1. The company is written "apple's", "WALMART" or "FDX" (Task 7).
2. The report asked for doesn't exist, such as Apple in 2015 (Task 7).
3. An empty question, or a pasted page of text (Task 7).
4. A loss, which filings write as "(2,701)" and a model may write as "a loss of $2,701 million" (Task 9).
5. Ollama isn't running (Task 10).

## Files

```
src/filingproof/
  config.py            settings, with the tested values as defaults
  models.py            the shared types below
  ingest/filings.py    which reports exist, and their fiscal years
  ingest/sections.py   filing to clean sections
  ingest/tables.py     table text to unit, years and rows
  ingest/passages.py   sections to labelled passages
  search/store.py      save and load passages in Qdrant
  search/search.py     meaning + keyword search, merge, rank
  scope.py             question to company and year
  checks.py            quote, number, unit and year checks
  answer/writer.py     the prompt and the reply
  answer/pipeline.py   the whole journey from question to answer
  cli.py               `filingproof index` and `filingproof ask`
evals/                 questions, scoring scripts, results
tests/                 one test file for each module
```

## Shared types (`models.py`)

Pydantic models, all frozen. Later tasks use these names exactly.

```python
Unit = Literal["thousands", "millions", "billions"]

class Report:       ticker, company, fiscal_year: int, period_end: date, filed: date, accession, url: str, paths: tuple[Path, ...]
                    # property id -> "AAPL-2024". paths holds the main file, then any exhibit
class Section:      name: str; text: str
class TableRow:     label: str; values: tuple[str, ...]
class Table:        unit: Unit | None; years: tuple[int | None, ...]; rows: tuple[TableRow, ...]
                    # years[i] is the fiscal year of values[i]. None means unknown
class Passage:      id: str; report_id: str; section: str; position: int; label: str; text: str; url: str; table: Table | None
class Scope:        ticker: str; fiscal_year: int; years: tuple[int, ...]      # years the question asks about
class ScopeProblem: kind: Literal["empty", "too_long", "no_company", "many_companies", "quarter", "no_report"]; message: str
class Draft:        sentence: str; passage_number: int; quote: str
class Check:        name: Literal["quote", "numbers", "unit", "year"]; status: Literal["pass", "fail", "nearby", "unknown"]; detail: str
class Ranked:       passage: Passage; meaning_rank: int | None; keyword_rank: int | None; score: float
class Answer:       question: str; scope: Scope; status: Literal["answered", "corrected", "nearby", "not_found", "blocked"]
                    sentence, quote, first_try: str | None; source: Passage | None
                    checks: tuple[Check, ...]; read: tuple[Ranked, ...]; seconds: dict[str, float]; settings: Settings
```

---

## Task 1: Project setup, settings and types

**Files:** `pyproject.toml`, `.github/workflows/tests.yml`, `src/filingproof/{__init__,config,models}.py`, `tests/test_config.py`, `tests/test_no_test_answers.py`

**Gives later tasks:** the types above, and `Settings` with `search_by: Literal["both","meaning","keyword"]="both"`, `candidates: int=50` (10 to 50), `rerank: bool=True`, `passages_read: int=8` (1 to 12), `model: str="ornith:9b"`, `extra_tries: int=1` (0 to 2), `show_nearby: bool=True`, `embedding_model`, `rerank_model`, `ollama_url`, `qdrant_url`, `data_dir: Path=Path("data")`. Environment names start with `FILINGPROOF_`.

- [ ] Write the tests:

```python
def test_defaults_are_the_tested_setup():
    s = Settings()
    assert (s.search_by, s.candidates, s.rerank, s.passages_read) == ("both", 50, True, 8)
    assert (s.model, s.extra_tries, s.show_nearby) == ("ornith:9b", 1, True)


def test_out_of_range_settings_are_refused():
    with pytest.raises(ValidationError):
        Settings(passages_read=0)
    with pytest.raises(ValidationError):
        Settings(candidates=500)


def test_app_code_never_mentions_the_test_answers():
    assert [p for p in Path("src").rglob("*.py") if "eval_only" in p.read_text()] == []
```

- [ ] Run `uv run pytest`. Expect failures on the missing package.
- [ ] Write the code. The GitHub workflow runs `uv sync --locked`, `uv run ruff check .` and `uv run pytest` on push and pull request.
- [ ] Run `uv run ruff check . && uv run pytest`. Expect 3 passed. Commit: `Set up the project, settings and shared types`.

## Task 2: Reports and fiscal years

**Files:** `ingest/filings.py`, `ingest/fiscal_year_corrections.json`, `tests/test_filings.py`

**Gives later tasks:** `COMPANIES: dict[str, str]` (ticker to name, all 100), `load_reports(data_dir: Path, tickers: Sequence[str] | None = None) -> list[Report]`, `column_year(end: date, report_end: date, report_year: int) -> int`

- [ ] Write the tests. The first three use small HTML strings and a manifest made in `tmp_path`:

```python
def test_fiscal_year_comes_from_the_sec_tag()          # tag 2025, period end 2026-01-31 -> 2025
def test_year_that_breaks_the_sequence_is_an_error()   # tags 2021, 2021, 2023 -> FiscalYearError naming the company and period
def test_a_correction_wins_over_the_tag()              # corrections {"AAPL 2024-09-28": 2024}, tag 2023 -> 2024

def test_column_year():
    target = dict(report_end=date(2026, 1, 31), report_year=2025)
    assert column_year(date(2026, 1, 31), **target) == 2025
    assert column_year(date(2025, 2, 1), **target) == 2024
    # a year ending just after New Year belongs to the year before
    assert column_year(date(2023, 1, 1), report_end=date(2023, 12, 31), report_year=2023) == 2022

@pytest.mark.data
def test_first_five_companies_have_six_reports_each():
    assert Counter(r.ticker for r in load_reports(Path("data"), FIVE)) == dict.fromkeys(FIVE, 6)
```

- [ ] Run them and see them fail, then write the code:
  - The tag is `dei:DocumentFiscalYearFocus`, read from the main file. Exhibits have no tag, so they join the report with the same accession number.
  - Skip forms other than `10-K`.
  - `column_year`: move both dates back 10 days, then keep the same distance between calendar year and fiscal year as the report itself.
  - The corrections file holds the 10 known cases for all 100 companies: Wells Fargo 2025, Airbnb 2020, and the 8 around Honeywell 2021, Salesforce January 2026 and Freeport-McMoRan 2024.
- [ ] Run `uv run pytest tests/test_filings.py`. Expect all to pass. Commit: `List annual reports with the right fiscal year`.

## Task 3: Clean sections

**Files:** `ingest/sections.py`, `tests/test_sections.py`

**Gives later tasks:** `clean_html(html: str) -> str`, `read_sections(report: Report) -> list[Section]`

- [ ] Write the tests:

```python
def test_hidden_data_and_tags_go_but_their_text_stays():
    html = '<ix:header><b>hidden</b></ix:header><p>Sales <ix:nonFraction scale="6">391,035</ix:nonFraction></p>'
    assert clean_html(html) == "<p>Sales 391,035</p>"

def test_special_spaces_become_normal():
    assert clean_html("<p>5.5%\xa0and&#160;7.0%</p>") == "<p>5.5% and 7.0%</p>"

@pytest.mark.data
@pytest.mark.parametrize("ticker", FIVE)
def test_the_latest_report_has_the_main_sections(ticker)   # Risk Factors and Management's Discussion are both there
@pytest.mark.data
def test_ibm_figures_come_from_the_exhibit()               # some IBM 2025 section contains "Total assets"
```

- [ ] Run them and see them fail, then write the code with `edgar.documents.parse_html` and `ParserConfig(form="10-K")`. Use readable names ("Risk Factors", "Financial Statements and Notes"), not item numbers. If no sections are found, return one section named "Annual report".
- [ ] Print the share of each report's tables that fall inside a section, for the 30 reports. In a quick check, sections held 67% to 88% of the text. If any table with 6 or more figures falls outside, add the leftover text as a section named "Other". Put the numbers in the commit message.
- [ ] Commit: `Read filings into clean sections`.

## Task 4: Tables

**Files:** `ingest/tables.py`, `tests/test_tables.py`, `tests/fixtures/*.txt` (short table texts from the five companies)

**Gives later tasks:** `is_table(block: str) -> bool`, `heading_rows(lines: Sequence[str]) -> int`, `find_unit(table: str, above: str) -> Unit | None`, `read_table(block: str, above: str, report: Report) -> Table`

- [ ] Write the tests:

```python
def test_unit_in_the_table_wins_over_the_line_above()
def test_unit_above_the_table():
    assert find_unit(TABLE, "Net sales by segment for 2024, 2023 and 2022 (in millions):") == "millions"
def test_nearest_line_wins()              # "(in thousands) ... (in millions):" -> "millions"
def test_no_unit_is_none_not_a_guess()

def test_values_line_up_with_years():
    t = read_table(APPLE_SEGMENTS, "(in millions):", APPLE_2024)
    row = next(r for r in t.rows if r.values[0] == "$66,952")
    assert t.years == (2024, 2023, 2022) and row.values == ("$66,952", "$72,559", "$74,200")

def test_change_columns_have_no_year():
    assert read_table(APPLE_WITH_CHANGE, "", APPLE_2024).years == (2024, None, 2023, None, 2022)

def test_dates_become_fiscal_years()      # "January 31, 2026" in Target's fiscal 2025 report -> 2025
def test_split_date_headings()            # "September 26,  September 27," above "2026  2025" -> (2026, 2025)
def test_loose_signs_join_their_number()  # "$ | 404,548", "3 | %", "( | 46 | )" -> "$404,548", "3%", "(46)"
def test_unclear_columns_are_unknown()    # 3 headings over 5 values -> all None
```

- [ ] Run them and see them fail, then write the code. A block is a table when it has 4 or more lines and at least 40% end in a number and have separated columns. `above` is the 1,500 characters before the table. Match headings to values only when the counts agree. Never guess.
- [ ] Count, for the 30 reports, how many tables with 6 or more figures have a unit and a year for every value column. Put the numbers in the commit message.
- [ ] Commit: `Read units, years and rows from tables`.

## Task 5: Passages

**Files:** `ingest/passages.py`, `tests/test_passages.py`

**Uses:** Tasks 3 and 4. **Gives later tasks:** `make_passages(report: Report, sections: Sequence[Section], count_tokens: Callable[[str], int]) -> list[Passage]`

- [ ] Write the tests:

```python
def test_label():                          # "Apple, annual report for fiscal year 2024, Risk Factors"
def test_table_keeps_the_line_above_it()
def test_long_table_repeats_its_year_headings_and_never_splits_a_row()
def test_every_piece_of_a_long_table_keeps_the_unit()   # Table.unit is set on the second piece too
def test_label_and_text_fit_in_512_tokens()             # including one very long table row
def test_report_without_tables_is_marked()              # section ends with ", tables not readable"
def test_ids_are_stable_and_unique()                    # "AAPL-2024-0001", same on a second run

@pytest.mark.data
def test_figures_stay_with_their_row_and_year()         # 774 figures from Apple, Walmart and FedEx: 100%
```

- [ ] Run them and see them fail, then write the code. Text: `RecursiveCharacterTextSplitter(chunk_size=2000, chunk_overlap=200)`. Tables: whole if they fit, otherwise split between rows. Anything still over 512 tokens is split again.
- [ ] Run `uv run pytest tests/test_passages.py`. Expect 100% of 774. Commit: `Turn sections into labelled passages`.

## Task 6: Store and index

**Files:** `search/store.py`, `cli.py`, `compose.yaml` (Qdrant only for now), `tests/test_store.py`

**Gives later tasks:** `class Store(client: QdrantClient, embed: Callable[[list[str]], np.ndarray])` with `save(report, passages) -> None`, `reports() -> list[Report]`, `passages(report_id) -> list[Passage]`, `nearest(report_id, question_vector, limit) -> list[str]` (passage ids, best first), and `load_embedder(settings) -> Callable[[list[str]], np.ndarray]`

- [ ] Write the tests with `QdrantClient(":memory:")` and a tiny fake embedder:

```python
def test_a_passage_comes_back_the_same()                 # including its Table
def test_search_never_leaves_the_report()                # the best match is in another year -> not returned
def test_indexing_twice_leaves_no_old_passages()
def test_reports_come_back_the_same()
```

- [ ] Run them and see them fail, then write the code. Store the embedding model's name with the data, and stop with a clear message if the settings name a different one.
- [ ] Run `docker compose up -d && uv run filingproof index AAPL WMT IBM COP FDX`. Expect 30 reports and about 7,000 passages. Commit: `Store passages in Qdrant`.

## Task 7: Company and year

**Files:** `scope.py`, `tests/test_scope.py`

**Gives later tasks:** `find_scope(question: str, reports: Sequence[Report], ticker: str | None = None, fiscal_year: int | None = None) -> Scope | ScopeProblem` (the last two are the user's own choice, and win over the question)

- [ ] Write the tests:

```python
@pytest.mark.parametrize("question, ticker, year, years", [
    ("What were Apple's total assets in fiscal 2024?", "AAPL", 2024, (2024,)),
    ("what were apple's total assets", "AAPL", 2026, (2026,)),              # latest report
    ("WALMART net sales FY24", "WMT", 2024, (2024,)),
    ("How did FDX revenue change from 2023 to 2024?", "FDX", 2024, (2023, 2024)),
])
def test_scope(question, ticker, year, years)

@pytest.mark.parametrize("question, kind", [
    ("", "empty"), ("word " * 400, "too_long"), ("What was revenue in 2024?", "no_company"),
    ("Compare Apple and Walmart", "many_companies"), ("Apple sales in Q2 2024", "quarter"),
    ("Apple's sales in fiscal 2015", "no_report"),
])
def test_problems(question, kind)

def test_everyday_words_are_not_companies()   # "What is the target for margins at Apple?" -> only AAPL
def test_the_users_choice_wins()
```

- [ ] Run them and see them fail, then write the code. Questions longer than 1,000 characters are too long. A company whose name is a common word (Target, Visa, Ford, Dow, Linde) needs a capital letter. Messages say what to do next and name the years that exist.
- [ ] Commit: `Find the company and year in a question`.

## Task 8: Search

**Files:** `search/search.py`, `tests/test_search.py`

**Uses:** Task 6. **Gives later tasks:** `merge(lists: Sequence[Sequence[str]]) -> list[str]`, `search(question: str, scope: Scope, store: Store, rank: Callable[[str, list[str]], list[float]], settings: Settings) -> list[Ranked]`, `load_ranker(settings)`

- [ ] Write the tests:

```python
def test_merge_rewards_passages_found_by_both()   # merge([["a","b"],["b","c"]])[0] == "b"
def test_search_by_one_method_skips_the_other()
def test_ranking_off_keeps_the_merged_order()
def test_returns_only_the_number_to_read()
```

- [ ] Run them and see them fail, then write the code. Merge with reciprocal rank fusion, `1 / (60 + position)`, position from 0. Build BM25 from the chosen report's passages on each question: 160 to 300 passages, and the trial scored the same this way (23 of 24). Put `Represent this sentence for searching relevant passages: ` before the question for the embedding model only.
- [ ] Commit: `Search by meaning and keyword, then rank`.

## Task 9: Checks

The heart of the project. No model is used here.

**Files:** `checks.py`, `tests/test_checks.py`

**Gives later tasks:** `check(draft: Draft, passage: Passage, scope: Scope) -> list[Check]`

- [ ] Write the tests. The table is Apple's fiscal 2024 segments, in millions:

```python
@pytest.mark.parametrize("sentence, quote, name, status", [
    ("Sales were $66,952 million.",      CHINA_ROW,      "quote",   "pass"),
    ("Sales were $66,952 million.",      "China $66,952", "quote",  "fail"),     # not word for word
    ("Sales were $66.9 billion.",        CHINA_ROW,      "numbers", "fail"),
    ("Sales were $66,952 billion.",      CHINA_ROW,      "unit",    "fail"),
    ("Sales were $66,952.",              CHINA_ROW,      "unit",    "fail"),     # would read as dollars
    ("Sales were $72,559 million.",      CHINA_ROW,      "year",    "fail"),     # that is fiscal 2023
    ("Sales were $66,952 million.",      CHINA_ROW,      "year",    "pass"),
])
def test_table_answers(sentence, quote, name, status)

def test_spaces_bars_and_quote_marks_are_ignored_in_quotes()
def test_unknown_unit_or_year_is_unknown_not_pass()
def test_number_elsewhere_in_the_passage_is_nearby()      # Walmart's 23 basis points
def test_dates_are_not_figures()                          # "as of September 28, 2024" -> no missing number
def test_losses():                                        # "(2,701)": "a loss of $2,701 million" and
                                                          # "$(2,701) million" pass, "$2,701 million" fails
def test_percent_cells_need_no_unit()
def test_respectively()                                   # "5.5% and 7.0% in fiscal 2024 and 2023, respectively":
                                                          # 5.5% passes for 2024, 7.0% fails
def test_text_without_a_year_passes_with_the_report_named()   # detail == "From the fiscal 2025 report"
def test_change_question_checks_each_figure_against_its_own_year()
```

- [ ] Run them and see them fail, then write the code: one function for each check, and `check` runs all four. For a loss, look for "loss", "negative", "decrease" or brackets in the sentence.
- [ ] Commit: `Check quotes, numbers, units and years`.

## Task 10: Write, retry, answer

**Files:** `answer/writer.py`, `answer/pipeline.py`, `cli.py`, `tests/test_writer.py`, `tests/test_pipeline.py`

**Uses:** Tasks 7 to 9. **Gives later tasks:** `parse_reply(text: str) -> Draft | None` (None is NOT FOUND, `BadReply` is raised for anything else), `class Writer` with `write(question, passages, correction: str | None = None) -> str` and `write_plain(question, passages) -> str` (approach A), `answer(question: str, engine: Engine, settings: Settings, ticker=None, fiscal_year=None, on_step: Callable[[str], None] = noop) -> Answer | ScopeProblem`. `Engine` holds the store, ranker and writer.

- [ ] Write the tests with a fake writer that returns fixed replies:

```python
def test_reply_that_runs_on_after_the_quote_is_cut()
def test_not_found_reply_is_none()
def test_good_first_try_is_answered()
def test_failed_check_then_good_is_corrected()       # first_try == "$404.5 billion", status == "corrected"
def test_failed_twice_is_blocked_with_no_sentence()  # source is the best-ranked passage
def test_not_found_shows_the_closest_passage()       # source is read[0].passage
def test_nearby_follows_the_setting()                # shown when on, blocked when off
def test_bad_format_counts_as_a_failed_try()
def test_steps_arrive_in_order()                     # scope, search, rank, write, check
def test_ollama_not_running_gives_a_clear_message()  # "Ollama isn't running. Start it with: ollama serve"
```

- [ ] Run them and see them fail, then write the code with `ChatOllama(model=..., temperature=0, reasoning=False, num_ctx=16384, num_predict=260)`. The prompt, exactly as tested:

```text
You answer questions about companies using only the numbered passages from their annual reports.
Reply in exactly three lines:
ANSWER: one sentence that directly answers the question and adds nothing else. Copy numbers exactly, with their units.
PASSAGE: the number of the one passage you used
QUOTE: the shortest text copied word for word from that passage that proves the answer. For a table, copy the whole row.
If the passages do not contain the answer, reply only: NOT FOUND
```

  The second try adds the first reply, then: `{what was wrong} Write all three lines again. Use only numbers that appear in the quote, copied digit for digit, or choose a quote that contains every number.`
- [ ] Run `uv run filingproof ask "What were Apple's sales in Greater China in fiscal 2024?"`. Expect $66,952 million, the quoted row and four passed checks. Commit: `Answer questions with a checked quote`.

## Task 11: Scores, with approach A beside B

**Files:** `evals/run.py`, `evals/grade.py`, `evals/results/`, `tests/test_grade.py`

**Gives later tasks:** `Question` (id, ticker, fiscal_year, question, answerable, expected_pattern, expected_value: float | None), `grade(question, answer) -> Grade`, `python -m evals.run --set dev|figures|fresh --approach a|b`, which writes `evals/results/<set>-<approach>.json`

- [ ] Write the tests:

```python
def test_figure_is_right_in_any_scale()    # "$404,548 million" and "$404.5 billion" both match 404548000000
def test_figure_outside_its_rounding_is_wrong()   # "$404.4 billion"
def test_wrong_year_is_wrong()
def test_refusing_an_answerable_question_is_counted_apart_from_a_wrong_answer()
```

- [ ] Run them and see them fail, then write the code. Text answers are saved as "needs a person", never graded by a model. The results file records the settings, model, date and time for each question.
- [ ] Run both approaches on the 30 development questions. Expect B to find 23 or 24 of 24 passages and refuse 6 of 6. Investigate any lower number before going on. Commit: `Score both approaches on the development questions`.

## Task 12: About 300 figure questions

**Files:** `evals/figures.py`, `evals/questions/figures.json`, `tests/test_figures.py`

- [ ] Write the tests:

```python
def test_only_full_years_from_the_same_filing_are_used()   # 350 to 380 days, matching accession number
def test_balance_sheet_figures_use_the_period_end()
def test_questions_name_the_company_and_fiscal_year()
```

- [ ] Run them and see them fail, then write the code. Ten measures for 30 reports: revenue, net income, total assets, operating income, cost of sales, cash, total equity, operating cash flow, income tax, and diluted earnings per share. Skip a measure a company doesn't report.
- [ ] Run A and B. Read every wrong answer and sort the causes: search, reading, unit, year. Fix causes in the code, with a new unit test for each. Commit: `Score 300 figure questions`.

## Task 13: Fresh questions and the first published scores

**Files:** `evals/questions/fresh.json`, `evals/mark.py`, `evals/report.py`, `docs/results.md`

- [ ] Write 60 questions before changing the prompt again: 12 for each company, 15 of them with no answer, each with its expected quote. Check in a test that every expected quote is really in the filing.
- [ ] Run A and B once. `evals/mark.py` shows each text answer beside its quote and asks a person: right or wrong.
- [ ] Try 10 candidates against 50 on this set. The trial suggested 10 may be as good.
- [ ] `evals/report.py` writes `docs/results.md`: each target from the design with its real score, A beside B, time per answer, and every failure. If a target is missed, say so and why.
- [ ] Commit: `Publish the first scores`.

## Later plans

- **Plan 2, the app:** FastAPI endpoints that stream the steps, and the React screens from the [mock-up](../mockup/).
- **Plan 3, sharing it:** all 100 companies, Docker Compose for the whole app, and a public demo with saved answers.
