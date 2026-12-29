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

## 4. Qwen 3.5 4B against 9B, 2026-12-29

### Freeze record, written before either model answered these questions

Version 1 cannot compare models fairly: its development questions shaped the rules while 9B was running, and its held-out questions are spent. `documind-answers-v2` was built for this comparison from the questions of `documind-retrieval-v3`. SHA-256 `7900d7b847707248653e227be23b0ba9f174db89d4a138d4fc2c1b7829ed5530`, labels unreviewed.

- 144 cases, 110 of them with an expected answer (8 conflicts) and 34 where declining is right. Of those 34, 24 are **withheld** cases: a real question, without its page, with the most similar wrong pages instead.
- Each case supplies six pages, taken from the recorded search run of the application.
- Same machine, same runtime, both models MLX 4-bit, 8,192 context, temperature 0, thinking off, 512 output tokens. One model is loaded at a time; the embedding model and the private stack stay running for both.
- `backend/app/services/grounded.py` and `grade.py` are unchanged since the freeze in section 2. `run.py` changed: the key setting that private mode now needs, the supplied pages, and memory sampling.

Rule fixed in advance: **9B stays the default** unless 4B is at least level on expected facts, on declining, and on conflicts. If 4B is slightly worse but much faster, it is described as an option for machines with less memory, not as the default. The two-sided sign test is over cases that one model gets right and the other wrong.

This set is spent for prompt or rule tuning once its misses have been read.

### Result

Commit `b095c6e` holds the freeze. Results: [results/v2/comparison](results/v2/comparison). 9B ran first, then 4B, on a MacBook Air M5 with 16 GB.

| Measure | 9B | 4B | Only 9B right / only 4B right, p |
| --- | ---: | ---: | --- |
| Every expected fact present | 93 of 110 | 90 of 110 | 11 / 8, 0.65 |
| English / French | 71 of 80 / 22 of 30 | 66 of 80 / 24 of 30 | |
| Declined when it should | 32 of 34 | 30 of 34 | 4 / 2, 0.69 |
| Conflicts: both versions reported | 4 of 8 | 4 of 8 | 2 / 2, 1.00 |
| Declined although the page was there | 5 of 110 | 8 of 110 | |
| Quotes contain the expected facts | 93 of 105 | 90 of 102 | |
| Quote present on the cited page | 107 of 107 | 106 of 106 | enforced by the application |
| Extractive fallbacks | 12 | 12 | |
| Latency p50 / p95 | 11.8 s / 20.9 s | 5.0 s / 9.8 s | |
| Free memory, median / lowest | 20% / 11% | 30% / 16% | |
| Swap used, start / highest | 5.8 / 8.1 GB | 6.9 / 6.9 GB | |

**By the rule fixed in advance, 9B stays the default**: 4B is not level on facts or on declining. The differences are small enough to be chance, so this does not show that 9B is better.

Reading the misses:

- **4B gave another company's figure as the answer in two of the 24 withheld cases** (`h01`, `h04`): asked about Heron, it quoted Osprey's contract. 9B gave no wrong figure there; its two misses were a hedged reply and a useless fallback passage.
- 9B gave two wrong answers with valid quotes: `h17` (three days instead of forty-five minutes) and `h21` (the old lead time instead of the amended one). 4B gave two as well: `h24` and `h27`, each reporting only one of two versions.
- **The extractive fallback is a weakness of the application, not of a model.** After a rejected reply it can quote the wrong contract (`d05`) or only a page header (`d28`, `d51`). All four conflicts missed by 9B ended there. The rule that rejects a reply with an unsupported figure caused most of these; the rejected text is not stored, so whether it was right is unknown.
- Paraphrases were often declined although the page was supplied: 5 times by 9B and 7 times by 4B.

Limits: memory and swap are for the whole machine, with Docker, the embedding model and other applications running. 9B ran first and pushed other programs into swap, which may have slowed it and left more room for 4B. Prompts and rules were developed with 9B, which favours it. The facts are matched as words, so a right word in a wrong sentence passes.

Nothing was changed in response. These questions must not be reused as a test after a fix.
