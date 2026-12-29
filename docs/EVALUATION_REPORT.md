# Evaluation report, 2026-12-29

Three separate questions, three separate measurements. No combined score is given.

**All documents are fictional. All expected answers were drafted with AI and are unreviewed.** The sets are small, so one case moves a rate by 3 to 4 points.

## 1. Does the model answer correctly from the right pages?

`documind-answers-v1`, `qwen/qwen3.5-9b`, every readable page of the selected documents supplied. Graded by rules on typed facts and quotes.

| Measure | Development | Held-out |
| --- | --- | --- |
| Every expected fact present | 30 of 30 | 24 of 25 |
| English / French | 16 of 16 / 14 of 14 | 12 of 13 / 12 of 12 |
| Unanswerable questions declined | 6 of 6 | 5 of 5 |
| Conflicts reported | 2 of 2 | 0 of 1 |
| Quote present on the cited page | 30 of 30 | 25 of 25 |

The last row is enforced by the application and says nothing about correctness. The first development run scored 28 of 30; both misses came from a validation rule that treated "Amendment 1" as an unsupported figure. It was fixed before the held-out split was scored, once. Log: [eval/answers/EXPERIMENTS.md](../eval/answers/EXPERIMENTS.md).

## 2. Does search find the right page?

`documind-retrieval-v2`, dev split, 40 questions with evidence, selected scope, K=3.

| Pipeline | Recall@3 | nDCG@3 |
| --- | ---: | ---: |
| Demo (SQLite) | 0.9500 | 0.8543 |
| Private, keywords only | 1.0000 | 0.9189 |
| Private, keywords and Qwen3 embeddings | 1.0000 | 0.9189 |
| Private, keywords and Nomic embeddings | 1.0000 | 0.9189 |
| BM25 reference | 1.0000 | 0.9202 |

Differences between pipelines are not statistically significant here. The test split was not scored for the private pipeline. Details: [eval/EXPERIMENTS.md, section 3](../eval/EXPERIMENTS.md).

## 3. Do the parts work together?

`scripts/private_e2e.py` against the running stack with the real model: 37 of 37 checks, last run with Qwen embeddings in 41 s, covering answers, abstention, sharing, revocation, history, audit and network isolation.

## Speed and memory

MacBook Air M5, 16 GB, model already loaded:

| | |
| --- | --- |
| Answer, p50 / p95 | 4.3 s / 6.7 s (30 held-out questions, one at a time) |
| Search only | about 60 ms per question |
| Model load | about 17 s |
| Five containers, idle | about 440 MB |
| Answer model | 5.98 GB on disk; free memory 71% to 26% while running |
| With the Qwen embedding model and the containers | free memory about 15% |

Pages were short. Longer evidence will be slower. Concurrent users were not measured: one answer is generated at a time and others wait.

## Not established

- Quality on real, long, scanned or badly formatted documents
- Whether embeddings improve results: neither model changed the score, and Qwen alone ranked no better than Nomic
- How other models compare
- Reliable reporting of conflicting documents
- Whether the expected answers are themselves right: a human should follow [RUBRIC.md](../eval/answers/RUBRIC.md)
