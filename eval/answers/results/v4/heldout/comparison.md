# documind-answers v4, heldout

26 cases, dataset SHA-256 `7160b1b6bb3cbc24e9ab717833e080fb07b2c24a16ab5911633d3ba6e7413584`. Labels are AI-drafted and **unreviewed**. Model `qwen/qwen3.5-9b`.

| Measure | original | current |
| --- | ---: | ---: |
| Right overall: correct answer, or declined when it should | 23 of 26 | 25 of 26 |
| Answer in the files: answered correctly | 15 of 18 | 17 of 18 |
| Answer in the files: showed an answer (coverage) | 18 of 18 | 18 of 18 |
| Of the answers shown: wrong, incomplete or not in the evidence | 3 of 18 | 1 of 18 |
| Gave a value of another company, contract or edition | 2 of 23 | 0 of 23 |
| Extractive answers that were right | 2 of 5 | none |
| Every expected sentence is quoted | 11 of 18 | 12 of 18 |
| Quotes match the source text | 18 of 18 | 18 of 18 |
| No answer in the files: declined | 8 of 8 | 8 of 8 |
| Answer in the files: declined anyway | 0 of 18 | 0 of 18 |
| Conflict: both versions given | 1 of 2 | 2 of 2 |
| Conflict: labelled as one | 0 of 2 | 1 of 2 |
| Ambiguous question: asked which one | 0 of 1 | 1 of 1 |
| Latency p50 / p95 | 3485 / 10820 ms | 4995 / 11106 ms |

Right overall, by category:

| Category | original | current |
| --- | ---: | ---: |
| similar_contracts | 2 of 3 | 3 of 3 |
| wrong_entity | 3 of 3 | 3 of 3 |
| missing | 2 of 2 | 2 of 2 |
| misleading_header | 1 of 1 | 1 of 1 |
| conflicting | 1 of 2 | 2 of 2 |
| superseded | 2 of 2 | 2 of 2 |
| dates_amounts | 0 of 1 | 1 of 1 |
| ambiguous | 1 of 1 | 1 of 1 |
| sections | 6 of 6 | 6 of 6 |
| multi_document | 2 of 2 | 1 of 2 |
| cross_language | 1 of 1 | 1 of 1 |
| answerable | 2 of 2 | 2 of 2 |

`current` against `original`: 3 better, 1 worse, two-sided sign test p = 0.6250.

Worse: h22-multi-document.

## Misses: original

- `h02-similar-contracts`: expected answered, got extractive_fallback, **another entity's value**
- `h10-conflicting`: expected conflict, got extractive_fallback
- `h14-dates-amounts`: expected answered, got extractive_fallback, **another entity's value**

## Misses: current

- `h22-multi-document`: expected answered, got answered
