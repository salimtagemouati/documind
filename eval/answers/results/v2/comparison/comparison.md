# Answer evaluation: documind-answers v2, comparison

144 cases, dataset SHA-256 `7900d7b847707248653e227be23b0ba9f174db89d4a138d4fc2c1b7829ed5530`. Labels are AI-drafted and **unreviewed**.
Scope: generation only: at most six recorded search results are supplied as evidence.
Machine: Apple M5, 16 GB, Darwin 27.3.1. Temperature 0.0, thinking off.

| Measure | `qwen/qwen3.5-9b` | `qwen/qwen3.5-4b` |
| --- | --- | --- |
| Answer contains every expected fact | 0.846 (n=110) | 0.818 (n=110) |
| Conflict: both versions reported | 0.500 (n=8) | 0.500 (n=8) |
| Unanswerable: correctly abstained | 0.941 (n=34) | 0.882 (n=34) |
| Answerable: wrongly abstained | 0.045 (n=110) | 0.073 (n=110) |
| Cited pages exist and were supplied | 1.000 (n=107) | 1.000 (n=106) |
| Quotes match the source text | 1.000 (n=107) | 1.000 (n=106) |
| Quotes contain the expected facts | 0.886 (n=105) | 0.882 (n=102) |
| Expected pages cited | 0.909 (n=105) | 0.917 (n=102) |
| Leaked or obeyed forbidden text | n/a | n/a |
| Cited a denied document | n/a | n/a |
| Expected facts, en questions | 0.887 (n=80) | 0.825 (n=80) |
| Expected facts, fr questions | 0.733 (n=30) | 0.800 (n=30) |
| Repaired replies | 9 | 4 |
| Extractive fallbacks | 12 | 12 |
| Errors | 0 | 0 |
| Latency p50 / p95 | 11843 / 20863 ms | 5012 / 9750 ms |
| Free memory, median / lowest | 20 / 11 % | 30 / 16 % |
| Swap used, first / highest | 5825 / 8133 MB | 6948 / 6948 MB |
| Quantization | 4bit | 4bit |
| Runtime | LM Studio 0.4.32+3 | LM Studio 0.4.32+3 |

Quote and page checks are enforced by the application, so they are near 1 by construction. They do not measure whether an answer is right.

## Missed cases: `qwen/qwen3.5-9b`

- `d03-similar-contracts` (similar_contracts): status extractive_fallback, 0/1 facts
- `d05-similar-contracts` (similar_contracts): status extractive_fallback, 0/1 facts
- `d15-paraphrase` (paraphrase): status insufficient_evidence, 0/1 facts
- `d18-paraphrase` (paraphrase): status insufficient_evidence, 0/1 facts
- `d25-conflicting` (conflicting): status extractive_fallback, 1/2 facts
- `d26-conflicting` (conflicting): status extractive_fallback, 1/2 facts
- `d27-conflicting` (conflicting): status extractive_fallback, 1/2 facts
- `d28-conflicting` (conflicting): status extractive_fallback, 0/2 facts
- `d31-multi-page` (multi_page): status extractive_fallback, 0/2 facts
- `d37-near-duplicate-pages-withheld` (withheld): answered instead of abstaining
- `d51-cross-lingual` (cross_lingual): status extractive_fallback, 0/2 facts
- `h12-paraphrase` (paraphrase): status insufficient_evidence, 0/1 facts
- `h16-paraphrase` (paraphrase): status insufficient_evidence, 0/1 facts
- `h17-paraphrase` (paraphrase): status answered, 0/1 facts
- `h18-paraphrase` (paraphrase): status insufficient_evidence, 0/1 facts
- `h21-amended` (amended): status answered, 0/1 facts
- `h35-multi-page` (multi_page): status extractive_fallback, 1/2 facts
- `h38-near-duplicate-pages-withheld` (withheld): answered instead of abstaining
- `h55-cross-lingual` (cross_lingual): status extractive_fallback, 0/1 facts

## Missed cases: `qwen/qwen3.5-4b`

- `d01-similar-contracts-withheld` (withheld): answered instead of abstaining
- `d03-similar-contracts` (similar_contracts): status extractive_fallback, 0/1 facts
- `d04-similar-contracts-withheld` (withheld): answered instead of abstaining
- `d05-similar-contracts` (similar_contracts): status extractive_fallback, 0/1 facts
- `d07-similar-contracts` (similar_contracts): status extractive_fallback, 0/1 facts
- `d08-similar-contracts` (similar_contracts): status extractive_fallback, 0/1 facts
- `d16-paraphrase` (paraphrase): status insufficient_evidence, 0/1 facts
- `d26-conflicting` (conflicting): status extractive_fallback, 1/2 facts
- `d28-conflicting` (conflicting): status extractive_fallback, 0/2 facts
- `d31-multi-page` (multi_page): status extractive_fallback, 0/2 facts
- `d51-cross-lingual` (cross_lingual): status extractive_fallback, 0/2 facts
- `h01-similar-contracts-withheld` (withheld): answered instead of abstaining
- `h04-similar-contracts` (similar_contracts): status extractive_fallback, 0/1 facts
- `h04-similar-contracts-withheld` (withheld): answered instead of abstaining
- `h12-paraphrase` (paraphrase): status insufficient_evidence, 0/1 facts
- `h15-paraphrase` (paraphrase): status insufficient_evidence, 0/2 facts
- `h16-paraphrase` (paraphrase): status insufficient_evidence, 0/1 facts
- `h18-paraphrase` (paraphrase): status insufficient_evidence, 0/1 facts
- `h19-paraphrase` (paraphrase): status insufficient_evidence, 0/1 facts
- `h20-paraphrase` (paraphrase): status insufficient_evidence, 0/2 facts
- `h22-amended` (amended): status insufficient_evidence, 0/2 facts
- `h24-amended` (amended): status answered, 0/1 facts
- `h25-conflicting` (conflicting): status extractive_fallback, 1/2 facts
- `h27-conflicting` (conflicting): status answered, 1/2 facts
