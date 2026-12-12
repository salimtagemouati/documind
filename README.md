# DocuMind

[Open the live document reader](https://documind-reader.vercel.app) to search the fictional Linden agreement or open a PDF, TXT or Markdown file in your browser. This standalone reader uses keyword ranking and shows matching passages with physical PDF page numbers. Files stay in memory until you close them or reload. The hosted reader runs independently of the FastAPI app and its model providers.

DocuMind helps developers check whether a document search returned the pages a question needs. Run the scorer against your own retriever, inspect which evidence it missed, or trace the same question through a working FastAPI and React application.

**Try the evaluator from a clone** with Python 3.10+ and nothing else installed:

```sh
cd eval
python3 -m pagegold compare examples/quickstart/baseline.json examples/quickstart/candidate.json \
  --dataset examples/quickstart/dataset.json -k 2 --fail-on-newly-missing
```

[pagegold](eval/README.md) scores ordered page results against gold evidence pages, compares a baseline with a candidate, and exits non-zero in CI when supporting pages go missing. It ships with [`documind-retrieval-v2`](eval/datasets/v2/README.md), 88 English and French questions over fictional documents with a held-out split, and reproducible runs of three different retrievers. On its development split, DocuMind's own SQLite pipeline scored nDCG@3 0.854 against 0.920 for an independent BM25 baseline and lost cross-lingual evidence; the held-out split replicated that failure ([experiment log](eval/EXPERIMENTS.md)). Labels are AI-drafted and not yet independently reviewed. These measurements cover retrieval only. [Read the engineering assessment](docs/REVIEW_DEC_2026.md) · [Evaluator release candidate assessment](docs/PAGEGOLD_RC_ASSESSMENT.md)

![DocuMind sample library with questions about quarterly earnings, cloud service terms, and database architecture](docs/screenshots/sample-library.png)

[Try the two-minute portfolio demo](docs/demo/README.md) to upload a sample agreement, verify a page citation, and inspect an unanswered question. [Local development setup](#local-development)

## How it works

1. The API validates an upload, stores the original, extracts text, chunks it, and generates analysis in an in-process background task. PDF pages and DOCX tables are retained where possible; scanned PDFs need OCR before upload.
2. PostgreSQL retrieval combines cosine similarity from 768-dimensional pgvector embeddings with an independent English full-text search using reciprocal rank fusion. SQLite uses a local lexical fallback. Optional LLM reranking is disabled by default.
3. The generator receives retrieved passages as untrusted data and is asked to answer with source references. Deterministic checks reject malformed source IDs and incorrect page references, insert known omitted pages, and return an abstention or retry message when evidence or references are unusable.
4. The API returns the answer and ordered source excerpts. A valid reference confirms only that its number and page match a retrieved chunk; it does **not** prove that a claim is supported. Prompt separation is a defense in depth, not a guarantee against injection.

```mermaid
flowchart LR
    UI[React / TypeScript] --> API[FastAPI / application JWT]
    API --> DB[(SQLite or PostgreSQL + pgvector)]
    API --> Files[Local disk or Supabase Storage]
    API --> Retrieval[SQLite lexical or PostgreSQL dense + FTS + RRF]
    Retrieval --> Rerank[Optional reranking]
    Rerank --> LLM[LiteLLM generation]
    LLM --> Validation[Citation-reference checks]
    Validation --> Answer[Answer and source excerpts]
```

The UI includes document upload and analysis, single-document chat with bounded history, cross-document questions, and a read-only demo with seeded fictional documents. API routes and retrieval queries check document ownership. Database RLS and storage controls require deployment-specific verification; the local tests are not a production security attestation.

## Browser reader

From `frontend`, run `npm ci` and `npm run dev:reader`. To publish, run `npm run build:reader` and deploy only `dist-reader/` with `reader/vercel.json` copied into its root. The reader accepts up to 10 MB, 150 PDF pages and 500,000 extracted characters. Scanned PDFs require OCR first.

## Local development

Requires Python 3.11+ and Node.js 22.12+. From a clone:

```bash
python3 scripts/setup_local.py
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

In another terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173/demo` for the seeded read-only workspace. `setup_local.py` creates local configuration with a random signing secret and preserves existing `.env` files. The default local workspace needs no provider key. Explore three fictional documents, or create an account to upload a file, search its passages, and save cited results to history. In `local/excerpts` mode the overview quotes the opening text and questions return matching passages. Configure Gemini below for generated summaries, sentiment, and conversational synthesis. Local SQLite retrieval is lexical and is not a test of pgvector or embeddings. See [local development](docs/LOCAL_DEV.md) for details.

A local Docker stack is also available with `python3 scripts/setup_local.py` followed by `docker compose up --build`. It uses SQLite and a persistent local volume. See [deployment notes](docs/DEPLOYMENT.md) for hosted configuration; these instructions apply to the full account-based application.

## Model configuration

Settings are loaded from `backend/.env` or the process environment. The generated local configuration and [backend example](backend/.env.example) use placeholders; never commit credentials. For local SQLite and Gemini generation, the relevant settings are:

```dotenv
SECRET_KEY=replace-with-a-long-random-secret
ENVIRONMENT=development
DATABASE_URL=sqlite+aiosqlite:///./dev.db
SUPABASE_URL=https://unused.invalid
SUPABASE_ANON_KEY=
SUPABASE_SERVICE_KEY=
STORAGE_BACKEND=local
REDIS_URL=
GOOGLE_API_KEY=replace-with-your-google-api-key
LLM_MODEL=gemini/gemini-3.5-flash-lite
EMBEDDING_MODEL=gemini/gemini-embedding-001
EMBEDDING_DIM=768
ENABLE_RERANKING=false
```

Gemini is the default provider when no model is specified. For the optional managed Groq GPT-OSS generation route, set the following after reviewing provider access, privacy and cost:

```dotenv
GROQ_API_KEY=replace-with-your-groq-api-key
ENABLE_GROQ_GPT_OSS=true
GROQ_GPT_OSS_MODEL=groq/openai/gpt-oss-120b
ENABLE_GEMINI_FALLBACK=false
GEMINI_FALLBACK_MODEL=gemini/gemini-3.5-flash-lite
```

Setting `ENABLE_GEMINI_FALLBACK=true` allows one Gemini fallback attempt after a transient Groq failure; the primary provider's limiter may retry first. Keep the Google key available for Gemini embeddings and any configured fallback. Reranking uses `LLM_MODEL` separately. This optional route has mock regression tests but has not been validated by a live GPT-OSS benchmark. Do not change the embedding model or vector dimensions for an existing index without planning re-embedding and migration.

Hosted PostgreSQL, Supabase Storage, Redis and Stripe require additional configuration. See [deployment](docs/DEPLOYMENT.md) and [go-live notes](docs/GO_LIVE.md). Service credentials and database URLs are server-side only.

## Tests and local checks

```bash
cd backend
source .venv/bin/activate
ruff check app/ tests/ --select E,F,I --ignore E501
mypy app/services/rag_service.py app/services/rerank_service.py app/services/ai_service.py --follow-imports=skip --ignore-missing-imports
pytest tests/ -q --cov=app --cov-report=term-missing --cov-fail-under=60
python ../scripts/smoke_test.py

cd ../frontend
npm run lint
npm test
npm run build
```

Backend tests use test configuration and mock AI and Supabase calls. The process smoke test uses disposable SQLite. A separate local PostgreSQL integration check, `backend/.venv/bin/python scripts/check_pgvector.py`, requires Docker and uses a disposable container and deterministic vectors. CI runs backend and frontend checks, the local smoke and retrieval checks, PostgreSQL integration, and a container build. Passing these checks does not establish live-provider quality or deployed service health.

## Offline evaluation

The provider-neutral harness defaults to a dry run and never calls a provider in dry-run or mock mode. This example uses the frozen 12-question development pilot and makes **no API requests**:

```bash
backend/.venv/bin/python scripts/evaluate_models.py --dry-run --dataset eval/datasets/pilot_dev_v1/dataset.json --mode generation --split dev --max-output-tokens 2048 --timeout 60 --max-requests 36 --max-estimated-usd 1
```

For a local mock run, replace `--dry-run` with `--mock` and add `--output-dir eval/runs/dev-mock`. Outputs under `eval/runs/` are ignored and may contain source text and answers. The end-to-end diagnostic uses synthetic text and SQLite lexical retrieval; it does not measure production pgvector/HNSW. The harness records reference validity, errors, timing and available token usage, but correctness, abstention and claim support require human review. Live calls require explicit authorization, credentials, provider/privacy checks and spending controls; the local estimated budget is not a guaranteed billing cap. See [live evaluation instructions](docs/LIVE_MODEL_EVALUATION.md), the [benchmark protocol](docs/MODEL_BENCHMARK_PROTOCOL.md), and the [blinded review rubric](docs/BLINDED_REVIEW_RUBRIC.md).

The older 15-case in-memory artifact is historical and its aggregate results were invalidated by a prior Precision@K error. It is not evidence of current accuracy, production retrieval quality, or a reranking gain. No reviewed live GPT-OSS comparison has been completed. See [historical evaluation limitations](docs/EVALUATION_REPORT.md) and the [model comparison](docs/MODEL_COMPARISON.md).

## Query a document over HTTP

After signing in and uploading a document, use its UUID and your account's access token. The document must have reached `ready`.

```sh
curl --fail-with-body http://localhost:8000/api/v1/query/ \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H 'Content-Type: application/json' \
  -d "{\"document_id\":\"$DOCUMENT_ID\",\"question\":\"What does the warranty cover?\"}"
```

## Contribute

The next three milestones cover independently reviewed evidence labels, restart-safe ingestion and deployment isolation. [Roadmap and acceptance criteria](docs/REVIEW_DEC_2026.md#next-three-milestones) · [Contributor guide](CONTRIBUTING.md) · [Security reporting](SECURITY.md)

## Engineering improvements — October 2026

- Added owner checks, safer demo behavior, bounded upload and parsing checks, and local PostgreSQL/tenant-isolation tests.
- Added reference and page validation, explicit abstentions, untrusted-evidence prompts, reranking/fallback telemetry and model-aware answer caching.
- Added an opt-in Groq route with bounded Gemini fallback while preserving Gemini and 768-dimensional embeddings by default.
- Added a frozen synthetic evaluation dataset, a separate development pilot, offline/mock runs with request and estimated-spend controls, resumable journaling and blinded review tooling.

These changes do not establish semantic claim support or complete production readiness. Remaining priorities include atomic quota enforcement, Stripe event reconciliation, durable isolated document processing, deployed RLS/storage verification, independent label and claim review, and representative live evaluation. See the [2026 audit](docs/AUDIT_2026.md), [improvement roadmap](docs/IMPROVEMENT_ROADMAP.md), [RAG evaluation plan](docs/RAG_EVALUATION_PLAN.md), [benchmark audit](docs/MODEL_BENCHMARK_AUDIT.md), [pilot review packet](docs/PILOT_DEV_REVIEW_PACKET.md), and [provider-readiness checklist](docs/PROVIDER_READINESS_CHECKLIST.md).

## Project layout

```text
backend/app/        API, authentication, models, document processing and RAG
backend/tests/      Backend tests and evaluation-tool regression tests
backend/migrations/ PostgreSQL billing and pgvector migrations
frontend/src/       React UI and API client
scripts/            Local setup, checks, evaluation and deployment helpers
eval/datasets/      Frozen synthetic datasets and checksums
docs/               Architecture, audits, evaluation and operations
```

Additional references: [architecture](docs/ARCHITECTURE.md), [engineering audit](docs/ENGINEERING_AUDIT.md), and [project showcase](docs/PROJECT_SHOWCASE.md).

## License

[MIT](LICENSE).
