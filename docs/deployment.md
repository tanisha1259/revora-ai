# Revora AI: Deployment Guide

Production deployment for the Next.js frontend, FastAPI API, and Supabase data layer.

The public web app is live at [https://revora-ai-nine.vercel.app/](https://revora-ai-nine.vercel.app/). The fixture-only demo is at [https://revora-ai-nine.vercel.app/demo](https://revora-ai-nine.vercel.app/demo).

Architecture: Vercel hosts the Next.js app, Render hosts the FastAPI service, Supabase provides PostgreSQL and authentication, and an OpenAI-compatible provider such as Groq is optional.

Related docs: [Architecture](architecture.md), [Development](development.md), [Roadmap](roadmap.md).

## Deployment order

1. Confirm migrations through `0011_credential_protection` are applied and the runtime role password is set.
2. Create the Render web service from `render.yaml` with production environment variables.
3. Create the Vercel project from `apps/web` and set the public environment variables.
4. Put the exact Vercel production origin into the API's `REVORA_CORS_ORIGINS` and redeploy the API.
5. Put the production site URL and callback URL into Supabase Authentication.
6. Run the smoke tests below. Do not run migrations from Render.

## 1. Supabase Authentication

In Authentication > URL Configuration:

- Site URL: `https://<vercel-production-domain>`
- Redirect URLs: `https://<vercel-production-domain>/auth/callback`
- Add `http://localhost:3000/auth/callback` and `http://localhost:3001/auth/callback` for local development.
- Add each Vercel preview callback only if preview deployments need to work. Preview origins must also be added explicitly to CORS.

The frontend uses only the Supabase URL and publishable key. Never add the service-role key to Vercel or to browser code.

## 2. Render API

Use New > Blueprint, select this repository, and keep `render.yaml` at the repository root.

| Setting | Value |
|---|---|
| Root Directory | `apps/api` |
| Runtime | Python 3.11 from `PYTHON_VERSION` or `.python-version` |
| Build Command | `pip install --upgrade pip && pip install -r requirements.txt` |
| Start Command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --proxy-headers --forwarded-allow-ips=*` |
| Health Check Path | `/health` (liveness; do not use `/ready`) |
| Plan | Free |
| Workers | 1 |

Required API environment variables:

```text
REVORA_ENVIRONMENT=production
REVORA_LOG_LEVEL=INFO
REVORA_CORS_ORIGINS=["https://<vercel-production-domain>"]
REVORA_SUPABASE_URL=https://<project-ref>.supabase.co
REVORA_SUPABASE_JWT_AUDIENCE=authenticated
REVORA_DATABASE_URL=postgresql+psycopg://revora_runtime.<project-ref>:<runtime-password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
REVORA_DATABASE_LOGIN_ROLE=revora_runtime
REVORA_DATABASE_RUNTIME_ROLE=revora_app
REVORA_DATABASE_SSLMODE=require
REVORA_DATABASE_POOL_SIZE=2
REVORA_DATABASE_MAX_OVERFLOW=1
REVORA_DATABASE_POOL_TIMEOUT_SECONDS=10
REVORA_MODEL_ARTIFACT_DIR=var/model-artifacts
REVORA_RATE_LIMIT_ENABLED=true
REVORA_AGENT_LLM_API_KEY=<groq-api-key>
REVORA_AGENT_LLM_BASE_URL=https://api.groq.com/openai/v1
REVORA_AGENT_LLM_MODEL=<groq-model-id>
```

Set `REVORA_AGENT_LLM_API_KEY` and `REVORA_AGENT_LLM_MODEL` together, or leave both unset to use the deterministic guided assistant. Do not set `REVORA_MIGRATION_DATABASE_URL` on Render.

Production configuration fails fast at startup if CORS is missing, contains `localhost`, uses plain HTTP, the runtime database URL is missing, JWT verification is unconfigured, or database TLS is disabled. The initial CORS value must be a valid HTTPS origin. A temporary placeholder is safer than weakening validation.

## 3. Vercel frontend

Import the repository in Vercel and set:

| Setting | Value |
|---|---|
| Root Directory | `apps/web` |
| Framework Preset | Next.js |
| Node.js Version | 22 from `apps/web/.nvmrc` |
| Install Command | Default (`npm ci` from the repository root; npm workspaces are supported) |
| Build Command | `npm run build` |
| Output Directory | Default (`.next`) |

Required public environment variables, applied at build time:

```text
NEXT_PUBLIC_API_BASE_URL=https://<render-service>.onrender.com
NEXT_PUBLIC_SUPABASE_URL=https://<project-ref>.supabase.co
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=<supabase-publishable-key>
NEXT_PUBLIC_API_TIMEOUT_MS=180000
```

Redeploy after changing any `NEXT_PUBLIC_*` value. Vercel preview deployments get different origins. Add each one explicitly to the API CORS list or it will be blocked. The public `/demo` route is static and works without the API.

## 4. Migrations

Run migrations only from a trusted machine with `REVORA_MIGRATION_DATABASE_URL`, after reviewing the SQL and with explicit approval:

```bash
cd apps/api
./.venv/Scripts/python.exe -m alembic upgrade head --sql > /dev/null
./.venv/Scripts/python.exe -m alembic current
./.venv/Scripts/python.exe -m alembic upgrade head
```

Applied migrations are immutable. Do not run Alembic as a Render pre-deploy command on the free tier, and do not expose the migration URL to the API service.

## 5. Smoke tests

```bash
curl -fsS https://<render-service>.onrender.com/health
curl -fsS https://<render-service>.onrender.com/version
curl -fsS https://<render-service>.onrender.com/ready
curl -fsS https://<vercel-production-domain>/demo

curl -i -X OPTIONS https://<render-service>.onrender.com/health \
  -H "Origin: https://<vercel-production-domain>" \
  -H "Access-Control-Request-Method: GET"
```

Then sign in, open the dashboard, create a hotel, import or generate the synthetic sample, train a forecast, generate pricing, ask the assistant, create a reservation, and verify a duplicate integration event is rejected. Check Render logs for structured errors without credentials or guest data.

## 6. Rollback

- Render: roll back to the previous successful deploy, then verify `/health` and `/ready`.
- Vercel: promote the previous deployment.
- Database: downgrade only with explicit approval, a verified backup, and awareness that older application code may not understand newer columns. Prefer restoring the database or applying a forward fix.
- Environment change: restore the previous value and redeploy. Never commit secrets.

## 7. Free-tier limitations and operations

- Render free services spin down after inactivity. The first request can take 30 to 60 seconds. The frontend retries safe `GET` requests, shows a retryable error, and keeps `/demo` independent of the API.
- One worker is intentional. Rate limits are process-local and reset on restart. A multi-instance deployment needs a shared store such as Redis.
- The free instance has limited memory. Model training runs inline and can fail under concurrent load. Train one model at a time and expect slower responses.
- The free filesystem is ephemeral. Joblib artifacts are provenance files and are not used to serve forecasts, cancellation risk, or pricing. Model runs, predictions, metrics, provenance, and timestamps persist in PostgreSQL and remain available after a restart. No Supabase Storage bucket is required.
- Supabase connection limits are shared. Keep the runtime pool small and use the Session Pooler on port `5432`, never the transaction pooler on `6543`.
- Groq availability and rate limits are external. If the provider is unavailable, the assistant uses its deterministic fallback and core analytics continue to work.
- `/health` is liveness only. `/ready` checks the database and may return `503` during database maintenance. Render health-checks `/health` to avoid restart loops.

## Troubleshooting

| Symptom | Check |
|---|---|
| Render returns `502` after idle | Free-tier cold start; retry after 30 to 60 seconds. |
| Startup fails with a production configuration error | Set the exact HTTPS CORS origin, runtime database URL, Supabase URL or JWKS, and database TLS. |
| `/ready` returns `503 database_unavailable` | Runtime URL, Session Pooler port, password, SSL mode, and Supabase status. |
| Browser CORS error | Add the exact Vercel origin, scheme and host with no path, then redeploy the API. |
| Vercel build cannot resolve the app | Set Root Directory to `apps/web` and keep the repository root lockfile. |
| Sign-in returns to login | Supabase Site URL and redirect URLs must match the deployed domain. |
| Out-of-memory during training | Train one model at a time. Upgrade memory before adding workers. |
| Artifacts missing after restart | Expected on ephemeral disk. Database predictions and provenance still serve. |

## Verification status

Backend and frontend checks pass locally: Pytest, Ruff check and format, offline Alembic SQL generation, ESLint, TypeScript, and the production Next.js build. The optional PostgreSQL integration tests remain skipped without a local test database.

Deployment verification is limited to the public URLs and documented smoke tests. Forecasting and cancellation metrics come from synthetic data and synthetic tests. Pricing revenue figures are simulations, not realized hotel results. Assistant tests mock the LLM, and no billed provider calls run in CI.
