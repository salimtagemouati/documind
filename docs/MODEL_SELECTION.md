# Model selection

Status on 2026-12-29: one generation model was measured. **There is no comparison yet**, so nothing here says Qwen 3.5 9B is the best choice, only that it is adequate on this test.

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

## Not measured

| Model | LM Studio | Ollama | Why it is interesting |
| --- | --- | --- | --- |
| Qwen 3.5 4B | `lms get qwen/qwen3.5-4b` | `ollama pull qwen3.5:4b` | Less memory; may be enough |
| Ministral 3 8B | `lms get mistralai/ministral-3-8b` | `ollama pull ministral-3:8b` | A French vendor's model of similar size |
| Gemma 4 12B | `lms get google/gemma-4-12b` | `ollama pull gemma4:12b` | Larger; may be tight on 16 GB next to Docker |

The names were checked against both catalogs on 2026-12-29. Install only what you want to test, then compare on the development split:

```bash
make benchmark MODELS="qwen/qwen3.5-9b qwen/qwen3.5-4b"
```

Pick by facts, abstention and conflicts first, then latency and memory. Do not choose between models on the held-out split.

## Embeddings: `text-embedding-qwen3-embedding-0.6b`, Q8_0

Chosen by the project owner. **It has not shown an advantage.** Measured on `documind-retrieval-v2`, dev, 40 questions with evidence, K=3:

| nDCG@3 | Selected documents | Whole collection |
| --- | ---: | ---: |
| Qwen3-Embedding alone (1,024 dimensions) | 0.8658 | 0.8165 |
| Nomic v1.5 alone (768 dimensions) | 0.8887 | 0.8176 |
| Private application, keywords + either model | 0.9189 | not measured |
| Private application, keywords only | 0.9189 | not measured |

- Qwen against Nomic, selected documents: 2 questions better, 4 worse, p = 0.69. On the 5 multilingual questions Qwen scored higher (0.779 against 0.752), which is too few to conclude anything.
- Nomic was run without its recommended prefixes, so it may be understated.
- The test documents are too short to change the application's result; see [eval/EXPERIMENTS.md, 3d](../eval/EXPERIMENTS.md).

Nomic takes 84 MB instead of 639 MB. If memory is tight, it is a reasonable choice: set `PRIVATE_EMBEDDING_MODEL`, then `make private-up` and `make reindex`.

Qwen must be loaded with a 2,048-token context on a 16 GB machine; see [private deployment](PRIVATE_DEPLOYMENT.md).
