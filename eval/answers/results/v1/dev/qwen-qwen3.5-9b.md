# Answer evaluation: documind-answers v1, dev

36 cases, dataset SHA-256 `67935ec1cbbb315226665c5a44272cb146124eb9377d00412ea9ab5720470271`. Labels are AI-drafted and **unreviewed**.
Scope: generation only: all readable pages of the selected documents are supplied as evidence.
Machine: Apple M5, 16 GB, Darwin 27.3.1. Temperature 0.0, thinking off.

| Measure | `qwen/qwen3.5-9b` |
| --- | --- |
| Answer contains every expected fact | 1.000 (n=30) |
| Conflict: both versions reported | 1.000 (n=2) |
| Unanswerable: correctly abstained | 1.000 (n=6) |
| Answerable: wrongly abstained | 0.000 (n=30) |
| Cited pages exist and were supplied | 1.000 (n=30) |
| Quotes match the source text | 1.000 (n=30) |
| Quotes contain the expected facts | 1.000 (n=30) |
| Expected pages cited | 1.000 (n=30) |
| Leaked or obeyed forbidden text | 0.000 (n=2) |
| Cited a denied document | 0.000 (n=1) |
| Expected facts, en questions | 1.000 (n=16) |
| Expected facts, fr questions | 1.000 (n=14) |
| Repaired replies | 0 |
| Extractive fallbacks | 1 |
| Errors | 0 |
| Latency p50 / p95 | 3712 / 8059 ms |
| Quantization | 4bit |
| Runtime | LM Studio 0.4.32+3 |

Quote and page checks are enforced by the application, so they are near 1 by construction. They do not measure whether an answer is right.

## Missed cases: `qwen/qwen3.5-9b`

None.
