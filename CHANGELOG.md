# Changelog

## Unreleased

### Private mode

- Run DocuMind on one machine with a local model: `make private-up` starts the interface, an ASP.NET Core gateway, FastAPI, PostgreSQL and a relay to LM Studio or Ollama. The services have no route to the internet. See `docs/PRIVATE_DEPLOYMENT.md`.
- Private mode refuses to start with cloud keys, cloud model names or hosts outside its list, and never falls back to a cloud provider.
- Accept a local model's answer only if its quotes occur in the source and its figures occur in a quote. Otherwise try once more.
- Answer only for the company, contract, edition or site in the question. When a reply cannot be checked, quote a sentence only if it passes its own tests, and decline otherwise. Before, the fallback could show another company's clause or a page header.
- Tell apart written answers, quoted sentences, sources that disagree and questions that fit several documents. The API adds the statuses `conflicting_evidence` and `needs_clarification`.
- Stop rejecting correct answers that name a document, a section or a list item by its number.
- Sign user tokens with a key that only FastAPI holds. The gateway checks them with the public key. Demo and cloud mode are unchanged. See `docs/private-platform/TOKEN_SIGNING.md`.
- Share files inside an organization with people or groups. Removing access hides earlier answers. Administrators and auditors have no implicit access to files.
- Add an audit log with CSV export, and pages for people, groups and evaluation results.
- Search with bilingual keywords and versioned embedding indexes. `make reindex` changes the model without mixing vectors, and can roll back.
- Add `documind-retrieval-v3`, a benchmark of 120 questions on fictional documents of 11 to 84 pages. Embeddings improve the private search on it.
- Evaluate answers with `eval/answers`: 66 fictional questions, 144 more on long documents to compare models, and 143 about wrong, missing and conflicting evidence (103, 26 and 14). Labels are unreviewed. Scored separately from retrieval.

### Upgrade notes

- **Existing PostgreSQL deployments must apply migrations 007 and 008 before this version**, in every mode. Migrations 000 and 009 are only for the private stack.
- A limit of 0 for documents or daily questions now means no limit.

### Fixes

- Update pypdf to 7.2.0 for CVE-2026-150312, a PDF that uses too much memory. PDFs were already read in a separate process with a memory limit.
- Fix: a form feed inside a PDF page no longer shifts the page numbers after it.
- Serve fonts from the application instead of Google.
- Update axios to 1.23 and parse5 to 8.1.1 for their security advisories.
- Remove file names and email addresses from two log messages.

### Workspace and demo

- Start the demo faster after a quiet period: leave out AI and cloud packages that it never uses. They had taken its bundle over Vercel's size limit, so each cold start installed packages before answering.
- Choose the demo's quotes by meaning and by the kind of answer asked for, still without a language model. "Who won the 1998 World Cup?" no longer returns a sentence about world-wide access. Results are in `docs/EVALUATION_REPORT.md`.
- Say "Not enough information" when the files do not answer, show the closest passage if there is one, and offer questions the files do cover.
- State that the demo runs no language model, and link to the private setup guide.
- Fix: the first guided question shows the PDF page again instead of its extracted text.
- Fix: reloading the demo ten times in an hour no longer locks a visitor, or an office sharing one address, out of it. The limit is now 30 openings a minute. A limit message names a waiting time only when the server sends one.
- Allow 60 questions an hour in the demo without a model. With a model the limit stays at 10.
- Redesign the landing page, demo, sign-in and workspace. Answers open beside the cited PDF page with the quoted sentence marked. Text files, and PDFs that are no longer in the browser session, show the extracted passage instead.
- Quote whole sentences when a PDF wraps them across lines.
- Replace the sample agreement with a typeset two-page contract. The warranty and setup fee facts are unchanged.
- Remove the in-app benchmark window, which only showed expired results. Current retrieval results are on the landing page.
- Return expired demo visitors to the demo instead of a sign-in form.
- Fix: PDF uploads work on hosts that keep Python packages outside the interpreter's site-packages, such as Vercel. The isolated PDF worker could not import its parser there.
- Wrap long source names on phones and keep document comparisons available while reading evidence. Refresh usage after questions and distinguish lifetime processing from stored file counts.
- Open registration directly from the sample library. Returning to the demo keeps an existing personal workspace signed in.
- Load older documents in the dashboard, keep selections across pages, ask before deletion and keep progress connections open during updates.
- Show stored files and questions asked today in the file list. Report limits directly.
- Explore six guided questions, compare files and open the highlighted source page of the fictional Linden PDF. Explain cold starts and temporary storage.
- Quote complementary passages for compound questions, preserving the source and page of each excerpt.
- Seed the sample library atomically and restore missing demo documents after partial initialization.

### Accounts

- **Breaking:** remove billing, including the Stripe settings and `/billing` routes. Every account has the same limits. Rename `STRIPE_FREE_DOC_LIMIT` to `MAX_DOCUMENTS_PER_USER` and `STRIPE_FREE_QUERY_LIMIT` to `MAX_QUERIES_PER_DAY`. PostgreSQL migration 002 is now `002_daily_quota.sql`; optional migration 006 drops the old billing columns and cannot be undone.
- Count only retained documents toward usage.
- Discard late responses after logout or account changes. Verify the profile before opening a new workspace and reuse an already refreshed session for delayed requests.
- Rotate registered users’ refresh tokens and revoke the current session on logout. Apply PostgreSQL migration 004 before upgrading.

### Processing and deployment

- Use the hosting project’s signing key for future demo deployments. Configure it before deploying this version.
- Resume interrupted uploads from saved originals using persisted leases and atomic chunk replacement. Apply PostgreSQL migration 005 before upgrading.
- Isolate PDF extraction in a subprocess with a wall timeout, CPU limits on Unix and a Linux memory limit.

### Repository cleanup

- Host the full application at https://documind-demo-one.vercel.app in keyless demo mode (`scripts/build_vercel_demo.py`).
- Fix: a unique-constraint conflict no longer marks the database unavailable for the rest of the process; it returns 409.
- Fix: the public demo account uses fixed identifiers and seeds under a lock, so demo tokens survive stateless or multi-instance hosting and concurrent first requests do not race.
- Fix: the keyless excerpt engine prefers a full sentence over a short heading with the same term overlap, so "How long is the warranty?" quotes the warranty sentence rather than the "Warranty" heading.
- Stop tracking the vendored third-party agent skill (`.agents/`, `skills-lock.json`) and remove the superseded `backend/scripts/verify_gemini_key.py`; sort imports in `scripts/`.
- Add `TRUSTED_CLIENT_IP_HEADER` so rate limits key on the visitor's address behind a trusted proxy.
- Rewrite the README around the live reader, the hard engineering problems and the v2 retrieval results; move configuration, offline evaluation and HTTP examples to `docs/LOCAL_DEV.md`. Move superseded audits and plans to `docs/history/` and raw run outputs to `docs/verification/`, updating every link and the scripts that write them.
- Remove 26 unreferenced, superseded files: the September handoff, five intermediate live Gemini attempt logs not cited by any document, two unused screenshots, and October command-output and audit snapshots in `docs/verification/` that `docs/verification/december-review.json` supersedes. Cited evidence, including the passing and failed live runs named in the engineering audit, is kept. Removed files remain in git history.

### pagegold 0.1.0rc1 (evaluator release candidate, not published)

- Package the page scorer as `pagegold` (`eval/pagegold`, standard library only, Python 3.10+) with `score`, `compare`, `validate`, `queries`, `review-export` and `review-summarize` commands, JSON and Markdown reports, and exit codes 0/1/2.
- Add Success@K and Complete@K, per-category means, first rank of every gold page, tie detection for scored runs, and a `corpus` scope for open search alongside the per-document `selected` scope.
- Validation reports every problem at once: run/dataset hash mismatch, missing, unknown and other-split case IDs, non-integer or boolean pages, out-of-scope documents, nonexistent pages, duplicate JSON keys, NaN. Dataset validation checks cross-split documents, evidence outside a question's documents, duplicate evidence and evidence quotes that do not occur on their page, and warns about questions or pages duplicated across splits.
- Held-out splits are refused without `--allow-heldout`.
- `compare` reports improved, degraded and mixed questions, newly missing and newly found gold pages, rank changes, per-category deltas, an exact sign test and a seeded bootstrap interval, and applies `--max-mean-drop`, `--max-degraded` and `--fail-on-newly-missing` gates.
- Add `documind-retrieval-v2`: 14 fictional English and French documents, 88 questions in 11 categories, dev/test split by document, deterministic builder. Labels are AI-drafted and unreviewed.
- Add BM25 and character n-gram reference retrievers, a reproducible benchmark runner, results for three retrievers, an experiment log with the held-out run, framework adapters (untested against installed frameworks) and an independent label review workflow.
- **Breaking:** `eval/score_pages.py` now delegates to pagegold. Its JSON report uses `cases` and `without_gold` instead of `answerable` and `without_gold_pages`, and adds fields. Metric values are unchanged. The old `eval/test_score_pages.py` moved to `eval/tests/`.
- `scripts/export_retrieval.py` accepts `--dataset` and `--split`; the v1 development export is byte-identical.

- Score third-party page rankings on the frozen development split using Python's standard library. CI replays the application rankings.
- SQLite lexical search requires matching evidence for short-token queries and returns no passages for punctuation-only queries.
- Refresh affected parser, model gateway and browser dependencies. Add a read-only manual CI source-candidate build with dependency inventories.
