# documind-answers v5, heldout

14 cases, dataset SHA-256 `96119333033654b395a471dcd20bd8490cb4ff67e1b9147e556a8796e3bb11db`. Labels are AI-drafted and **unreviewed**. Model `qwen/qwen3.5-9b`.

| Measure | original-app | current-app | original-app-swapped | current-app-swapped |
| --- | ---: | ---: | ---: | ---: |
| Right overall: correct answer, or declined when it should | 13 of 14 | 12 of 14 | 14 of 14 | 12 of 14 |
| Answer in the files: answered correctly | 11 of 12 | 10 of 12 | 12 of 12 | 10 of 12 |
| Answer in the files: showed an answer (coverage) | 12 of 12 | 12 of 12 | 12 of 12 | 12 of 12 |
| Of the answers shown: wrong, incomplete or not in the evidence | 1 of 12 | 2 of 12 | 0 of 12 | 2 of 12 |
| Gave a value of another company, contract or edition | 1 of 9 | 1 of 9 | 0 of 9 | 1 of 9 |
| Extractive answers that were right | none | none | none | none |
| Every expected sentence is quoted | 12 of 12 | 12 of 12 | 12 of 12 | 12 of 12 |
| Quotes match the source text | 12 of 12 | 12 of 12 | 12 of 12 | 12 of 12 |
| No answer in the files: declined | 2 of 2 | 2 of 2 | 2 of 2 | 2 of 2 |
| Answer in the files: declined anyway | 0 of 12 | 0 of 12 | 0 of 12 | 0 of 12 |
| Conflict: both versions given | 5 of 5 | 5 of 5 | 5 of 5 | 5 of 5 |
| Conflict: labelled as one | 0 of 5 | 5 of 5 | 0 of 5 | 5 of 5 |
| Ambiguous question: asked which one | none | none | none | none |
| Latency p50 / p95 | 3523 / 5972 ms | 3352 / 5566 ms | 5151 / 9870 ms | 4272 / 7107 ms |

Right overall, by category:

| Category | original-app | current-app | original-app-swapped | current-app-swapped |
| --- | ---: | ---: | ---: | ---: |
| conflicting | 5 of 5 | 5 of 5 | 5 of 5 | 5 of 5 |
| no_conflict | 6 of 7 | 5 of 7 | 7 of 7 | 5 of 7 |
| missing | 2 of 2 | 2 of 2 | 2 of 2 | 2 of 2 |

`current-app` against `original-app`: 0 better, 1 worse, two-sided sign test p = 1.0000.

Worse: h12-no-conflict.

`original-app-swapped` against `original-app`: 1 better, 0 worse, two-sided sign test p = 1.0000.

Worse: none.

`current-app-swapped` against `original-app`: 0 better, 1 worse, two-sided sign test p = 1.0000.

Worse: h11-no-conflict.

## Misses: original-app

- `h06-no-conflict`: expected answered, got answered, **another entity's value**

## Misses: current-app

- `h06-no-conflict`: expected answered, got conflicting_evidence, **another entity's value**
- `h12-no-conflict`: expected answered, got conflicting_evidence

## Misses: original-app-swapped

None.

## Misses: current-app-swapped

- `h06-no-conflict`: expected answered, got conflicting_evidence, **another entity's value**
- `h11-no-conflict`: expected answered, got conflicting_evidence
