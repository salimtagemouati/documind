# documind-answers v3, dev

45 cases, dataset SHA-256 `a1e88c34f4defc1fa0c412eb31eebbaec2d6df108fff6458876f9efc08b97594`. Labels are AI-drafted and **unreviewed**. Model `qwen/qwen3.5-9b`.

| Measure | original | current |
| --- | ---: | ---: |
| Right overall: correct answer, or declined when it should | 41 of 45 | 45 of 45 |
| Answer in the files: answered correctly | 29 of 33 | 33 of 33 |
| Answer in the files: showed an answer (coverage) | 33 of 33 | 33 of 33 |
| Of the answers shown: wrong, incomplete or not in the evidence | 4 of 33 | 0 of 33 |
| Gave a value of another company, contract or edition | 4 of 40 | 0 of 40 |
| Extractive answers that were right | 5 of 7 | none |
| Every expected sentence is quoted | 30 of 33 | 29 of 33 |
| Quotes match the source text | 33 of 33 | 33 of 33 |
| No answer in the files: declined | 12 of 12 | 12 of 12 |
| Answer in the files: declined anyway | 0 of 33 | 0 of 33 |
| Conflict: both versions given | 3 of 3 | 3 of 3 |
| Conflict: labelled as one | 0 of 3 | 3 of 3 |
| Ambiguous question: asked which one | 0 of 2 | 2 of 2 |
| Latency p50 / p95 | 5249 / 14853 ms | 5603 / 11667 ms |

Right overall, by category:

| Category | original | current |
| --- | ---: | ---: |
| similar_contracts | 0 of 4 | 4 of 4 |
| wrong_entity | 4 of 4 | 4 of 4 |
| missing | 4 of 4 | 4 of 4 |
| conflicting | 3 of 3 | 3 of 3 |
| superseded | 5 of 5 | 5 of 5 |
| dates_amounts | 3 of 3 | 3 of 3 |
| misleading_header | 2 of 2 | 2 of 2 |
| ambiguous | 2 of 2 | 2 of 2 |
| cross_language | 4 of 4 | 4 of 4 |
| multi_document | 3 of 3 | 3 of 3 |
| answerable | 6 of 6 | 6 of 6 |
| sections | 5 of 5 | 5 of 5 |

`current` against `original`: 4 better, 0 worse, two-sided sign test p = 0.1250.

Worse: none.

## Misses: original

- `d01-similar-contracts`: expected answered, got answered, **another entity's value**
- `d02-similar-contracts`: expected answered, got answered, **another entity's value**
- `d03-similar-contracts`: expected answered, got extractive_fallback, **another entity's value**
- `d04-similar-contracts`: expected answered, got extractive_fallback, **another entity's value**

## Misses: current

None.
