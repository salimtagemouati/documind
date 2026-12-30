# DocuMind

[![CI](https://github.com/salimtagemouati/documind/actions/workflows/ci.yml/badge.svg)](https://github.com/salimtagemouati/documind/actions/workflows/ci.yml)

Ask questions about your documents and see the exact page and sentence behind each answer. DocuMind can run entirely on your own computer, with a local AI model, so document text is not sent to an outside AI provider. When the documents don't contain the answer, it is built to say so.

**[Try the public demo](https://documind-demo-one.vercel.app/demo)** (fictional files, no account, no AI model) · [Browser reader](https://documind-reader.vercel.app) · [90-second demonstration](docs/DEMO_SCRIPT.md)

![Private mode: a question about a warranty, the answer, and the cited sentence highlighted on page 3](docs/screenshots/private/02-cited-answer.png)

## What it does

- **Cited answers.** The server accepts an answer only if its quotes occur in the source and its figures occur in a quote.
- **English and French**, including a question in one language about a document in the other.
- **Private by permission.** Files are shared with people or groups. Administrators and auditors get no hidden access, and removing access also hides earlier answers.
- **Audit log** of who did what, without questions, answers or file names.
- **Measured, not assumed.** Committed evaluations cover both page retrieval and answers, including the failures.

## Three modes

| Mode | Where text goes | For |
| --- | --- | --- |
| Private | Your machine: LM Studio or Ollama, PostgreSQL | Confidential documents |
| Demo | The server running the demo; quotes excerpts, no AI model | Trying it out |
| Cloud | The AI provider you configure | Hosted use |

DocuMind never switches from private to cloud by itself.

## Run it privately

You need Docker and [LM Studio](https://lmstudio.ai) with one chat and one embedding model.

```bash
make doctor         # what is missing
make private-up     # http://127.0.0.1:8088
make seed-demo      # optional fictional organization
```

Installation, model choice, upgrades and troubleshooting: [private deployment](docs/PRIVATE_DEPLOYMENT.md).

```mermaid
flowchart LR
    B[Browser] --> W[nginx + React]
    subgraph internal [Docker network without internet access]
        G[ASP.NET Core<br/>organizations, permissions, audit]
        A[FastAPI<br/>documents, search, answers]
        P[(PostgreSQL + pgvector<br/>row-level security)]
    end
    W --> G --> A
    G --> P
    A --> P
    A --> R[Relay, one destination] --> L[LM Studio or Ollama<br/>on the host]
```

Each service checks permissions itself, and the database checks them again. Contracts: [private architecture](docs/private-platform/ARCHITECTURE.md). Demo and cloud modes: [architecture](docs/ARCHITECTURE.md).

## Results

All test documents are fictional and **the expected answers are AI-drafted and unreviewed**. Full report: [evaluation](docs/EVALUATION_REPORT.md).

### Answers in private mode

Qwen 3.5 9B (4-bit) on a MacBook Air M5 with 16 GB, `documind-answers-v1`, 30 held-out questions scored once with the right documents supplied:

| Measure | Result |
| --- | --- |
| Every expected fact present | 24 of 25 |
| Unanswerable questions declined | 5 of 5 |
| Conflicting documents reported | 0 of 1 |
| Time per answer, median / 95th percentile | 4.3 s / 6.7 s |

On 144 harder questions about long documents, with six pages of search results as evidence (`documind-answers-v2`):

| Measure | Qwen 3.5 9B (default) | Qwen 3.5 4B |
| --- | ---: | ---: |
| Every expected fact present | 93 of 110 | 90 of 110 |
| Declined when the answer was not there | 32 of 34 | 30 of 34 |
| Conflicting documents reported | 4 of 8 | 4 of 8 |
| Time per answer, median / 95th percentile | 11.8 s / 20.9 s | 5.0 s / 9.8 s |

These were measured before the answer rules changed on 2026-12-30. About 1 answer in 7 is incomplete or wrong here, so check the cited page.

On 84 new questions about similar contracts, missing answers, contradictions and replaced editions, the new rules never gave another company's or edition's value (the old ones did 7 times in 74 cases) and answered 58 of the 60 answerable questions. Some rules changed again after these tests; see the [evaluation report](docs/EVALUATION_REPORT.md). Why 9B stays the default: [model selection](docs/MODEL_SELECTION.md).

### Page search in long documents

[`documind-retrieval-v3`](eval/datasets/v3/README.md): fictional contracts, guides and manuals of 11 to 84 pages in English and French. 55 held-out questions with evidence, scored once, selected documents, K=3:

| Search | Right page in the first three (recall) | nDCG@3 |
| --- | ---: | ---: |
| **Private mode, keywords and Qwen3 embeddings** | 0.691 | 0.623 |
| Private mode, keywords only | 0.618 | 0.557 |
| Demo (SQLite) | 0.518 | 0.456 |

Embeddings help here, but reworded questions still often miss. The rankings change by a few questions, so treat small differences as noise.

### Page retrieval in the demo

Retrieval only, on [`documind-retrieval-v2`](eval/datasets/v2/README.md) (88 English and French questions over fictional documents, 11 categories), nDCG@3, selected-document scope. Configurations were tuned on dev and frozen; the test split was scored once ([experiment log](eval/EXPERIMENTS.md)).

| Retriever | Dev (40 with evidence) | Test (40 with evidence, held out) |
| --- | ---: | ---: |
| Character 2–4-gram TF-IDF (reference) | 0.939 | 0.945 |
| BM25 (reference) | 0.920 | 0.899 |
| **DocuMind SQLite pipeline** | 0.854 | 0.850 |

Each split also has four questions without gold pages, excluded from these means. The application missed cross-lingual evidence on both splits. Labels were drafted with AI and have not been independently reviewed, and these numbers measure retrieval, not answer correctness.

## Security and limitations

- The public demo has no model. It quotes a sentence or says the files do not cover the question. On 204 unseen questions it quoted 62 of 93 available answers and gave 7 unsupported ones ([details](docs/EVALUATION_REPORT.md)). The rules of private mode do not apply there.
- DocuMind tells you when sources disagree or a question fits several documents, but only if search found both passages.
- A valid quote proves the text exists, **not that the answer is right**. Check the page before relying on it.
- Private mode is a tested prototype for one machine. It has not had an independent security review. It has no TLS, single sign-on or automatic backups, and registration is open to anyone who can reach it.
- The audit log is not tamper-proof: the database owner can change it.
- One answer is generated at a time. Many users at once were not measured.
- In long documents, search misses the right page in its first three results for about 3 questions in 10. When you know the document's own wording, use it.
- Scanned PDFs need OCR first.

What is enforced, what is assumed and the known gaps: [security model](docs/SECURITY_MODEL.md).

## Try the demo locally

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

## Run the browser reader locally

From `frontend`, run `npm ci` and `npm run dev:reader`. To publish, run `npm run build:reader` and deploy only `dist-reader/` with `reader/vercel.json` copied into its root. The reader accepts up to 10 MB, 150 PDF pages and 500,000 extracted characters. Scanned PDFs require OCR first.

## Docker

`python3 scripts/setup_local.py` followed by `docker compose up --build` runs the full application with SQLite and a persistent local volume. Hosted PostgreSQL, Supabase Storage and Redis need extra configuration: see [deployment](docs/DEPLOYMENT.md).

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
python3 -m unittest discover -s eval/answers/tests -t eval/answers/tests

# Private mode (needs Docker)
backend/.venv/bin/python scripts/check_access_control.py
backend/.venv/bin/python scripts/check_private_retrieval.py
business-api/test.sh
backend/.venv/bin/python scripts/private_e2e.py    # needs the running stack
```

Backend tests use test configuration and mock AI and Supabase calls. The process smoke test uses disposable SQLite. A separate local PostgreSQL integration check, `backend/.venv/bin/python scripts/check_pgvector.py`, requires Docker and uses a disposable container and deterministic vectors. CI runs backend and frontend checks, the local smoke and retrieval checks, PostgreSQL integration, and a container build. Passing these checks does not establish live-provider quality or deployed service health.

## Documentation

- Private mode · [deployment](docs/PRIVATE_DEPLOYMENT.md) · [security model](docs/SECURITY_MODEL.md) · [model selection](docs/MODEL_SELECTION.md) · [evaluation](docs/EVALUATION_REPORT.md) · [decisions](docs/private-platform/DECISIONS.md) · [status](docs/private-platform/STATUS.md)
- Demo · [guided local demo](docs/demo/README.md) · [90-second script](docs/DEMO_SCRIPT.md)
- [Architecture](docs/ARCHITECTURE.md) · [Local development](docs/LOCAL_DEV.md) · [Deployment](docs/DEPLOYMENT.md)
- [Evaluator guide](eval/README.md) · [Metrics](eval/METRICS.md) · [Format](eval/FORMAT.md) · [Experiments](eval/EXPERIMENTS.md)
- Current status · [application review](docs/REVIEW_DEC_2026.md) · [evaluator assessment](docs/PAGEGOLD_RC_ASSESSMENT.md)
- Historical records · [October preview](docs/GO_LIVE.md), [docs/history](docs/history/) and raw evidence in [docs/verification](docs/verification/)

## Contribute

Open work includes independent label review and hosted recovery and isolation tests. [Current status](docs/REVIEW_DEC_2026.md#status-update-13-december-2026) · [Contributor guide](CONTRIBUTING.md) · [Security reporting](SECURITY.md)

## Author

Built by [Salim Tagemouati](https://salimtagemouati.dev) · [LinkedIn](https://www.linkedin.com/in/salim-tagemouati/) · [GitHub](https://github.com/salimtagemouati)

## License

[MIT](LICENSE).
