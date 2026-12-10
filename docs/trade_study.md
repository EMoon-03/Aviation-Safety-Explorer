# Trade study: cause classifier

**Question:** which approach should classify report narratives by cause?

**Data:** NTSB events with a probable-cause finding, labels at depth 2.
Train on older events, test on the newest 20% (same split for every option).

## Options

| Option | Description |
|---|---|
| A | TF-IDF (1–2 grams) + logistic regression (current baseline) |
| B | Sentence embeddings (e.g. a small open model) + logistic regression |
| C | LLM zero-shot classification with the label list in the prompt |

## Criteria and results

Fill in from your own runs on the real data.

| Criterion | Weight | A | B | C |
|---|---|---|---|---|
| Macro-F1 on held-out events | 40% | | | |
| Inference time per 1,000 reports | 20% | | | |
| Cost per 1,000 reports | 15% | | | |
| Runs offline / air-gapped | 15% | Yes | Yes | Depends on model |
| Explainability (why this label?) | 10% | Top-weighted terms | Weak | Generated rationale |

## Decision

_To fill in: which option, and what result would make you revisit it._
