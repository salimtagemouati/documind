# Answer experiments

Dataset `documind-answers` v1, SHA-256 `67935ec1cbbb315226665c5a44272cb146124eb9377d00412ea9ab5720470271`. Scope: generation only. The held-out split has not been scored.

## 1. First development run, 2026-12-29

`qwen/qwen3.5-9b`, MLX 4-bit, LM Studio 0.4.32, 8192 context, temperature 0, thinking off. Other work was running on the machine, so its timings are not used.

| Measure | Result |
| --- | --- |
| Every expected fact present | 28 of 30 |
| Conflict: both versions reported | 0 of 2 |
| Correct abstention | 6 of 6 |
| False abstention | 0 of 30 |
| Extractive fallbacks | 3 |
| Repairs that succeeded | 0 of 3 |

Causes of the three fallbacks:

- `dev-conflict-01` and `dev-conflict-02`: **a defect in our validation.** The model reported both versions and quoted both, but named its source "Amendment 1", and the check treated "1" as an unsupported figure.
- `dev-warranty-02`: the model corrupted a French word inside a quote ("mécanmechanismes") and repeated it on repair. Rejecting the quote was right. The extract that replaced it contained the correct fact.

Change made after seeing these cases: a numbered label is no longer checked as a figure when it occurs in the name of a cited document. Any other use of the same number is still checked. Both conflict cases then passed when run alone.

Not changed: quotes are not matched approximately. A near match could hide a dropped "not".

Open: the repair step has not helped yet. At temperature 0 the model tends to repeat its first reply.

## 2. Second development run, 2026-12-29

Same model and settings, after the label change. Results: [results/v1/dev](results/v1/dev). Facts 30 of 30, conflicts 2 of 2, abstention 6 of 6, one extractive fallback (`dev-warranty-02`), no repairs that succeeded. Median 3.7 s, p95 8.1 s, with a browser session running for part of the time. One rule was changed after reading these cases, so this is not an unbiased estimate.

### Freeze record

At 2026-12-29T17:07:25Z, before any held-out question was asked, these were frozen: model `qwen/qwen3.5-9b` (MLX 4-bit, LM Studio 0.4.32), 8192 context, temperature 0, thinking off, 512 output tokens.

| File | SHA-256 |
| --- | --- |
| `backend/app/services/grounded.py` | `37708f4b59bcebbe48bbd55979f81b3442ef4e468bce77e90542c30816f1f2a7` |
| `eval/answers/grade.py` | `0d5c5c117721e6723a2e993e7f7de7ed3a48093ee490e5c0b18149d88f1e3ff2` |
| `eval/answers/run.py` | `5b84c3824d112269d8e85479d0cc1fce3cf4e615b7223d32fa90d974f212f86c` |
| `eval/answers/datasets/v1/dataset.json` | `67935ec1cbbb315226665c5a44272cb146124eb9377d00412ea9ab5720470271` |

The held-out split is scored once with this configuration. Choosing between models must use the development split.

## 3. Held-out split, scored once, 2026-12-29

Frozen configuration above, 30 cases. Results: [results/v1/heldout](results/v1/heldout).

| Measure | Result |
| --- | --- |
| Every expected fact present | 24 of 25 (English 12 of 13, French 12 of 12) |
| Unanswerable questions declined | 5 of 5 |
| Answerable questions wrongly declined | 0 of 25 |
| Conflicting documents: both versions reported | 0 of 1 |
| Latency p50 / p95 | 4.3 s / 6.7 s |

The miss is `heldout-conflict-01`. The validator rejected both replies with `unsupported_figure`, and the extractive fallback quoted only one of the two versions. The rejected text is not stored, so whether the model or the validator was wrong is unknown. Nothing was changed in response, and this split must not be used for tuning. Conflicting documents are the weakest area measured: 2 of 2 on dev only after a rule change, 0 of 1 here.
