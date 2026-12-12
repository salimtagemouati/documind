# Retrieval comparison at K=3

Dataset `documind-retrieval-v2` · SHA-256 `dcfab1b8c451dd6eab0fcea4fadba220e526eb84117801a37e3f26dd6acf3ad6` · split `test` (held out) · scope `corpus` · K=3 · pagegold 0.1.0rc1

> Page-level retrieval metrics. They do not measure whether a generated answer is correct, faithful or appropriately abstains.

**Gate: PASS.** Baseline `bm25` → candidate `chargram-2-4`.

3 improved, 2 degraded, 0 mixed, 35 unchanged (by Recall, RR and nDCG). 40 answerable ranking(s) changed. 1 gold page(s) newly missing and 1 newly found within K.

| Metric | Baseline | Candidate | Δ |
| --- | ---: | ---: | ---: |
| Precision@3 | 0.3833 | 0.3833 | +0.0000 |
| Recall@3 | 0.8750 | 0.8875 | +0.0125 |
| Success@3 | 0.8750 | 0.9000 | +0.0250 |
| Complete@3 | 0.8750 | 0.8750 | +0.0000 |
| MRR@3 | 0.8333 | 0.8625 | +0.0292 |
| nDCG@3 | 0.8472 | 0.8622 | +0.0150 |

Paired nDCG: 3 up, 2 down, 35 tied; exact sign test p = 1.0000; bootstrap 95% interval of the mean Δ [-0.0317, +0.0655].
Small benchmarks give wide intervals; treat them as a guide, not proof of a general improvement.

## By category

| Category | Cases | Baseline nDCG | Candidate nDCG | Δ |
| --- | ---: | ---: | ---: | ---: |
| ambiguous | 3 | 1.0000 | 1.0000 | +0.0000 |
| contradictory | 2 | 0.8467 | 0.9599 | +0.1131 |
| cross_document | 3 | 1.0000 | 0.8710 | -0.1290 |
| distractor | 4 | 1.0000 | 1.0000 | +0.0000 |
| long_document | 5 | 1.0000 | 1.0000 | +0.0000 |
| multilingual | 5 | 0.5000 | 0.6000 | +0.1000 |
| numerical | 4 | 0.6734 | 0.8311 | +0.1577 |
| paraphrase | 5 | 0.6000 | 0.6000 | +0.0000 |
| single_document | 5 | 1.0000 | 1.0000 | +0.0000 |
| table | 4 | 1.0000 | 0.9077 | -0.0923 |

## Changed cases

| Case | Status | ΔRecall | ΔRR | ΔnDCG | Newly missing | Newly found | Gold rank changes |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| t-cross-02 | degraded | -0.5000 | +0.0000 | -0.3869 | meridian-agreement p2 | — | meridian-agreement p2: 2→4 |
| t-table-01 | degraded | +0.0000 | -0.5000 | -0.3691 | — | — | meridian-agreement p2: 1→2 |
| t-conflict-02 | improved | +0.0000 | +0.5000 | +0.2263 | — | — | ashford-notice p1: 2→1 |
| t-multi-03 | improved | +0.0000 | +0.6667 | +0.5000 | — | — | meridian-agreement p1: 3→1 |
| t-num-01 | improved | +1.0000 | +0.5000 | +0.6309 | — | hillcrest-solar p2 | hillcrest-solar p2: —→2 |
