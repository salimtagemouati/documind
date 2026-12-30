# Private platform: architecture and contracts

This is the build contract for private mode. Code and this file must agree; change both together.
The demo and cloud paths are described in [../ARCHITECTURE.md](../ARCHITECTURE.md) and do not use the business API.

## Shape

```mermaid
flowchart LR
  B[Browser] --> W[web: nginx + built SPA]
  W --> N[business-api: ASP.NET Core]
  N -->|user token + internal token| A[ai-service: FastAPI]
  N --> P[(PostgreSQL + pgvector)]
  A --> P
  A --> S[(local originals volume)]
  A -->|allow-listed host only| M[LM Studio on the host, or Ollama]
```

Only `web` publishes a port, on 127.0.0.1. `ai-service` and `postgres` are reachable only on the internal network.

## Modes

| | demo | private | cloud |
| --- | --- | --- | --- |
| Selected by | `DOCUMIND_MODE=demo`, or unset with `LLM_MODEL=local/excerpts` | `DOCUMIND_MODE=private` only | `DOCUMIND_MODE=cloud`, or unset otherwise |
| Answers | extractive | LM Studio (default), Ollama or extractive | existing LiteLLM providers |
| Database | SQLite | PostgreSQL | PostgreSQL or SQLite |
| Cloud keys, Sentry, Supabase | ignored | refused at startup | allowed |

`Settings.mode` is the effective mode. `Settings.check_mode` rejects contradictions at startup.

## Identity and service trust

- FastAPI is the only identity system: `users`, `refresh_sessions` and `/api/v1/auth/*` are unchanged.
- FastAPI signs user tokens with ES256 and `JWT_PRIVATE_KEY` (`type=access`, `sub`, `exp`, `iss=documind`, `aud=documind-api`). The business API has only `JWT_PUBLIC_KEY`: it can check a token and that the user is active, but cannot create one. See [token signing](TOKEN_SIGNING.md).
- For each proxied call the business API adds `X-Internal-Token`: an HS256 JWT signed with `INTERNAL_SERVICE_KEY`, claims `iss=documind-business-api`, `aud=documind-ai-service`, `sub=<user id, or "anonymous" for auth routes>`, `cid=<correlation id>`, `iat`, `exp` = 60 s. It strips any `X-Internal-Token` sent by the browser.
- In private mode FastAPI rejects every route except `/health` and `/ready` without a valid internal token, and when `sub` differs from the bearer token's `sub`. It still requires the user's bearer token and performs its own permission checks. The internal token grants no access by itself.
- `X-Correlation-ID`: accepted from the browser only if it matches `^[A-Za-z0-9-]{8,64}$`, otherwise generated. Returned on every response, logged by both services and stored on audit events.

## Database roles (private mode)

| Role | Used by | RLS |
| --- | --- | --- |
| `documind_owner` | migrations only | owner |
| `documind_ai` | FastAPI request handling (`DATABASE_URL`) | enforced |
| `documind_system` | FastAPI sign-in, ingestion, reindexing (`SYSTEM_DATABASE_URL`) | bypassed |
| `documind_api` | business API | enforced |

Migrations `000_private_bootstrap.sql` (schema `auth` and the roles older migrations mention) and `009_private_roles.sql` (login roles, grants, policies) are applied only to the private stack, by `python -m app.db.migrate`. Request transactions run `SELECT set_config('app.user_id', <uuid>, true)`, which is transaction-local, so a pooled connection cannot carry a user into the next request. It must be reapplied after every commit. `auth.uid()` in the private database reads that setting, so the existing owner policies keep their meaning.

## Access rules

`has_document_permission(user, document, permission)` in migration 007 is the single definition. `app/services/authorization.py` holds the portable SQLAlchemy equivalent for SQLite, and an integration test asserts the two agree.

- Deny by default. Personal documents (`organization_id` NULL) belong to their owner only.
- Organization documents require current membership plus document ownership or a direct or group grant.
- Organization owners and admins manage people and groups. They get no implicit access to document content.
- `read`: metadata, analysis, original file. `query`: ask questions, implies `read` because answers quote the text. `manage`: retry and reindex, implies `query`. `delete` and `share`: each implies `read` only.
- Auditors see audit events. The role itself opens no documents and cannot upload; an explicit grant works as for anyone else. Owners and admins also see audit events.
- A document the caller cannot read is reported as 404, never 403.
- Only the permission needed for the call is checked, before retrieval, and again before a generated answer is returned.
- History: an item is returned with its answer and sources only while the user still has `query` on every document in it. Otherwise the user's own question stays and `answer` becomes empty, `sources` empty and `access_revoked` true. Restoring access restores the item.

## Business API (`/api/v1`, snake_case JSON, errors `{"detail": "..."}`)

Implemented in ASP.NET Core:

| Method and path | Who | Body or notes |
| --- | --- | --- |
| GET `/organizations` | any user | `[{id,name,role}]` |
| POST `/organizations` | any user | `{name}`; creator becomes owner |
| GET `/organizations/{id}/members` | member | `[{user_id,email,full_name,role}]` |
| POST `/organizations/{id}/members` | owner, admin | `{email,role}`; existing accounts only |
| PATCH, DELETE `/organizations/{id}/members/{user_id}` | owner, admin | `{role}`; only owners change owners; the last owner cannot be removed |
| GET, POST `/organizations/{id}/groups` | member; owner, admin | `[{id,name,member_count}]`; `{name}` |
| DELETE `/organizations/{id}/groups/{group_id}` | owner, admin | |
| GET, POST `/organizations/{id}/groups/{group_id}/members` | member; owner, admin | `[{user_id,email,full_name}]`; `{user_id}` |
| DELETE `/organizations/{id}/groups/{group_id}/members/{user_id}` | owner, admin | |
| GET `/documents/{id}/permissions` | `share` | `{can_share, owner:{user_id,email}, grants:[{id,grantee_type,grantee_id,grantee_name,permission,created_at}]}` |
| POST `/documents/{id}/permissions` | `share` | `{grantee_type:"user"\|"group",grantee_id,permissions:[...]}`; grantee must belong to the document's organization; a non-owner cannot grant a permission they do not hold |
| DELETE `/documents/{id}/permissions/{grant_id}` | `share` | |
| GET `/organizations/{id}/audit-events` | owner, admin, auditor | query `action,actor_user_id,outcome,from,to,cursor,limit<=200`; `{items,next_cursor}` |
| GET `/organizations/{id}/audit-events.csv` | owner, admin, auditor | same filters, at most 10000 rows, formula-safe cells |

Proxied to FastAPI after authentication, rate limiting and, for `/documents/{id}...` and `/query`, a permission check: `/auth/*`, `/documents/*`, `/query/*`, `/analytics/*`, `/ws/*`, `/system/*`, `/evaluations/*`.

## AI service additions

| Path | Notes |
| --- | --- |
| GET `/system/status` | signed-in users; `{mode, external_processing, generation:{provider,model,available,reason,detail,digest,quantization,context_tokens}, embeddings:{provider,model,available,reason,detail,dimensions,index_version,stale_documents}, database, storage}`; `reason` is `runtime`, `missing`, `several`, `stale` or `other`; available in every mode; no URLs, keys or paths |
| GET `/evaluations/latest` | signed-in users; `{retrieval, answers}` from `eval/results/v2/dev/summary.json` and `eval/answers/results/latest.json`, each present only if its file exists, or 404 when neither does |
| GET `/documents/{id}/file` | original bytes, `read` permission |
| POST `/documents/upload` | optional form field `organization_id`; caller must be owner, admin or member there |
| Documents | adds `organization_id`, `owner_user_id` and `permissions` (what the caller may do) |
| Query responses | existing fields unchanged; adds `retrieval_mode` (`hybrid` or `lexical`) and `retrieval_reason`, `status` ([five values](#kinds-of-answer)) and `citations: [{source, document_id, page_number, quote}]`, where `source` is the 1-based position in `sources` |

## Generation contract

The model receives opaque evidence IDs (`E1`..`En`) and returns `{"status","answer","citations":[{"evidence_id","quote"}]}`. The server resolves IDs to documents and pages, requires each quote to occur in that evidence after whitespace and Unicode normalization, and allows one repair attempt. Page numbers and document IDs from the model are ignored. A valid quote shows that the text exists, not that it proves the claim.

### Kinds of answer

| `status` | Meaning | Shown as |
| --- | --- | --- |
| `answered` | Written by the model; quotes and figures checked | Answer |
| `extractive_fallback` | A sentence quoted from a document, not a written answer | Quoted from the source, not a written answer |
| `conflicting_evidence` | Sources about the same thing disagree and none says it replaces the other. Every version is cited | The sources disagree |
| `needs_clarification` | The answer depends on which company or document is meant. Each one is given by name | Which one do you mean? |
| `insufficient_evidence` | No supported answer. No passage is presented as one | Not enough evidence |

### Whose document is it?

A clause rarely names the company it binds. `services/scope.py` reads the full text of the selected documents, limited to those the user may query, and answers three questions without a model or a list of known names:

1. Which documents mention a name from the question that the others lack? Evidence from the rest may not answer it.
2. Do several names take each other's place in the same phrases of a document ("Muster point: Easton", "Muster point: Garrow")? A quote about one never answers for another.
3. Does a document open by saying that it replaces or amends another? Then the model is asked once whether the value it cites is still in force.

A second, short model call decides only what names cannot: a name that no document contains, a quote that shares no word with the question, and the sentence chosen by the fallback. Asking it about every answer was tried and dropped, because it refused more right answers than it caught wrong ones.

### When the model's reply cannot be checked

After two rejected replies, or without a model, `extract` looks for one sentence that passes every test: it is a full sentence, not a header, heading or reference; it belongs to the subject of the question; it contains the words that say what is asked; it states a date or figure if one is asked for; it respects dates and numbers in the question; and no other document seems to say something else. If none does, or two fit equally well, there is no answer. Its rank in the search results is never a reason to choose it.

It compares words, so it cannot answer across languages, and it declines most reworded questions.

## Local runtime

LM Studio's OpenAI-compatible server (`http://localhost:1234/v1`) is the default for generation and embeddings on macOS. Ollama is the alternative for portable deployments. Identifiers come from the runtime (`GET /v1/models`, `/api/tags`) and are never assumed. Embedding dimensions are measured from a real response.

Observed on LM Studio 0.4.32 with `qwen/qwen3.5-9b` (2026-12-29): `reasoning_effort: "none"` on `/v1/chat/completions` turns thinking off. LM Studio's documentation does not list it there. Without it, schema-constrained replies arrive with empty `content`.

Two routes can leave the machine through a local address, so the host allow-list cannot see them: LM Studio's LM Link and Ollama's cloud models. `make doctor` warns about the first; the Ollama client refuses the second.

## Answer cache

Private mode does not cache answers, so a revoked permission cannot be bypassed by an earlier reply.

## Audit

Both services insert into `audit_events`; no application role has UPDATE or DELETE. Metadata only: never question text, answers, excerpts, filenames, passwords or tokens. The log is append-oriented, not tamper-proof: the database owner can still change it.

Login, registration, provider, command-line reindex and personal-document events have no organization, so they are stored but not visible to any organization's auditors. `evaluation.run` is reserved: evaluations run outside the application and record nothing.

Actions: `auth.login`, `auth.register`, `document.upload`, `document.delete`, `document.open`, `query.ask`, `query.answer`, `query.abstain`, `permission.grant`, `permission.revoke`, `organization.create`, `member.add`, `member.update`, `member.remove`, `group.create`, `group.delete`, `group.member_add`, `group.member_remove`, `access.denied`, `provider.changed`, `index.rebuild`, `evaluation.run`, `audit.export`.

## File ownership while building

| Area | Files |
| --- | --- |
| Inference | `backend/app/services/{ai_service,llm_limiter,rerank_service,model_options,grounded,local_analysis}.py`, `backend/app/services/providers/`, `backend/app/api/routes/system.py`, `backend/app/core/egress.py`, `scripts/doctor.py` |
| Retrieval | `backend/app/services/{rag_service,lexical_search,document_processor}.py`, `backend/app/services/embeddings/`, `backend/app/cli/reindex.py`, `eval/retrievers`, `eval/EXPERIMENTS.md`, `eval/results` |
| Access control | `backend/app/services/{authorization,audit,cache_service,quota_service}.py`, `backend/app/api/routes/{auth,documents,query,analytics,ws}.py`, `backend/app/core/{security,internal_auth}.py`, `backend/app/db/`, `backend/migrations/009_private_roles.sql`, `backend/app/main.py` |
| Business API | `business-api/` |
| Interface | `frontend/` |
| Lead | `backend/app/core/config.py`, `backend/app/models/models.py`, migrations 007 and 008, `deploy/`, `Makefile`, `.github/`, `eval/answers/`, `docs/`, `README.md`, `CHANGELOG.md` |
