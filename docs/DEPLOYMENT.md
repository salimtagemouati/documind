# Deploy DocuMind on Google Cloud Run

Target architecture: Vercel frontend, Cloud Run FastAPI backend, Supabase PostgreSQL/storage, and an external Redis service. Cloud Run replaces the previous Render backend.

Official references:

- [Deploy a FastAPI service](https://cloud.google.com/run/docs/quickstarts/build-and-deploy/deploy-python-fastapi-service)
- [Configure Secret Manager secrets](https://cloud.google.com/run/docs/configuring/services/secrets)
- [Cloud Run WebSockets](https://cloud.google.com/run/docs/triggering/websockets)
- [Minimum instances](https://cloud.google.com/run/docs/configuring/min-instances)

## 1. Prerequisites

- Google Cloud CLI installed and authenticated.
- A Google Cloud project with billing enabled.
- Supabase migrations applied, including the 768-dimensional pgvector migration and HNSW index.
- `backend/.env.production` present locally and ignored by Git.
- A TLS production Redis URL (`rediss://`). The deployment validator requires it and production readiness checks connectivity.
- A dedicated Cloud Run service account.

Create the service account and grant only the permissions it needs:

```bash
gcloud iam service-accounts create documind-runner \
  --display-name="DocuMind Cloud Run runtime"

gcloud projects add-iam-policy-binding "$GOOGLE_CLOUD_PROJECT" \
  --member="serviceAccount:documind-runner@$GOOGLE_CLOUD_PROJECT.iam.gserviceaccount.com" \
  --role="roles/secretmanager.secretAccessor"
```

The deployer also needs Cloud Run Admin, Service Account User, Cloud Build permissions, and permission to create Secret Manager versions.

## 2. Prepare local configuration

Run `backend/.venv/bin/python scripts/setup_production.py` from the repository root. It creates ignored `backend/.env.production`, preserves existing files, generates a production signing secret and reuses the local Gemini key. Fill remaining placeholders locally. Pass `--env-file .env.production` to the helper when running from `backend/`. Required entries include:

- application signing secret;
- Supabase URL, database URL, anonymous key, and service-role key;
- Google provider key;
- frontend URL and allowed origins (include that exact HTTPS origin without a trailing slash);
- production Redis URL;
- optional billing and monitoring settings.

Do not paste secret values into `gcloud` arguments, CI variables, shell history, or tracked YAML. The deployment script reads `backend/.env.production` and streams each secret value to Secret Manager over stdin. Secret references, not values, are attached to Cloud Run.

### Optional billing

Keep payments disabled for the public demo. Checkout requires `STRIPE_SECRET_KEY`, `STRIPE_PRICE_ID_PRO` and `STRIPE_WEBHOOK_SECRET`. Use the same Stripe account and mode for all three. Configure snapshot events for `POST /api/v1/billing/webhook` using the [event list in the service](../backend/app/services/stripe_service.py).

Each verified event prompts a fresh subscription lookup by linked customer and configured price. Only an active match grants Pro. Replays repeat the lookup. PostgreSQL serializes these updates per customer. Provider failures return 503 and preserve the last stored plan. Registered users can request the same check at `POST /api/v1/billing/sync`. There is no periodic billing sweep. Verify checkout, portal returns, retries and cancellation in an isolated Stripe test environment before enabling payments. The automated tests use local signatures and mocked provider responses.

## 3. Validate, then deploy

Choose the Cloud Run region closest to the Supabase database, because database round trips usually dominate API latency. `europe-west1` is only the script default and should be changed when the database is elsewhere.

```bash
cd backend

.venv/bin/python ../scripts/deploy_cloud_run.py \
  --project "$GOOGLE_CLOUD_PROJECT" \
  --env-file .env.production \
  --region europe-west1 \
  --service-account "documind-runner@$GOOGLE_CLOUD_PROJECT.iam.gserviceaccount.com"
```

The first invocation validates configuration and prints a secret-free plan. Add `--apply` only after reviewing it:

Validation rejects template values, SQLite database URLs, local-only frontend origins, and a localhost Redis URL before any secret version or Cloud Run revision is created.

```bash
.venv/bin/python ../scripts/deploy_cloud_run.py \
  --project "$GOOGLE_CLOUD_PROJECT" \
  --env-file .env.production \
  --region europe-west1 \
  --service-account "documind-runner@$GOOGLE_CLOUD_PROJECT.iam.gserviceaccount.com" \
  --apply
```

The deployment uses:

- one vCPU and 1 GiB memory;
- one minimum instance to reduce cold-start latency;
- startup CPU boost;
- instance-based CPU allocation for processing and WebSocket activity;
- concurrency 40, maximum 10 instances;
- 60-minute request timeout and best-effort session affinity for WebSockets;
- one asynchronous Uvicorn worker per container.

These settings favor responsiveness over the lowest possible cost. Apply [migrations 004 and 005](LOCAL_DEV.md#supabase-postgresql-and-pgvector) before deploying. Recovery depends on persisted jobs, shared file storage and an active API instance. Drain old workers before cutover. Rehearse recovery before relying on it in production. Tune them using Cloud Run latency, instance, CPU, memory, and billable-time metrics.

## 4. Cut over the frontend

After the Cloud Run readiness check succeeds, set the Vercel production variable for the full frontend build (`npm run build`). The standalone browser reader does not call this API.

```text
VITE_API_URL=https://YOUR_CLOUD_RUN_HOST/api/v1
```

Redeploy the frontend, then update the backend `ALLOWED_ORIGINS` and `FRONTEND_URL` values if the frontend domain changed. Do not remove the Render service until all checks below pass.

## 5. Verify before removing Render

```bash
gcloud run services describe documind-api \
  --project "$GOOGLE_CLOUD_PROJECT" \
  --region europe-west1
```

Then verify manually:

1. `/ready` and `/health` respond successfully on the Cloud Run URL.
2. Registration, login, token refresh, and the public demo work.
3. Uploading a document reaches `ready` and progress reconnects after a forced WebSocket disconnect.
4. Single- and multi-document questions return grounded citations.
5. Demo upload, delete, and billing writes remain forbidden; the 11th demo query from one IP is rate-limited.
6. Stripe webhooks target the new Cloud Run endpoint and pass signature verification.
7. Vercel uses the Cloud Run API URL and browser CORS succeeds.
8. Cloud Run logs contain no secret values or raw provider exceptions.

Keep Render available for rollback until production traffic and error rates are stable. The deleted `infra/render.yaml` remains recoverable from Git history.

## Cloud Run caveats

- WebSockets are supported, but each connection is still an HTTP request subject to the configured timeout. The frontend reconnect logic is therefore required.
- A minimum instance reduces cold starts but adds idle cost.
- Best-effort session affinity is not a substitute for Redis-backed shared state.
- `STORAGE_BACKEND=auto` or `supabase` is required for the hosted Supabase design; do not use `local` on an ephemeral container.
- The container filesystem is ephemeral; benchmark caches and uploaded documents must not rely on local persistence.

## Hosted demo on Vercel

[documind-demo-one.vercel.app](https://documind-demo-one.vercel.app/demo) runs the full application without a database service or model provider. `python3 scripts/build_vercel_demo.py --deploy` builds the React app for same-origin `/api/v1`, bundles the backend as one Python function and deploys it to the `documind-demo` Vercel project using the project’s production `SECRET_KEY`. Set a strong random value in the provider’s sensitive environment settings before the first deployment with this version. The script no longer generates a key or passes one as a command-line argument. It requires a signed-in Vercel CLI and the Hobby plan is sufficient. The repository-root `vercel.json` disables Git-triggered Vercel builds, because the deployable bundle exists only in the git-ignored `dist-demo/`; deploy with the script.

Each serverless instance keeps its own SQLite file in `/tmp`, so data resets when an instance is recycled. The public demo account and its documents use fixed identifiers and are re-seeded on demand, so a demo token issued by one instance works on another. Accounts and uploads created by visitors last only as long as the instance that holds them. Rate limits are keyed on Vercel's `x-real-ip` header (`TRUSTED_CLIENT_IP_HEADER`) and are per instance. Live WebSocket progress is unavailable on Vercel; the dashboard still picks up status changes through its 10-second refresh. The first request after a period of inactivity may take 15–20 seconds. This estimate varies by instance.
