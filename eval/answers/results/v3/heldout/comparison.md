# documind-answers v3, heldout

58 cases, dataset SHA-256 `a1e88c34f4defc1fa0c412eb31eebbaec2d6df108fff6458876f9efc08b97594`. Labels are AI-drafted and **unreviewed**. Model `qwen/qwen3.5-9b`.

| Measure | original | current |
| --- | ---: | ---: |
| Right overall: correct answer, or declined when it should | 51 of 58 | 54 of 58 |
| Answer in the files: answered correctly | 35 of 42 | 38 of 42 |
| Answer in the files: showed an answer (coverage) | 42 of 42 | 40 of 42 |
| Of the answers shown: wrong, incomplete or not in the evidence | 7 of 42 | 2 of 40 |
| Gave a value of another company, contract or edition | 5 of 51 | 0 of 51 |
| Extractive answers that were right | 10 of 16 | 1 of 1 |
| Every expected sentence is quoted | 36 of 42 | 34 of 40 |
| Quotes match the source text | 42 of 42 | 40 of 40 |
| No answer in the files: declined | 16 of 16 | 16 of 16 |
| Answer in the files: declined anyway | 0 of 42 | 2 of 42 |
| Conflict: both versions given | 3 of 4 | 4 of 4 |
| Conflict: labelled as one | 0 of 4 | 3 of 4 |
| Ambiguous question: asked which one | 0 of 3 | 3 of 3 |
| Latency p50 / p95 | 4749 / 20925 ms | 6238 / 23355 ms |

Right overall, by category:

| Category | original | current |
| --- | ---: | ---: |
| similar_contracts | 2 of 6 | 6 of 6 |
| wrong_entity | 6 of 6 | 6 of 6 |
| missing | 5 of 5 | 5 of 5 |
| conflicting | 3 of 4 | 4 of 4 |
| superseded | 5 of 5 | 5 of 5 |
| dates_amounts | 3 of 4 | 4 of 4 |
| misleading_header | 3 of 3 | 3 of 3 |
| ambiguous | 3 of 3 | 3 of 3 |
| cross_language | 4 of 5 | 4 of 5 |
| multi_document | 4 of 4 | 2 of 4 |
| answerable | 7 of 7 | 7 of 7 |
| sections | 6 of 6 | 5 of 6 |

`current` against `original`: 6 better, 3 worse, two-sided sign test p = 0.5078.

Worse: h44-multi-document, h45-multi-document, h54-sections.

## Misses: original

- `h01-similar-contracts`: expected answered, got extractive_fallback, **another entity's value**
- `h02-similar-contracts`: expected answered, got extractive_fallback, **another entity's value**
- `h05-similar-contracts`: expected answered, got answered, **another entity's value**
- `h06-similar-contracts`: expected answered, got extractive_fallback, **another entity's value**
- `h21-conflicting`: expected conflict, got extractive_fallback
- `h28-dates-amounts`: expected answered, got extractive_fallback, **another entity's value**
- `h41-cross-language`: expected answered, got extractive_fallback

## Misses: current

- `h41-cross-language`: expected answered, got insufficient_evidence
- `h44-multi-document`: expected answered, got insufficient_evidence
- `h45-multi-document`: expected answered, got needs_clarification
- `h54-sections`: expected answered, got answered
