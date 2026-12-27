# Build plan 2: the web app

**Goal:** the screens from the [mock-up](../mockup/), connected to the engine. Type any question, watch the search happen, and read the answer beside the line that proves it.

**How it fits together:** `filingproof serve` loads the engine once and starts a small FastAPI server on this computer. The browser sends a question and reads the reply line by line: one line when a step starts, one when it ends with what it found, and one with the answer. React draws those lines. Nothing about the user is stored on the server.

**Design:** [design.md](design.md), the "Screens" and "Parts" sections. This is build stage 4. Docker for the app, all 100 companies and the public demo are stage 5.

## Rules for every task

- Added to Python: `fastapi`, `uvicorn`. Added for the screens: `react`, `vite`, `typescript`, `vitest`, Testing Library, `prettier`, and the two typefaces as packages, so the page loads nothing from other websites.
- The server listens on 127.0.0.1 only and accepts only local host names.
- Every step shown is the real one, with real numbers. No timers that pretend.
- An answer that failed a check is never sent to the browser as an answer.
- Yellow is only for the logo and for text from the filing. Light and dark, from 320 pixels wide, by keyboard and with a screen reader.
- Python and TypeScript tests need no model, network or downloaded data.
- Write the test first, watch it fail, write the code, watch it pass, commit.

## Inputs most likely to cause trouble

1. Ollama or Qdrant stops while a question is running (Tasks 2 and 5).
2. The user asks something else, or closes the tab, before the answer is ready (Tasks 2 and 5).
3. The browser's saved answers are full, damaged or from an older version (Task 4).
4. A quote that covers table rows, or has different spaces from the filing (Tasks 1 and 5).
5. The question names no company, two companies or a quarter (Task 5).

## Files

```
src/filingproof/
  api/app.py           the addresses the browser calls
  api/ask.py           runs one question and sends each step as it happens
  api/shapes.py        what the browser receives
  api/effect.py        how many test questions still find their passage
evals/rankings.py      saves the search rankings of the 24 development questions
evals/targets.json     the targets, used by the report and the screens
web/src/
  api.ts               types and calls
  storage.ts           settings, recent answers and marks, kept in the browser
  App.tsx              frame, screens by address, search box (Cmd+K)
  screens/             Ask, Working, Answer, Filings, Results, Settings
  parts/               pieces used by more than one screen
```

## What the browser receives

`POST /api/ask` with `{question, company?, year?, settings?}` replies with one JSON object per line:

```
{"type": "start", "step": "scope" | "search" | "rank" | "write" | "check"}
{"type": "done", "step": "scope", "scope": {ticker, company, fiscal_year, years, passages}}
{"type": "done", "step": "search" | "rank", "positions": [12, 40, ...]}
{"type": "done", "step": "write"}
{"type": "done", "step": "check", "checks": [{name, status, detail}]}
{"type": "answer", "answer": {...}}        the last line, or one of these two:
{"type": "problem", "kind": "no_company", "message": "..."}
{"type": "error", "message": "Ollama isn't running. Start it with: ollama serve"}
```

`settings` holds any of `search_by`, `candidates`, `rerank`, `passages_read`, `model`, `extra_tries`, `show_nearby`. Anything out of range is refused.

The other addresses: `GET /api/reports`, `/api/results`, `/api/effect` (takes the four search settings) and `/api/models`.

## Tasks

### 1. The engine says what each step found
- `search()` splits into `find_candidates()` and `rank_candidates()`, and `answer()` calls them as two steps. `on_done(step, found)` hears the result of each: the `Scope`, the candidates, the ranked passages, nothing, the checks.
- `find_quote(quote, passage)` in `checks.py` gives the start and end of the quote in the passage text, or `None`.
- Tests: the order and content of `on_done`; the span of a quote over a table row, with other spaces, quote marks and capitals.

### 2. The server answers a question step by step
- `POST /api/ask` as above. One question runs at a time. If the browser goes away, the work stops at the next step.
- Tests: the lines for an answered, corrected, blocked and refused question; a blocked sentence is nowhere in the reply; an unknown setting gives 422; Ollama or Qdrant missing gives an `error` line; a closed connection stops the engine.

### 3. The other addresses, and `filingproof serve`
- Reports: every downloaded report, with `ready` for those in the database. Results: the saved runs and the targets. Effect: from saved rankings, checked against the real development score, 23 of 24. Models: what Ollama has.
- `filingproof serve [--port 8000]` serves the built screens too, or says how to build them.

### 4. Frame, Ask screen and browser storage
- Sidebar that folds, bottom bar on a phone, Cmd+K, company and year choices, example questions on all five companies.
- Tests: storage survives damaged data, and drops the oldest answers when full.

### 5. Working and Answer screens
- The five steps and the passage map, fed by the real lines. Then the answer, checks, source with the quote highlighted, passages and steps. States: answered, corrected, nearby, not found, blocked, problem, error. Stop button.
- Tests: each state from recorded lines; clicking a number shows it in the source; a table row is highlighted.

### 6. Filings, Test results and Settings
- Results show FilingProof beside the plain prompt, every target with its real score, and every question with filters.
- Tests: missed targets are marked in words; a changed search setting is sent with the next question.

### 7. Finish
- Check in a real browser: light, dark, phone width, keyboard. README, GitHub Actions for the web tests, then an independent review.
