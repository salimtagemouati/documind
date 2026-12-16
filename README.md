# DocuMind

[![CI](https://github.com/salimtagemouati/documind/actions/workflows/ci.yml/badge.svg)](https://github.com/salimtagemouati/documind/actions/workflows/ci.yml) ![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-005571?logo=fastapi&logoColor=white) ![React](https://img.shields.io/badge/React-TypeScript-61DAFB?logo=react&logoColor=black) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-336791?logo=postgresql&logoColor=white) ![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

**Ask a document a question and get the exact passage back, with the physical page it came from.** DocuMind is a FastAPI + React document Q&A application with page-level citations, plus [`pagegold`](eval/README.md), a dependency-free evaluator that measures whether retrieval found the pages a question needs and fails CI when it stops finding them.

**[Open the live app →](https://documind-demo-one.vercel.app/demo)** — the full React + FastAPI application, signed into a read-only sample workspace. Pick a question and trace the answer to its source passage. No account needed.

**[Try the browser reader →](https://documind-reader.vercel.app)** — search the sample agreement or open your own PDF, TXT or Markdown file; files never leave your browser.

[![DocuMind reader answering "How long does the warranty last?" with the quoted sentence and its page 2 source highlighted](docs/screenshots/reader.png)](https://documind-reader.vercel.app)

Both are free Vercel deployments. The hosted app runs in its keyless mode: SQLite with lexical retrieval and quoted excerpts instead of generated answers, on serverless instances whose data resets when they recycle, so accounts and uploads made there are temporary. The PostgreSQL hybrid retrieval and Gemini generation paths run locally ([setup](#try-it)); they are not hosted.

![DocuMind application answering a question about the sample services agreement with the matching excerpt and its retrieved source](docs/screenshots/app-demo.png)

## What was hard

1. **Answers that cite the right page, or say nothing.** Page numbers survive parsing and chunking. The generator sees retrieved passages as untrusted data, and deterministic checks reject malformed source IDs and wrong page references and abstain when evidence is unusable. A valid citation confirms the page matches a retrieved passage; it does not prove the claim.
2. **Quota and processing that hold up under concurrency.** Each AI request claims its daily slot with one conditional `UPDATE … RETURNING`, and the slot is refunded if the request fails or is cancelled. Against real PostgreSQL, eight concurrent requests for the last slot consume exactly one. Document processing is guarded against duplicate delivery and recovers jobs interrupted by a restart.
3. **Measuring retrieval honestly.** Instead of a demo that always works, `pagegold` scores ranked pages against gold evidence on a frozen benchmark with a held-out split scored once. It found a real weakness in this app: it misses evidence when the question and document are in different languages.

Other engineering: hybrid retrieval (pgvector cosine + PostgreSQL full-text search fused with reciprocal rank fusion), row-level security and owner isolation tested on PostgreSQL, bounded uploads and parsing, CI with a container build and a real PostgreSQL integration job.

## Results

Retrieval only, on [`documind-retrieval-v2`](eval/datasets/v2/README.md) (88 English and French questions over fictional documents, 11 categories), nDCG@3, selected-document scope. Configurations were tuned on dev and frozen; the test split was scored once ([experiment log](eval/EXPERIMENTS.md)).

| Retriever | Dev (44) | Test (44, held out) |
| --- | ---: | ---: |
| Character 2–4-gram TF-IDF (reference) | 0.939 | 0.945 |
| BM25 (reference) | 0.920 | 0.899 |
| **DocuMind SQLite pipeline** | 0.854 | 0.850 |

The gap is mostly cross-lingual questions, which the app loses on both splits. Labels were drafted with AI and have not been independently reviewed, and these numbers measure retrieval, not answer correctness.

## Try it

**The evaluator** (Python 3.10+, nothing to install):

```sh
cd eval
python3 -m pagegold compare examples/quickstart/baseline.json examples/quickstart/candidate.json \
  --dataset examples/quickstart/dataset.json -k 2 --fail-on-newly-missing
```

It reports which cases improved or regressed and exits 1 because the candidate lost a supporting page. See the [evaluator guide](eval/README.md).

**The full application** (Python 3.11+, Node.js 22.12+, no provider key needed):

```bash
python3 scripts/setup_local.py
cd backend && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

```bash
cd frontend && npm ci && npm run dev
```

Open `http://localhost:5173/demo` for a seeded read-only workspace, or register to upload your own files. The default local mode uses SQLite and quoted excerpts; add a Gemini key for generated answers. The [two-minute demo](docs/demo/README.md) walks through a citation check and an unanswerable question. Configuration, PostgreSQL, providers and offline model evaluation: [local development](docs/LOCAL_DEV.md).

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

## Run the browser reader locally

From `frontend`, run `npm ci` and `npm run dev:reader`. To publish, run `npm run build:reader` and deploy only `dist-reader/` with `reader/vercel.json` copied into its root. The reader accepts up to 10 MB, 150 PDF pages and 500,000 extracted characters. Scanned PDFs require OCR first.

## Docker

`python3 scripts/setup_local.py` followed by `docker compose up --build` runs the full application with SQLite and a persistent local volume. Hosted PostgreSQL, Supabase Storage, Redis and Stripe need extra configuration: see [deployment](docs/DEPLOYMENT.md).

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

## Documentation

- [Architecture](docs/ARCHITECTURE.md) · [Local development](docs/LOCAL_DEV.md) · [Deployment](docs/DEPLOYMENT.md) · [Go-live checklist](docs/GO_LIVE.md)
- [Evaluator guide](eval/README.md) · [Metrics](eval/METRICS.md) · [Format](eval/FORMAT.md) · [Experiments](eval/EXPERIMENTS.md)
- Status and open problems: [application review](docs/REVIEW_DEC_2026.md) · [evaluator assessment](docs/PAGEGOLD_RC_ASSESSMENT.md)
- Earlier audits and evaluation records: [docs/history](docs/history/) and raw evidence in [docs/verification](docs/verification/)

## Contribute

Open milestones: independently reviewed evidence labels, restart-safe ingestion and deployment isolation. [Roadmap](docs/REVIEW_DEC_2026.md#next-three-milestones) · [Contributor guide](CONTRIBUTING.md) · [Security reporting](SECURITY.md)

## Author

Built by [Salim Tagemouati](https://salimtagemouati.dev) · [LinkedIn](https://www.linkedin.com/in/salim-tagemouati/) · [GitHub](https://github.com/salimtagemouati)

## License

[MIT](LICENSE).
