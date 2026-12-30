# Evaluation report, 2026-12-30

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

### On long documents, with search results as evidence

`documind-answers-v2`: 144 questions no rule or prompt had been developed on. Each case supplies six pages found by the application's search, plus the expected page when search missed it.

| Measure | Qwen 3.5 9B (default) | Qwen 3.5 4B |
| --- | ---: | ---: |
| Every expected fact present | 93 of 110 | 90 of 110 |
| Declined when the answer was not supplied | 32 of 34 | 30 of 34 |
| Conflicts, both versions reported | 4 of 8 | 4 of 8 |
| Latency p50 / p95 | 11.8 s / 20.9 s | 5.0 s / 9.8 s |

**This is harder, and closer to real use, than the first set.** About 1 answer in 7 lacks a fact. Two of the 9B answers were wrong although their quotes were valid. When a reply was rejected twice, the application showed a passage instead, and that passage could come from the wrong contract or be only a page header. That has been changed; see the next section. These numbers are from before the change. See also [model selection](MODEL_SELECTION.md).

### Does the answer belong to the company, contract or site that was asked about?

New questions about similar contracts, missing answers, contradictions, replaced editions and ambiguous wording, in English and French. The original and the improved answer rules were compared with the same model, the same search results and the same settings. Each set was scored once with frozen code.

| Unseen questions | Original | Improved |
| --- | ---: | ---: |
| **Value of another company, contract or edition**, v3 / v4 | 5 of 51 / 2 of 23 | **0 of 51 / 0 of 23** |
| Right overall, v3 / v4 | 51 of 58 / 23 of 26 | 54 of 58 / 25 of 26 |
| Answerable questions answered at all, v3 / v4 | 42 of 42 / 18 of 18 | 40 of 42 / 18 of 18 |
| Declined when there was no answer, v3 / v4 | 16 of 16 / 8 of 8 | 16 of 16 / 8 of 8 |
| Quoted fallback alone, another entity's value, v3 / v4 | 13 of 51 / 7 of 23 | 1 of 51 / 0 of 23 |
| Latency p50, v3 / v4 | 4.7 s / 3.5 s | 6.2 s / 5.0 s |

- Fewer wrong-company answers did not come from refusing more: two more answerable questions out of 60 were declined.
- **The overall gain is small enough to be chance** (sign test p = 0.51 and 0.63), and answers take about 1.5 seconds longer.
- Defects seen in v3 were corrected before v4 was scored. Two later checks for contradictions were added after v4, and their own unseen test (v5) first showed a new mistake: "the sources disagree" when one source was only silent. That was corrected, but the final version has only been checked on questions already examined.
- The same author wrote the documents, the questions and the rules. The full record, with every failure: [experiments](../eval/answers/EXPERIMENTS.md).

[Why the old fallback misled](private-platform/FALLBACK_ROOT_CAUSES.md) · [How it works now](private-platform/ARCHITECTURE.md#kinds-of-answer)

### Does the public demo quote the right sentence?

The public demo runs no language model. It quotes sentences, or says that the files do not cover the question. `documind-demo-v6`: 204 fictional questions, 63 about the four sample files, 69 about six other files, and 24 general questions put to three files each. Written after the code was frozen, and run once.

| Unseen questions | Before | After |
| --- | ---: | ---: |
| Right overall | 122 of 204 | **169 of 204** |
| Answerable questions answered correctly | 48 of 93 | **62 of 93** |
| Not answered, but the closest passage shown holds the answer | none shown | 12 more |
| Refused although the file answers | 23 of 93 | 28 of 93 |
| Declined when the file holds no answer | 74 of 111 | **107 of 111** |
| Unsupported answers | 59 of 204 | **7 of 204** |
| Unsupported answers to general questions | 9 of 72 | **1 of 72** |
| Value of another company or place | 0 | 0 |
| Time per question, p50 / p95 | 0.4 / 0.7 ms | 5.2 / 18 ms |

- **It refuses slightly more often**: 28 answerable questions instead of 23. In 12 of the 31 it did not answer correctly, it shows the right passage as the closest one.
- **The target of no unsupported answer to a general question was missed once.** Asked about classical and jazz piano, it quoted "Key investment priorities" from the financial report.
- The 30 guided and suggested questions are all answered right (22 before). They were used during development, so this is a regression check and not evidence of quality.
- Casual wording is the weakest point: "Where will we go to court if we fight?" is declined.
- It took six attempts. Three versions tuned by hand did well on practice questions and lost coverage on new ones. Every attempt is in the [experiments](../eval/demo/EXPERIMENTS.md).
- The same author wrote the rules and the labels; a local model worded the questions. Labels are unreviewed.

## 2. Does search find the right page?

### Long documents

`documind-retrieval-v3`: contracts, guides and manuals of 11 to 84 pages. Held-out split, 55 questions with evidence, selected scope, K=3, scored once with configurations frozen beforehand.

| Pipeline | Recall@3 | nDCG@3 | Questions better / worse than private keywords |
| --- | ---: | ---: | --- |
| Demo (SQLite) | 0.5182 | 0.4562 | 5 / 13 |
| Private, keywords only | 0.6182 | 0.5565 | reference |
| **Private, keywords and Qwen3 (default)** | 0.6909 | 0.6233 | 10 / 2 |
| Private, keywords and Nomic | 0.6455 | 0.5788 | 11 / 8 |
| BM25 reference | 0.5727 | 0.5424 | 9 / 6 |
| Character TF-IDF reference | 0.6545 | 0.6330 | 11 / 5 |
| Nomic alone, with its prefixes | 0.7091 | 0.6787 | 22 / 12 |
| Qwen3 alone | 0.7545 | 0.7028 | 20 / 13 |

- **Embeddings help on long documents**, and Qwen3 more than Nomic in the application.
- **The right page is missed in the first three for about 3 questions in 10.** Reworded questions are the weakest: nDCG 0.17.
- Qwen3 alone scores higher than the application's mix, but does worse on conflicting documents (0.54 against 0.90, four questions). The mix was not changed: giving embeddings more weight helped long documents and hurt short ones, and on the held-out split it helped Qwen3 but hurt Nomic.
- The differences would not survive a correction for the number of comparisons.
- These documents are synthetic: one written rule per page among generated sentences. Real documents may be harder.

Details, including the tie-breaking study: [eval/EXPERIMENTS.md, section 4](../eval/EXPERIMENTS.md).

### Short documents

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
| Answer from short pages, p50 / p95 | 4.3 s / 6.7 s (30 held-out questions, one at a time) |
| Answer from six long pages, p50 / p95 | 11.8 s / 20.9 s, with other applications open and swap in use |
| Search only | about 60 ms per question on short documents, 160 ms on long ones |
| Model load | about 17 s |
| Five containers, idle | about 440 MB |
| Answer model | 5.98 GB on disk; free memory 71% to 26% while running |
| With the Qwen embedding model and the containers | free memory about 15% |

Concurrent users were not measured: one answer is generated at a time and others wait.

## Not established

- Quality on real, scanned or badly formatted documents
- How models other than Qwen 3.5 9B and 4B compare
- Reliable reporting of conflicting documents on real files. It depends on search finding both passages
- The final answer rules on questions nobody has looked at
- Whether the expected answers are themselves right: a human should follow [RUBRIC.md](../eval/answers/RUBRIC.md)
