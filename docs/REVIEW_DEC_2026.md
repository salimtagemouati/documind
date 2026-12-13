# DocuMind engineering and launch assessment

## Status update, 13 December 2026

This assessment was written before the changes merged in PR #4. Where it disagrees with this section, this section is current.

- Daily quota is checked and incremented atomically, failed work is refunded, duplicate processing is guarded and interrupted uploads recover. `scripts/check_pgvector.py` passes against real PostgreSQL, including eight concurrent quota requests. Refresh-token revocation and payment reconciliation remain open.
- The full application runs at https://documind-demo-one.vercel.app in keyless demo mode (`scripts/build_vercel_demo.py`): local excerpt answers, a per-instance SQLite database in `/tmp`, no provider keys. Data does not persist across instances and the first request after idle is slow. This is a demonstration, not the production deployment qualified in milestone 3.
- pagegold 0.1.0rc1 and benchmark v2 are merged; results are in `eval/results/v2/` and `eval/EXPERIMENTS.md`. The evaluator is tested on Python 3.10, 3.11 and 3.13 in CI. It is not published to PyPI. v2 labels remain author-supplied and unreviewed.
- 175 backend tests and 11 frontend tests pass; hosted CI runs backend, frontend, Docker and evaluator jobs on every pull request.
- Production launch and live model comparison remain NO-GO for the reasons below.

## Executive assessment

**Ready for local developer evaluation. Production launch and live model comparison remain NO-GO.** A developer can now take ordered page references from another search engine, evaluate them without installing DocuMind, and inspect precisely which supporting pages disappeared. The same contract runs against the reference application. This is the independently useful component worth maintaining first. There is no evidence here of market demand, answer faithfulness at scale or performance on long customer documents.

The existing document UI, physical-page provenance, owner-scoped retrieval, local sample workspace and frozen synthetic corpus make that path practical. The [ecosystem matrix](ECOSYSTEM.md) explains where independent evaluation fits alongside existing parsers, orchestration libraries, evaluation tools and observability products.

## Progress and controlled measurements

1. Inventoried the tracked API, services, web UI, migrations, tests, deployment scripts, datasets, past evaluations and repository metadata. Started from main at `417a38d907fb3d9563056960df97cb4925b6b764` with existing local application and demo changes. The initial 165 backend and seven frontend tests passed.
2. Exported the application's ordered SQLite pages before changing retrieval. Used the existing synthetic v1 development split, four documents, eight pages, 32 questions, existing chunking, balancing and disabled reranker. Neither generation nor embeddings ran. The labels are author-supplied and await independent adjudication.
3. Tried the excerpt tokenizer in retrieval. It moved Recall@1 from 0.8750 to 0.8929 but reduced Recall@2 from 0.9643 to 0.9464 and nDCG@2 from 0.9379 to 0.9292. Rejected that change. Retained the original ranking for queries with long tokens and required actual token matches on short-only queries.
4. Replayed the same corpus with the narrow fix. The complete ordered exports before and after were byte-identical. The [snapshot](../eval/examples/sqlite-dev.json) represents both. The [scorer](../eval/README.md) can reproduce the aggregate and per-case results from that file.

| Macro mean, 28 answerable cases | Before | After |
| --- | ---: | ---: |
| Precision@2 | 0.5000 | 0.5000 |
| Recall@2 | 0.9643 | 0.9643 |
| MRR@2 | 0.9286 | 0.9286 |
| nDCG@2 | 0.9379 | 0.9379 |

**One failure explains the Recall@2 gap.** For `delta-07`, both documents' first pages ranked above their backup-retention evidence on page 2. Both supporting pages appeared at ranks 3 and 4. Each of the four unanswerable questions also retrieved two passages. Assessing whether a generator should abstain requires the question, passages and generated answer together. No semantic answer or citation score was inferred.

In a separate controlled probe, the same two-page document (“AI policy applies.” / “Contact support.”) ran through the same SQLite harness with the old and new retrieval functions:

| Query | Before, page order | After, page order |
| --- | --- | --- |
| `?????` | 1, 2 | empty |
| `ZZ ZZ` | 1, 2 | empty |
| `AI AI` | 1, 2 | 1 |

Previously every chunk matched queries with no tokens longer than two characters. Punctuation now exits before reading chunks. Short-only lexical queries require an actual match. A backend regression test exercises these conditions. No wall-clock speedup, model quality improvement or PostgreSQL ranking change was measured. The independent six-case [historical provenance comparison](verification/local_retrieval_results.json) concerns physical-page retention during chunking.

## Audit and priorities

Effort is relative to the existing single-service application. Small changes fit one component, medium changes cross components, and large changes require lifecycle or deployment work.

| Surface and evidence | Status or failure | Severity | Effort | Impact |
| --- | --- | --- | --- | --- |
| FastAPI JWT routes, SQL ownership predicates, readonly demo and local pgvector check | Tested locally. Hosted database policies, private object storage, backups and role grants require verification with deployed identities. | High | M | Tenant confidentiality |
| In-process background ingestion; stale-job recovery during reads | Jobs can be interrupted. SQL and storage operations span separate systems. No durable worker lease, atomic cross-store deletion, or exactly-once indexing guarantee. | High | L | Recovery, resource contention |
| Parser, limits and batching | Text PDF, DOCX, TXT and Markdown; PDF page boundaries and DOCX tables supported. 500 PDF pages, 200 default chunks and 2M extracted characters bound scope. No built-in OCR or long-document throughput benchmark. | High for large files | L | Capacity and fidelity |
| SQLite lexical retrieval; PostgreSQL 768-dimensional dense + English FTS fusion | SQLite regression replay available. Real PostgreSQL smoke uses controlled vectors. No representative pgvector quality or concurrency measurement. Reranking is opt-in. | Medium | M | Retrieval reliability |
| Source IDs, physical pages and grounded answers | Structural references checked. No per-claim semantic verification, representative abstention rate or completed human adjudication. | High | L | Trust in answers |
| LiteLLM, local excerpts and provider routing | Offline excerpts exercised. Live models have different capabilities, settings, quotas and prices. Local token estimates omit some stages. | Medium | M | Cost and portability |
| UI, evidence and inspection | Actual screenshots, full source excerpts and progress available. Offline report shows rank and missing gold pages. Per-stage production traces and streamed answer tokens remain gaps. | Medium | M | Debuggability |
| Auth, analytics, billing and quota enforcement | Atomic daily quota with refunds is tested, including concurrent requests on PostgreSQL. Refresh revocation and payment reconciliation remain open. | High for hosted billing | M | Abuse and billing accuracy |
| Tests, CI, dependencies and deployment | Clean local Python 3.11 install, actual API/pgvector tests, frontend checks and container smoke. Python transitives and image tags float. Private disclosure channel and monitored ownership are unresolved. | High for distribution | M | Repeatability and response |
| Licensing and GitHub presentation | MIT project code, CC0 declared by both synthetic datasets, contributor docs and source candidate workflow. SBOM metadata requires notice review. | Medium | M | Redistributability |

## Architecture decisions

**ADR 1 — Use ordered page identities as the evaluation boundary.** Gold labels already identify a document and physical page. Keeping the ordered list preserves duplicate hits and rank position. Page-level labels cannot establish exact supporting spans, handle pageless formats without an adapter, or judge semantics. The standard-library scorer needs no application imports or credentials.

**ADR 2 — Keep the application and exporter together.** The optional exporter calls the existing SQLite benchmark pipeline. A separate Core package or SDK would currently entangle configuration, the database session and provider lifecycle. The existing HTTP API is the integration point. A remotely accessible MCP server adds an authorization and data-exfiltration surface before tool scopes, service identities, revocation and per-client limits have acceptance tests. Revisit packaging and agent access after external integration evidence.

**ADR 3 — Use the report as the first inspector.** JSON supports automation. Markdown shows ranked and missing pages by case, including cross-document failures. Both work without storing raw questions or private chunks in telemetry. Production traces, provider cost attribution and claim review are distinct data contracts; defer a dashboard until they exist.

## Verification and release engineering

The final [verification record](verification/december-review.json) lists scopes and results. Existing backend tests mock providers. The fresh-process API smoke exercises local upload, analysis, cited Q&A, abstention, history and isolation. The separate disposable PostgreSQL check executes migrations and verifies owner predicates, RLS, grants and hybrid retrieval. Neither check establishes hosted storage isolation or model quality. Fresh frontend installation, lint, tests, build and production dependency inventory were exercised locally.

The original installed backend environment contained eight packages with audit findings, including previously installed packages outside the current manifest. Updated the directly pinned LiteLLM and pypdf and addressed a setuptools advisory in the clean Python 3.11 environment. The cleaned frontend production lock resolved three high-severity package entries. The Python before/after environments differ in interpreter and installed software, so their advisory counts are not a controlled product risk reduction.

The manual CI candidate job requires backend, frontend and image checks. It exports committed source, Python and frontend CycloneDX inventories, and checksums. CI has read-only repository permission and pins third-party actions to verified commit SHAs. Local verification covers the underlying tools; hosted Actions execution and branch protection remain unverified. Base images, transitive Python hashes, signed provenance and vulnerability response coverage remain release work. [OpenSSF Scorecard](https://scorecard.dev/)

The Python environment inventory includes development tools from the shared requirements file. The frontend production inventory reported MIT, ISC and 0BSD. Python metadata for passlib and tiktoken lacked a license entry in the generated inventory; text-unidecode reports multiple license alternatives. Review upstream license files, notices and image system packages before redistribution. A package on PyPI already occupies the bare project name. The source scorer requires no registry name or package installation. No PyPI release metadata or wheel compatibility has been established. [PyPI listing](https://pypi.org/project/documind/)

## Next three milestones

1. **Validate evidence independently.** Two reviewers adjudicate pilot answers, evidence spans, contradiction handling and abstention. Preserve disagreements, add a versioned reviewed dataset and run an external retriever through the public score contract. The live pilot still needs explicit approval of the corpus, provider privacy and spending limits. Seven v1 label caveats and the historical Precision@5 denominator error remain documented in the [benchmark audit](history/MODEL_BENCHMARK_AUDIT.md) and [historical report](history/EVALUATION_REPORT.md).
2. **Make ingestion recoverable.** Introduce a persisted job identity and lease, idempotent chunk replacement, bounded concurrency and storage reconciliation. Demonstrate completion after killing a worker mid-ingest, duplicate upload handling, and tenant-scoped deletion on a large synthetic file. Measure peak memory, latency and throughput against the existing path.
3. **Qualify one deployment for a limited launch.** Rehearse migrations and recovery, verify cross-tenant object and database access with deployed identities, enforce atomic quotas, exercise billing callbacks where enabled, establish a private reporting channel and review artifact notices. Record PostgreSQL retrieval results on reviewed cases and human-supported citation rates before making production-quality claims.
