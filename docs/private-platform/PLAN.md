# Private platform: plan

Contracts are in [ARCHITECTURE.md](ARCHITECTURE.md), reasons in [DECISIONS.md](DECISIONS.md), progress in [STATUS.md](STATUS.md).

## Already present and kept

PDF, DOCX, TXT and Markdown ingestion with an isolated PDF worker and resumable jobs; physical page references and sentence highlighting; JWT sign-in with rotating refresh sessions; owner isolation; hybrid pgvector retrieval with RRF for cloud mode; extractive answers without a model; prompt-injection framing and citation checks; the `pagegold` evaluator with datasets v1 and v2; the public demo and standalone reader.

## Milestones

| # | Outcome | Depends on | Accepted when |
| --- | --- | --- | --- |
| 0 | Baseline | - | Existing suites run and results recorded |
| 1 | Local generation | 0 | A real LM Studio answer passes the citation contract; invalid output is rejected; no cloud call is possible in private mode; demo unchanged |
| 2 | Local embeddings and retrieval | 0 | Real dimensions measured; reindex resumes, activates atomically and rolls back; French, English and cross-language retrieval measured on dev |
| 3 | Answer evaluation | 1 | At least 60 cases; real model reports; default model chosen from measurements |
| 4 | Permissions and business API | 0 | SQL function, RLS, FastAPI and ASP.NET agree; two organizations isolated; revocation effective, including history |
| 5 | Audit and administration | 4 | Events recorded without content; no update or delete by application roles; sharing and audit screens work |
| 6 | Deployment | 1, 2, 4 | One command starts the stack; the AI service has no internet route; offline smoke test recorded |
| 7 | Demonstration | all | Seeded organization, end-to-end test, CI without models, documentation matches the code |

A new held-out split is used once, after the default model and retrieval configuration are frozen.
