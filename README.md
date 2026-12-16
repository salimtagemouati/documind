# DocuMind

[![CI](https://github.com/salimtagemouati/documind/actions/workflows/ci.yml/badge.svg)](https://github.com/salimtagemouati/documind/actions/workflows/ci.yml) ![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-005571?logo=fastapi&logoColor=white) ![React](https://img.shields.io/badge/React-TypeScript-61DAFB?logo=react&logoColor=black) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-336791?logo=postgresql&logoColor=white) ![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

Ask questions across PDF, DOCX, TXT and Markdown files. DocuMind shows the source passages and physical PDF pages behind each answer. The React workspace and FastAPI backend run locally without a model key.

| Start here | What you can do |
| --- | --- |
| [Guided demo for this branch](docs/demo/README.md) | Check a warranty on page 2, compare agreements and ask about a missing fact. |
| [Hosted sample workspace](https://documind-demo-one.vercel.app/demo) | Explore fictional files without signing up. The hosted revision predates these branch changes. |
| [Browser reader](https://documind-reader.vercel.app) | Search a PDF, TXT or Markdown file in your browser. |
| [pagegold evaluator](eval/README.md) | Compare ranked pages against labeled evidence with standard-library Python. |

The hosted sample app uses SQLite and quotes excerpts. Each instance has its own temporary data. Accounts and uploads can disappear when instances change. Use fictional files only.

![Local demo highlighting the warranty clause on page 2](docs/screenshots/guided-citation.png)

## How DocuMind handles evidence and failures

1. **Page references.** Page numbers survive parsing and chunking. The generator sees retrieved passages as untrusted data, and deterministic checks reject malformed source IDs and wrong page references and abstain when evidence is unusable. A valid page reference still requires a reader to check the claim.
2. **Quota and processing that hold up under concurrency.** Each uncached registered query claims its daily slot with one conditional `UPDATE … RETURNING`, and the slot is refunded if the request fails or is cancelled. Against real PostgreSQL, eight concurrent requests for the last slot consume exactly one. With persistent storage, a worker can reclaim an interrupted upload after its lease expires.
3. **Retrieval evaluation.** `pagegold` scores ranked pages against a frozen benchmark and can fail CI when a supporting page disappears. The SQLite pipeline missed some evidence when the question and document were in different languages.

Other engineering: hybrid retrieval (pgvector cosine + PostgreSQL full-text search fused with reciprocal rank fusion), row-level security and owner isolation tested on PostgreSQL, bounded uploads and parsing, CI with a container build and a real PostgreSQL integration job.

## Results

Retrieval only, on [`documind-retrieval-v2`](eval/datasets/v2/README.md) (88 English and French questions over fictional documents, 11 categories), nDCG@3, selected-document scope. Configurations were tuned on dev and frozen; the test split was scored once ([experiment log](eval/EXPERIMENTS.md)).

| Retriever | Dev (40 with evidence) | Test (40 with evidence, held out) |
| --- | ---: | ---: |
| Character 2–4-gram TF-IDF (reference) | 0.939 | 0.945 |
| BM25 (reference) | 0.920 | 0.899 |
| **DocuMind SQLite pipeline** | 0.854 | 0.850 |

Each split also has four questions without gold pages, excluded from these means. The application missed cross-lingual evidence on both splits. Labels were drafted with AI and have not been independently reviewed, and these numbers measure retrieval, not answer correctness.

## Try it

**Temporary workspace** with [dependencies installed](docs/demo/README.md#start)

```sh
backend/.venv/bin/python scripts/portfolio_demo.py
```

Open [the local sample library](http://127.0.0.1:8774/demo). Stop the process with Ctrl-C to discard the temporary workspace.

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
ruff check app/ tests/ ../scripts
mypy app/services/rag_service.py app/services/rerank_service.py app/services/ai_service.py --follow-imports=skip --ignore-missing-imports
pytest tests/ -q --cov=app --cov-report=term-missing --cov-fail-under=60
python ../scripts/smoke_test.py

cd ../frontend
npm run lint
npm test
npx tsc --noEmit
npm run build
npm run build:reader

cd ..
python3 -m unittest discover -s eval/tests -t eval/tests
```

Backend tests use test configuration and mock AI and Supabase calls. The process smoke test uses disposable SQLite. A separate local PostgreSQL integration check, `backend/.venv/bin/python scripts/check_pgvector.py`, requires Docker and uses a disposable container and deterministic vectors. CI runs backend and frontend checks, the local smoke and retrieval checks, PostgreSQL integration, and a container build. Passing these checks does not establish live-provider quality or deployed service health.

## Documentation

- [Architecture](docs/ARCHITECTURE.md) · [Local development](docs/LOCAL_DEV.md) · [Deployment](docs/DEPLOYMENT.md) · [Optional billing](docs/DEPLOYMENT.md#optional-billing)
- [Evaluator guide](eval/README.md) · [Metrics](eval/METRICS.md) · [Format](eval/FORMAT.md) · [Experiments](eval/EXPERIMENTS.md)
- Current status · [application review](docs/REVIEW_DEC_2026.md) · [evaluator assessment](docs/PAGEGOLD_RC_ASSESSMENT.md)
- Historical records · [October preview](docs/GO_LIVE.md), [docs/history](docs/history/) and raw evidence in [docs/verification](docs/verification/)

## Contribute

Open work includes independent label review and hosted recovery and isolation tests. [Current status](docs/REVIEW_DEC_2026.md#status-update-13-december-2026) · [Contributor guide](CONTRIBUTING.md) · [Security reporting](SECURITY.md)

## Author

Built by [Salim Tagemouati](https://salimtagemouati.dev) · [LinkedIn](https://www.linkedin.com/in/salim-tagemouati/) · [GitHub](https://github.com/salimtagemouati)

## License

[MIT](LICENSE).
