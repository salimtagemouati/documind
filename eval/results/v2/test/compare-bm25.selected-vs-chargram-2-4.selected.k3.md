# Retrieval comparison at K=3

Dataset `documind-retrieval-v2` · SHA-256 `dcfab1b8c451dd6eab0fcea4fadba220e526eb84117801a37e3f26dd6acf3ad6` · split `test` (held out) · scope `selected` · K=3 · pagegold 0.1.0rc1

> Page-level retrieval metrics. They do not measure whether a generated answer is correct, faithful or appropriately abstains.

**Gate: PASS.** Baseline `bm25` → candidate `chargram-2-4`.

5 improved, 2 degraded, 0 mixed, 33 unchanged (by Recall, RR and nDCG). 26 answerable ranking(s) changed. 1 gold page(s) newly missing and 3 newly found within K.

| Metric | Baseline | Candidate | Δ |
| --- | ---: | ---: | ---: |
| Precision@3 | 0.4000 | 0.4167 | +0.0167 |
| Recall@3 | 0.9250 | 0.9875 | +0.0625 |
| Success@3 | 0.9250 | 1.0000 | +0.0750 |
| Complete@3 | 0.9250 | 0.9750 | +0.0500 |
| MRR@3 | 0.8875 | 0.9417 | +0.0542 |
| nDCG@3 | 0.8989 | 0.9449 | +0.0460 |

Paired nDCG: 5 up, 2 down, 33 tied; exact sign test p = 0.4531; bootstrap 95% interval of the mean Δ [-0.0070, +0.1006].
Small benchmarks give wide intervals; treat them as a guide, not proof of a general improvement.

## By category

| Category | Cases | Baseline nDCG | Candidate nDCG | Δ |
| --- | ---: | ---: | ---: | ---: |
| ambiguous | 3 | 1.0000 | 1.0000 | +0.0000 |
| contradictory | 2 | 0.8467 | 0.9599 | +0.1131 |
| cross_document | 3 | 1.0000 | 0.8710 | -0.1290 |
| distractor | 4 | 1.0000 | 1.0000 | +0.0000 |
| long_document | 5 | 1.0000 | 1.0000 | +0.0000 |
| multilingual | 5 | 0.8524 | 0.9000 | +0.0476 |
| numerical | 4 | 0.7500 | 0.9077 | +0.1577 |
| paraphrase | 5 | 0.6000 | 0.8262 | +0.2262 |
| single_document | 5 | 1.0000 | 1.0000 | +0.0000 |
| table | 4 | 1.0000 | 1.0000 | +0.0000 |

## Changed cases

| Case | Status | ΔRecall | ΔRR | ΔnDCG | Newly missing | Newly found | Gold rank changes |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| t-cross-02 | degraded | -0.5000 | +0.0000 | -0.3869 | meridian-agreement p2 | — | meridian-agreement p2: 2→4 |
| t-multi-02 | degraded | +0.0000 | -0.1667 | -0.1309 | — | — | tilleuls-charte p2: 2→3 |
| t-conflict-02 | improved | +0.0000 | +0.5000 | +0.2263 | — | — | ashford-notice p1: 2→1 |
| t-multi-05 | improved | +0.0000 | +0.5000 | +0.3691 | — | — | tilleuls-charte p3: 2→1 |
| t-num-01 | improved | +1.0000 | +0.5000 | +0.6309 | — | hillcrest-solar p2 | hillcrest-solar p2: —→2 |
| t-para-02 | improved | +1.0000 | +0.3333 | +0.5000 | — | meridian-agreement p2 | meridian-agreement p2: —→3 |
| t-para-04 | improved | +1.0000 | +0.5000 | +0.6309 | — | hillcrest-solar p1 | hillcrest-solar p1: —→2 |

## Cases without gold evidence whose result count changed

| Case | Baseline returned | Candidate returned |
| --- | ---: | ---: |
| t-none-01 | 2 | 3 |
| t-none-02 | 2 | 3 |
