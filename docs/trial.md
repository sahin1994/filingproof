# What the trial showed

Before designing the app, a short trial tested each step on real filings: 12 Apple and Walmart annual reports, cut into 2,730 passages, and 30 questions (24 with an answer, 6 without). The scripts were throwaway. The questions and answers are kept in [`evals/questions/dev.json`](../evals/questions/dev.json).

It is a small test, and the prompt was tuned on the same questions, so read the numbers as early signs, not proof.

## Splitting: does a figure stay with its name and year?

774 table figures from Apple, Walmart and FedEx, checked for the figure, its row name and its year in the same passage.

| Setup | Kept together |
|---|---|
| **edgartools + LangChain + a rule that keeps tables whole** | **100%** |
| sec2md + LangChain + the same kind of rule | 99.9% |
| LangChain on the raw HTML | 99.7%, but no section names and 7% of pieces too long |
| edgartools + LangChain | 99.2% |
| LlamaIndex | 83.5% to 87.6% |
| Docling | 35.3% with the settings tried |

LangChain's two heading-based HTML splitters returned each report as one giant piece. The three filings tested have no heading tags, only bold text.

## Search: is the expected passage in the top 8?

| Setup | Found, out of 24 |
|---|---|
| Keyword only | 10 |
| Meaning only | 20 |
| **Company and year filter, both searches merged, then ranked again** | **23** |

## Answers: can the model prove what it says?

| | Free answers | With an exact quote, checked in code |
|---|---|---|
| Main answer right | 23 of 24, with 2 clear mistakes | 24 of 24 |
| Refused when there was no answer | 6 of 6 | 6 of 6 |
| Quote found word for word in the filing | | 24 of 24 |

The number check flagged three answers: two real slips and one false alarm on a date. A second try fixed one of the two slips. Answers took about 4 seconds on a laptop.

## What didn't work

- **A model as the judge.** Two models were asked whether a sentence matched its source. Both approved one that misread Apple's tax charge. That is why the checks are plain code.
- **Asking for JSON.** The model ignored the fixed format with thinking turned off, so it replies in three plain lines.
- **Taking the fiscal year from the wording.** 338 of 600 annual reports never say "fiscal 20XX".
