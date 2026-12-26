# Local development

DocuMind supports two database modes:

- SQLite for a zero-infrastructure local start. Tables and demo chunks are created locally; retrieval uses a deterministic lexical fallback and does not call the embedding provider.
- Supabase PostgreSQL for the production pgvector path. Apply the SQL migrations before using document retrieval.

Never commit `backend/.env` or `frontend/.env`. The repository ignores both files and the local SQLite database.

## Quickstart with SQLite

From the repository root:

```bash
python3 scripts/setup_local.py
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

The setup script generates a random `SECRET_KEY` when creating a new environment file and preserves existing files. The Supabase placeholders may remain unchanged while testing local health, authentication, the seeded demo, and document listing. The local template selects `LLM_MODEL=local/excerpts`. Uploads produce an opening excerpt, keywords, ISO dates and currency amounts. Questions search for matching terms and return cited text. To enable generated analysis and conversational answers, select a provider model and set its API key. Local uploads store originals under `backend/data/uploads` (configurable with `LOCAL_UPLOAD_DIR`). No Supabase storage is contacted in SQLite mode. AI analysis failures are surfaced as failed documents.

Start the API:

```bash
uvicorn app.main:app --reload --port 8000
```

The default `DATABASE_URL=sqlite+aiosqlite:///./dev.db` creates `backend/dev.db`. Healthy probes return HTTP 200:

```bash
curl --fail http://127.0.0.1:8000/health
curl --fail http://127.0.0.1:8000/ready
```

If PostgreSQL is configured but unreachable, FastAPI still starts. `/health` and `/ready` return HTTP 503 with a degraded database status, and database-backed routes return a short 503 response instead of a traceback. The process retries database initialization in the background.

## Frontend

In a second terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173`. An empty `VITE_API_URL` uses the Vite development proxies for `/api` and `/health`.

Rebuild after changing `VITE_API_URL`, since Vite embeds it at build time.

`npm run preview` normally listens on `http://127.0.0.1:4173` and does not use the development proxy. For preview, set:

```text
VITE_API_URL=http://127.0.0.1:8000/api/v1
```

The backend allows both default local origins. If the frontend uses another port, add its exact origin to `ALLOWED_ORIGINS`; do not use `*` with authenticated requests.

## Supabase PostgreSQL and pgvector

Use an async SQLAlchemy URL:

```text
DATABASE_URL=postgresql+asyncpg://USER:URL_ENCODED_PASSWORD@POOLER_HOST:5432/postgres
```

Percent-encode reserved characters in the password before placing it in the URL. Supabase provides two pooler modes:

- Session mode, commonly on port 5432, is appropriate for a persistent application connection pool.
- Transaction mode, commonly on port 6543, is useful when direct or session connections are unavailable. DocuMind disables asyncpg statement caches for this mode because transaction poolers do not preserve session-level prepared statements.

Use the connection parameters shown by the target Supabase project rather than copying a host from documentation. Keep the database region close to the Cloud Run region to reduce round-trip latency.

Apply migrations in order with a PostgreSQL client. `psql` expects a `postgresql://` connection URI rather than SQLAlchemy's `postgresql+asyncpg://` URL; keep that URI in an untracked local environment variable:

```bash
psql "$PSQL_DATABASE_URL" -f scripts/001_init_schema.sql
psql "$PSQL_DATABASE_URL" -f backend/migrations/002_daily_quota.sql
psql "$PSQL_DATABASE_URL" -f backend/migrations/003_pgvector.sql
psql "$PSQL_DATABASE_URL" -f backend/migrations/004_refresh_sessions.sql
psql "$PSQL_DATABASE_URL" -f backend/migrations/005_ingestion_jobs.sql
```

Databases that applied the old `002_add_billing.sql` can also drop its columns with `006_remove_billing.sql`. This deletes any stored customer and subscription IDs and cannot be undone. New databases do not need it.

The pgvector migration must match `EMBEDDING_DIM=768`. SQLite is a local compatibility mode and does not validate PostgreSQL extensions, RLS policies, HNSW indexes, or Supabase Storage.

## Verification

```bash
cd backend
pytest tests/ -q --cov=app --cov-report=term-missing
ruff check app tests

cd ../frontend
npm run lint
npm run build
```

Manual checks:

1. Open `/demo` while the backend is stopped and confirm the page offers a retry without duplicating error notifications.
2. Start the backend and retry; the demo should open with seeded documents.
3. Stop and restart the backend to exercise the frontend cold-start message.
4. In demo mode, confirm upload and delete operations remain forbidden.


## Real retrieval and provider verification

From the repository root, use `backend/.venv/bin/python scripts/check_pgvector.py`
for a disposable local PostgreSQL check, or `backend/.venv/bin/python scripts/live_gemini_smoke.py`
for an explicit Gemini-backed run. The latter sends a synthetic PDF; add `--extended` for Markdown, TXT
and DOCX fixtures to the configured provider and consumes its quota. Read the
result artifact's status; a partial failed run is not complete format coverage.

`STORAGE_BACKEND=local` supports local PostgreSQL without hosted Storage credentials.
`auto` retains SQLite/disk and PostgreSQL/Supabase behavior. Keep `EMBEDDING_DIM=768`
unless you also migrate the database vector schema. `ENABLE_RERANKING=false` is
the default pending representative measurements. `DOCUMENT_PROCESSING_TIMEOUT_SECONDS`
defaults to 120; timed-out jobs are marked failed. Provider daily-quota failures
are not retried repeatedly. Never place provider credentials in a `VITE_` variable.

## Model configuration

Settings are loaded from `backend/.env` or the process environment. The generated local configuration and [backend example](../backend/.env.example) use placeholders; never commit credentials. For local SQLite and Gemini generation, the relevant settings are:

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

Hosted PostgreSQL, Supabase Storage and Redis require additional configuration. See [deployment](DEPLOYMENT.md) and [go-live notes](GO_LIVE.md). Service credentials and database URLs are server-side only.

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

For a local mock run, replace `--dry-run` with `--mock` and add `--output-dir eval/runs/dev-mock`. Outputs under `eval/runs/` are ignored and may contain source text and answers. The end-to-end diagnostic uses synthetic text and SQLite lexical retrieval; it does not measure production pgvector/HNSW. The harness records reference validity, errors, timing and available token usage, but correctness, abstention and claim support require human review. Live calls require explicit authorization, credentials, provider/privacy checks and spending controls; the local estimated budget is not a guaranteed billing cap. See [live evaluation instructions](history/LIVE_MODEL_EVALUATION.md), the [benchmark protocol](history/MODEL_BENCHMARK_PROTOCOL.md), and the [blinded review rubric](history/BLINDED_REVIEW_RUBRIC.md).

The older 15-case in-memory artifact is historical and its aggregate results were invalidated by a prior Precision@K error. It is not evidence of current accuracy, production retrieval quality, or a reranking gain. No reviewed live GPT-OSS comparison has been completed. See [historical evaluation limitations](history/EVALUATION_REPORT.md) and the [model comparison](history/MODEL_COMPARISON.md).

## Query a document over HTTP

After signing in and uploading a document, use its UUID and your account's access token. The document must have reached `ready`.

```sh
curl --fail-with-body http://localhost:8000/api/v1/query/ \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H 'Content-Type: application/json' \
  -d "{\"document_id\":\"$DOCUMENT_ID\",\"question\":\"What does the warranty cover?\"}"
```

### Refresh session rollout

Apply migration 004 before starting the updated PostgreSQL API. SQLite creates the table at startup. Existing registered accounts must sign in again when their old access token expires. Each login has a separate session. Refresh tokens rotate on use, and successful logout revokes that session's refresh capability. Issued access tokens remain valid until expiry. The read-only demo keeps stateless short-lived tokens so it works across temporary instances.

### Ingestion recovery

Apply migration 005 before starting the updated PostgreSQL API. SQLite adds the jobs table at startup.
The upload and its job share one database transaction. Each API process handles at most two pipelines at once and checks for unclaimed jobs every ten seconds. An interrupted job can be reclaimed after the processing timeout plus 30 seconds. After three interrupted attempts it needs manual retry. A valid lease is required to publish the replacement index, increment usage and mark the document ready in one transaction.

Recovery needs a running API, the same database and access to the saved original. Instance-local Vercel data disappears on recycle. A provider request may repeat after a crash. File storage and the SQL transaction are separate, so orphaned file cleanup is still a separate operation.
