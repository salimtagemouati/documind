# Model selection

> The answer rules changed on 2026-12-30 ([why](private-platform/FALLBACK_ROOT_CAUSES.md)). The numbers here are from before. The defaults stay Qwen 3.5 9B and Qwen3-Embedding-0.6B; the two models were not compared again.

Status on 2026-12-29: two generation models were compared. **Qwen 3.5 9B stays the default. Qwen 3.5 4B is a usable choice when memory or speed matters more.**

## Constraints

A MacBook Air M5 with 16 GB, shared with Docker and a browser. French and English. Replies must follow a JSON schema and copy quotes exactly. One generation model is loaded at a time.

## Generation: `qwen/qwen3.5-9b`, 4-bit MLX, LM Studio

Chosen by the project owner as the starting point. Measured on `documind-answers-v1` (fictional, labels unreviewed):

| Measure | Development (36) | Held-out (30, scored once) |
| --- | --- | --- |
| Every expected fact present | 30 of 30 | 24 of 25 |
| Unanswerable questions declined | 6 of 6 | 5 of 5 |
| Answerable questions wrongly declined | 0 of 30 | 0 of 25 |
| Conflicting documents, both versions reported | 2 of 2 | 0 of 1 |
| Latency p50 / p95 | 3.7 s / 8.1 s | 4.3 s / 6.7 s |

- **Development is optimistic**: a validation rule was changed after reading its failures.
- **Memory**: 5.98 GB on disk. System free memory fell from 71% to 26% in the held-out run.
- **Loading**: about 17 s with an 8,192-token context.
- **Thinking must be off** (`reasoning_effort: "none"`); otherwise the structured reply is empty. DocuMind sets this.
- **Known weakness**: it sometimes alters a word when quoting. The server rejects the quote and shows the original passage instead.

## Qwen 3.5 4B against 9B

`documind-answers-v2`: 144 new questions on long documents, six pages supplied each, the same settings, one model at a time. The rule for choosing was written down first.

| Measure | 9B | 4B |
| --- | ---: | ---: |
| Every expected fact present | 93 of 110 | 90 of 110 |
| Declined when the answer was not supplied | 32 of 34 | 30 of 34 |
| Conflicts, both versions reported | 4 of 8 | 4 of 8 |
| Latency p50 / p95 | 11.8 s / 20.9 s | 5.0 s / 9.8 s |
| Free memory, median / lowest | 20% / 11% | 30% / 16% |
| Highest swap use | 8.1 GB | 6.9 GB |
| Size on disk | 5.98 GB | about 3 GB |

- The differences in quality are within chance. 9B stays because 4B did not match it, and because of the kind of error below.
- **When the right contract was missing, 4B twice gave the figure of another company's contract.** 9B did not.
- 4B was better in French (24 of 30 against 22 of 30), which is also within chance.
- Swap was in use in both runs. **16 GB is tight for 9B with Docker and a browser open.**

To try 4B: `lms get qwen/qwen3.5-4b`, set `PRIVATE_LLM_MODEL=qwen/qwen3.5-4b` in `deploy/private.env`, load it with an 8,192-token context, then `make private-up`.

## Not measured

| Model | LM Studio | Ollama | Why it is interesting |
| --- | --- | --- | --- |
| Ministral 3 8B | `lms get mistralai/ministral-3-8b` | `ollama pull ministral-3:8b` | A French vendor's model of similar size |
| Gemma 4 12B | `lms get google/gemma-4-12b` | `ollama pull gemma4:12b` | Larger; may be tight on 16 GB next to Docker |

The names were checked against both catalogs on 2026-12-29. Install only what you want to test, then compare on the development split:

```bash
make benchmark MODELS="qwen/qwen3.5-9b mistralai/ministral-3-8b"
```

Pick by facts, abstention and conflicts first, then latency and memory. Do not choose between models on the held-out split.

## Embeddings: `text-embedding-qwen3-embedding-0.6b`, Q8_0

Chosen by the project owner. **On long documents it helps, and more than Nomic.** On short ones neither model changes the application's result.

`documind-retrieval-v3`, held-out, 55 questions with evidence, selected documents, K=3, scored once:

| nDCG@3 | Alone | In the private application, with keywords |
| --- | ---: | ---: |
| Qwen3-Embedding (1,024 dimensions) | 0.7028 | 0.6233 (10 questions better, 2 worse than keywords) |
| Nomic v1.5 (768 dimensions), documented prefixes | 0.6787 | not measured |
| Nomic v1.5, no prefixes, as the application sends it | 0.5772 | 0.5788 (11 better, 8 worse) |
| Keywords only | - | 0.5565 |

- On the seven questions asked in the other language, Qwen scored 0.66 and prefixed Nomic 0.47.
- DocuMind does not send Nomic's prefixes, so Nomic is understated inside the application.
- On the short documents of `documind-retrieval-v2`, every private configuration scored 0.9189.

Full results: [eval/EXPERIMENTS.md, sections 3d and 4](../eval/EXPERIMENTS.md).

Nomic takes 84 MB instead of 639 MB. If memory is tight, it is a reasonable choice: set `PRIVATE_EMBEDDING_MODEL`, then `make private-up` and `make reindex`.

Qwen must be loaded with a 2,048-token context on a 16 GB machine; see [private deployment](PRIVATE_DEPLOYMENT.md).
