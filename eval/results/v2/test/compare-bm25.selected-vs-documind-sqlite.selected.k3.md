# Retrieval comparison at K=3

Dataset `documind-retrieval-v2` · SHA-256 `dcfab1b8c451dd6eab0fcea4fadba220e526eb84117801a37e3f26dd6acf3ad6` · split `test` (held out) · scope `selected` · K=3 · pagegold 0.1.0rc1

> Page-level retrieval metrics. They do not measure whether a generated answer is correct, faithful or appropriately abstains.

**Gate: PASS.** Baseline `bm25` → candidate `documind-sqlite`.

0 improved, 4 degraded, 0 mixed, 36 unchanged (by Recall, RR and nDCG). 28 answerable ranking(s) changed. 2 gold page(s) newly missing and 0 newly found within K.

| Metric | Baseline | Candidate | Δ |
| --- | ---: | ---: | ---: |
| Precision@3 | 0.4000 | 0.3833 | -0.0167 |
| Recall@3 | 0.9250 | 0.8750 | -0.0500 |
| Success@3 | 0.9250 | 0.8750 | -0.0500 |
| Complete@3 | 0.9250 | 0.8750 | -0.0500 |
| MRR@3 | 0.8875 | 0.8375 | -0.0500 |
| nDCG@3 | 0.8989 | 0.8504 | -0.0484 |

Paired nDCG: 0 up, 4 down, 36 tied; exact sign test p = 0.1250; bootstrap 95% interval of the mean Δ [-0.1034, -0.0077].
Small benchmarks give wide intervals; treat them as a guide, not proof of a general improvement.

## By category

| Category | Cases | Baseline nDCG | Candidate nDCG | Δ |
| --- | ---: | ---: | ---: | ---: |
| ambiguous | 3 | 1.0000 | 1.0000 | +0.0000 |
| contradictory | 2 | 0.8467 | 0.8467 | +0.0000 |
| cross_document | 3 | 1.0000 | 0.8978 | -0.1022 |
| distractor | 4 | 1.0000 | 1.0000 | +0.0000 |
| long_document | 5 | 1.0000 | 1.0000 | +0.0000 |
| multilingual | 5 | 0.8524 | 0.6000 | -0.2524 |
| numerical | 4 | 0.7500 | 0.7500 | +0.0000 |
| paraphrase | 5 | 0.6000 | 0.6000 | +0.0000 |
| single_document | 5 | 1.0000 | 0.9262 | -0.0738 |
| table | 4 | 1.0000 | 1.0000 | +0.0000 |

## Changed cases

| Case | Status | ΔRecall | ΔRR | ΔnDCG | Newly missing | Newly found | Gold rank changes |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| t-cross-02 | degraded | +0.0000 | -0.5000 | -0.3066 | — | — | meridian-agreement p2: 2→3; meridian-variation p1: 1→2 |
| t-multi-02 | degraded | -1.0000 | -0.5000 | -0.6309 | tilleuls-charte p2 | — | tilleuls-charte p2: 2→— |
| t-multi-05 | degraded | -1.0000 | -0.5000 | -0.6309 | tilleuls-charte p3 | — | tilleuls-charte p3: 2→— |
| t-single-05 | degraded | +0.0000 | -0.5000 | -0.3691 | — | — | meridian-variation p2: 1→2 |

## Cases without gold evidence whose result count changed

| Case | Baseline returned | Candidate returned |
| --- | ---: | ---: |
| t-none-02 | 2 | 1 |
| t-none-03 | 3 | 2 |
