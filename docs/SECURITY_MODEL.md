# Security model of private mode

What is enforced, how it was checked, and what is not covered. The contract is in [private-platform/ARCHITECTURE.md](private-platform/ARCHITECTURE.md). This is not a certification or a compliance statement, and nobody independent has reviewed it.

## Who can see a document

- A personal document: its owner.
- An organization's document: current members who own it, or hold a direct or group grant. Everyone else gets "not found", including the organization's owners, admins and auditors.
- Permission is checked before retrieval, and again before a generated answer is stored or returned.
- After revocation, earlier answers that used the document hide their text and sources. The person's own question stays.

One SQL function decides. ASP.NET Core and PostgreSQL row-level security call it. FastAPI uses an equivalent expression that a test compares with the function over 1,200 generated decisions.

## Layers

| Layer | Protects against |
| --- | --- |
| Gateway checks (ASP.NET Core) | Requests for unreadable documents and unknown paths |
| Internal token plus user token | Calling the AI service directly |
| FastAPI checks | A mistake in the gateway |
| Row-level security, separate database roles | A query that forgets its filter |
| Internal Docker network | The AI service, gateway or database contacting the internet |
| Exact host allow-list, no redirects or proxies | A configuration pointing at a remote model |
| Startup validation | Private mode with cloud keys, Supabase or Sentry configured |
| Browser content policy | The page loading or contacting another origin |

## Document text is untrusted

Evidence reaches the model as data with opaque IDs. The server accepts an answer only if each quote occurs in its evidence and every figure occurs in a quote. This limits what an instruction hidden in a document can achieve; it does not rule out influence on wording. **A valid citation shows that the text exists, not that the answer is right.**

To find out whose document a clause belongs to, the server reads the full text of the selected documents, with the same permission filter as search. A name in the question that occurs in none of them leads to the usual "not found" reply. The reply never says whether another document, one the person cannot open, contains it.

## Audit log

Records who did what, when and with which outcome, model and latency. It never stores questions, answers, excerpts, file names or credentials. Application roles can add events but not change or delete them. It is **not tamper-proof**: whoever holds the database owner's password can alter it. There is no automatic retention limit; deleting old events is a manual task for the database owner. Sign-in and personal-document events belong to no organization, so auditors cannot see them in the interface.

## Assumptions

- The machine, its administrator and the local model runtime are trusted. LM Studio's own logs and settings are outside DocuMind's control.
- LM Link in LM Studio, and cloud models in Ollama, can forward requests off the machine through a local address. Keep LM Link off. DocuMind refuses Ollama cloud models.
- Anyone who can read `deploy/private.env` can impersonate any user.
- The gateway cannot create user tokens, because it holds only the public key. If it were compromised, it could still read passwords and tokens that pass through it, and act as any user towards its own database tables. See [token signing](private-platform/TOKEN_SIGNING.md).
- Disk encryption and backups are the operator's responsibility. Files and database volumes are not encrypted by DocuMind.

## Known gaps

- Registration is open to anyone who can reach the address. A new account sees nothing until it is given access.
- If the owner of an organization's document leaves and nobody else may share or delete it, nobody can manage it. There is no ownership transfer yet.
- Anyone with `share` can revoke any grant on that document.
- A multi-document answer saved at the instant one of its documents is deleted may remain in the database. History hides it.
- Rate limits are per process and reset on restart.
- No single sign-on, no multi-factor sign-in, no malware scanning of uploads.

## How it was checked

`scripts/check_access_control.py` (87 checks on PostgreSQL through the real roles), `business-api/test.sh` (140 tests), and `scripts/private_e2e.py` (37 checks on the running stack), on 2026-12-29.
