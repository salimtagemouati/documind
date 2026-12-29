# Private platform: status ledger

Branch `feat/private-platform`, created from `8557aa1`. Nothing is committed. Update this file after every milestone.

## Milestone 0: baseline, 2026-12-29

Host: MacBook Air M5, 16 GB, macOS 27.3.1. Docker through OrbStack 29.8.2 (8 GB VM). Not installed: .NET SDK (used through its container image), Ollama. LM Studio is installed; only a Nomic embedding model was present at the start.

| Check | Result |
| --- | --- |
| `pytest backend/tests` | 185 passed |
| `ruff check` | clean |
| Evaluator `unittest` | 49 passed |
| Frontend lint, 25 tests, `tsc`, build | passed |
| `scripts/smoke_test.py` | passed |

No failures existed before this work.

## State on 2026-12-29

| Milestone | State | What is missing |
| --- | --- | --- |
| 1 Local generation | Done | - |
| 2 Embeddings, index migration, hybrid search | Done, runs on Qwen3-Embedding (1,024 dimensions) | Evidence that embeddings help; neither model changed the score |
| 3 Answer evaluation | Done for one model | Comparison with other models; human review of labels |
| 4 Permissions, ASP.NET Core API | Done | - |
| 5 Audit, administration, sharing | Done | Personal and sign-in events are not visible to auditors |
| 6 Compose, isolation, observability | Done on this Mac | Linux and Ollama profile; a run with the network switched off; OpenTelemetry export |
| 7 Evaluation page, end-to-end check, CI, documents | Done locally | CI has not run on this branch; no browser test suite; no accessibility audit |

Nothing is committed.

## Final verification, all on the same tree

| Command | Result |
| --- | --- |
| `pytest backend/tests -q` | 394 passed |
| `scripts/check_access_control.py` | 87 checks passed |
| `scripts/check_private_retrieval.py`, `check_pgvector.py`, `smoke_test.py` | Passed; `check_pgvector.py` 3 of 3 |
| `business-api/test.sh` | 140 passed, image check passed |
| Frontend lint, `tsc`, tests, both builds | Passed |
| Evaluator / answer grader tests | 53 / 10 passed |
| `sqlite-dev.json`, v2 dev run, committed benchmark | Reproduced exactly |
| Ruff, scope and rules of CI | Clean. `eval/answers` is outside it and has 23 lines over 120 characters |
| `scripts/private_e2e.py` with the real model | 37 of 37; last run in 41 s with Qwen embeddings |

Model results: [evaluation report](../EVALUATION_REPORT.md).

## Checked by hand in a browser

Sign-in, file list, a cited answer, an abstention, sharing dialog, private panel, an English question on a French document, audit log, evaluation page. Real screenshots: `docs/screenshots/private`. **Not clicked:** the CSV download, "Open the original", people and group editing. The end-to-end check covers their APIs.

## Decisions waiting for the owner

- Commit this branch.
- SQLite ranking for the demo: BM25 raises nDCG@3 from 0.8543 to 0.9132 on v2 dev (7 cases better, 2 worse, sign test p = 0.18). Not adopted, because the demo must not change without a decision.
- `npm audit` reports high advisories for axios and parse5. Both predate this branch.

## Before deploying to an existing PostgreSQL

Apply migrations 007 and 008 first. The code reads `documents.organization_id` in every mode. Do not apply 000 or 009 there.

## Verified facts to reuse

- OrbStack containers reach services bound to the Mac's 127.0.0.1 through `host.docker.internal`; LM Studio need not listen on the LAN.
- LM Studio needs `reasoning_effort: "none"` for Qwen 3.5; otherwise structured replies are empty.
- Qwen3-Embedding needs `--context-length 2048` in LM Studio. At the default 8,192 it asks for a 10.4 GB buffer and fails. LM Studio silently ignores text beyond the context.
- With both models and the stack running, about 15% of memory is free.
- `make reindex` moved the running stack from Nomic to Qwen; index 1 is kept for rollback.
- On 16 GB, unload the 9B model before building images.
- On documents of two or three pages, keyword and vector ranks often tie in RRF, and the application keeps the keyword order.

## Next action

Build a retrieval set with longer documents and questions that share no words with their answers; only that can show whether embeddings help. Then compare a second answer model.
