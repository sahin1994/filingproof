# Tests of the answers

These ask the whole app real questions and score what comes back. They need the filings, Qdrant and Ollama running. The code tests in [`tests/`](../tests) need none of that.

| Set | Questions | Used for |
|---|---|---|
| [`dev.json`](questions/dev.json) | 30, Apple and Walmart | Tuning. It can't prove quality |
| [`fresh.json`](questions/fresh.json) | 60, five companies, 15 with no answer | The real test. Written before any score was seen |
| [`figures.json`](questions/figures.json) | 261, made from the SEC's own numbers | Figures: revenue, net income, total assets and seven more. Its mistakes were used to fix the checks, so it isn't a blind test |
| [`steps.json`](questions/steps.json) | 48, made from the SEC's own numbers, 8 with no answer | The real test of the agent: comparisons, changes, margins and rankings |
| [`steps-dev.json`](questions/steps-dev.json) | 12, written by hand | Tuning the agent |

The first three sets are asked twice. **Approach B** is FilingProof: a quote, four checks and a second try. **Approach A** uses the same search and the same model, with a plain prompt and no checks.

```bash
uv run python -m evals.run --set fresh --approach b   # ask and score. A stopped run carries on
uv run python -m evals.mark evals/results/fresh-b.json evals/results/fresh-a.json   # a person marks the text answers
uv run python -m evals.report                         # write docs/results.md
```

Code marks the figures and the refusals. A person marks text answers right or wrong, because in the trial a model used as the judge approved a wrong one. The answers of both versions are mixed and unnamed, so the person can't favour one.

The agent has its own script. It grades the figures the answer used, the calculation and the winner, so the wording can't help or hurt:

```bash
uv run python -m evals.steps --set steps
```

To compare a setting, change it for one run and give the results their own name:

```bash
FILINGPROOF_CANDIDATES=10 uv run python -m evals.run --set fresh --approach b --name fresh-b-10
```
