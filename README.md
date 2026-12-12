# Revora AI

**Predict demand. Optimize pricing. Maximize revenue.**

Revora AI is a multi-tenant B2B SaaS platform for hotel revenue intelligence.

> Current status: **M1.1 database foundation**, **M1.2 authentication**, **M1.3 organization onboarding**, **M2 hotels**, **M3 CSV ingestion**, the deterministic **M4 analytics slice**, **demand forecasting**, **cancellation prediction**, **constrained pricing optimization**, and the **M7 agentic revenue assistant** are implemented. Billing is not implemented. Do not start the next milestone without approval.

## What works

- Supabase email/password signup, login, email confirmation, logout, and SSR cookie sessions
- Protected onboarding and dashboard routes with session refresh in `proxy.ts`
- FastAPI JWT verification (HS256 secret or asymmetric JWKS), `GET /me`, and organization APIs
- Organization creation with a Python-generated UUID, first owner membership, and RLS-scoped identity
- Hotel CRUD with timezone, currency, room capacity, active state, and role-based management
- Canonical CSV preview and atomic import with file and booking deduplication, import history, and a labelled synthetic sample
- Realized and booked occupancy, ADR, RevPAR, room revenue, cancellation rate, volume, lead time, and length of stay
- Filterable Analytics page with daily and monthly trends plus market-segment and channel breakdowns
- LightGBM demand forecasting with a seasonal-naive baseline, leakage-safe features, chronological backtests, recursive 7/14/30/90-day forecasts, validation-derived intervals, and realized-versus-predicted charts
- LightGBM cancellation scoring with a logistic-regression baseline, booking-time-only features, chronological precision/recall/F1/ROC-AUC/PR-AUC/calibration, risk bands, and evidence factors for future confirmed bookings
- Deterministic, capacity-constrained pricing recommendations with configurable floors, ceilings, maximum daily change, elasticity assumptions, three strategies, elasticity sensitivity, common-scenario strategy comparison, and per-day simulated revenue explanations
- Reservation management with search, date and status filters, manual create, edit, valid status transitions, cancellation, detail views, and append-only audit history; cancelled stays are preserved
- Versioned `booking.created` / `booking.updated` / `booking.cancelled` integration events with idempotency, duplicate detection, stale/out-of-order handling, advisory and row locks, and structured outcomes
- Hotel-scoped, hashed integration credentials shown once, limited to booking ingestion, with revocation and last-used tracking
- Data freshness indicators comparing the latest booking change with stored forecast, cancellation, and pricing runs
- Operational rate limits for integration ingestion, the assistant, model training, and pricing generation with structured `429` guidance
- Public `/demo` with bundled deterministic synthetic fixtures, interactive local booking changes, and no database, private data, training, or LLM calls
- LangGraph revenue assistant with allowlisted read-only tools, evidence-backed answers, provider-optional guided fallback, durable conversations, and owner/admin approval for pricing generation. Approval resume reconstructs durable state from the database rather than relying on in-process LangGraph checkpoints.
- Versioned model runs with stored provenance, feature schema, metrics, and predictions in PostgreSQL; joblib files under a configurable directory are provenance artifacts only
- Fail-fast production configuration, a Render Blueprint, a Vercel-ready Next.js build, and documented deployment, migration, smoke-test, and rollback steps
- Responsive Next.js workspace shell with functional Hotels, Analytics, Forecasting, Cancellation Risk, Pricing, and AI Insights modules
- FastAPI backend with `GET /health`, `GET /version`, and `GET /ready`
- SQLAlchemy 2.x + Psycopg 3 with lazy engines and request-scoped sessions
- PostgreSQL RLS, least-privilege roles, and transaction-scoped tenant identity
- Structured JSON errors with request IDs and explicit CORS origins
- Pytest unit tests, prepared local-only PostgreSQL integration tests, and CI

See [`docs/architecture.md`](docs/architecture.md), [`docs/roadmap.md`](docs/roadmap.md), and [`AGENTS.md`](AGENTS.md).

## Prerequisites

Verified versions: Node.js 22.17.0, npm 10.9.2, Python 3.11.5, Git 2.52.0.

Do not install Docker, Redis, or local PostgreSQL for this milestone. The current milestones use the existing Supabase project.

## Setup (Windows, Git Bash preferred)

```bash
cd "/c/Users/USER/OneDrive/Desktop/TANISHA_PRAKASH/RevPilot-AI"

python -m venv apps/api/.venv
./apps/api/.venv/Scripts/python.exe -m pip install --upgrade pip
./apps/api/.venv/Scripts/python.exe -m pip install -r apps/api/requirements-dev.txt
npm install

if [ ! -f apps/api/.env ]; then cp apps/api/.env.example apps/api/.env; fi
if [ ! -f apps/web/.env.local ]; then cp apps/web/.env.example apps/web/.env.local; fi
```

Fill in the `.env` files manually. Never commit them, print secrets, or add real credentials to `.env.example`.

## Run locally

Use API port **8001**; Windows may reserve 8000 (`WinError 10013`). The frontend uses 3000, or 3001 when occupied.

```bash
# Terminal 1
cd apps/api
./.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8001

# Terminal 2, from the repository root
npm run dev:web
```

| Service | URL |
|---|---|
| Frontend | http://localhost:3000 or http://localhost:3001 |
| Health / version | http://127.0.0.1:8001/health, `/version` |
| Database readiness | http://127.0.0.1:8001/ready |
| Current user | http://127.0.0.1:8001/me (Bearer token) |
| Organizations | http://127.0.0.1:8001/organizations (Bearer token) |
| Hotels | http://127.0.0.1:8001/hotels?organization_id=... (Bearer token) |
| Booking template | http://127.0.0.1:8001/bookings/template.csv |
| Analytics | http://127.0.0.1:8001/analytics?hotel_id=...&start_date=...&end_date=... (Bearer token) |
| Forecast | http://127.0.0.1:8001/hotels/{id}/forecast?horizon_days=30 (Bearer token) |
| Cancellation risk | http://127.0.0.1:8001/hotels/{id}/cancellation?risk_level=high (Bearer token) |
| Pricing | http://127.0.0.1:8001/hotels/{id}/pricing?horizon_days=30 (Bearer token) |
| Agent status | http://127.0.0.1:8001/hotels/{id}/agent/status (Bearer token) |
| Agent conversations | http://127.0.0.1:8001/hotels/{id}/agent/conversations (Bearer token) |
| Agent query | `POST` http://127.0.0.1:8001/hotels/{id}/agent/query (Bearer token) |
| Agent approvals | http://127.0.0.1:8001/hotels/{id}/agent/approvals (Bearer token) |
| OpenAPI docs | http://127.0.0.1:8001/docs |

`/health` never touches the database. `/ready` checks connectivity and returns a generic `503` when unavailable.

## Configuration

`apps/web/.env.local`:

```text
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8001
NEXT_PUBLIC_SUPABASE_URL=https://<project-ref>.supabase.co
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=<supabase-publishable-key>
```

`apps/api/.env`:

```text
REVORA_ENVIRONMENT=development
REVORA_LOG_LEVEL=INFO
REVORA_CORS_ORIGINS=["http://localhost:3000","http://localhost:3001"]

REVORA_SUPABASE_URL=https://<project-ref>.supabase.co
REVORA_SUPABASE_JWT_AUDIENCE=authenticated
REVORA_SUPABASE_JWT_ISSUER=https://<project-ref>.supabase.co/auth/v1
# Optional: override the derived JWKS URL. Recommended for asymmetric signing keys.
# REVORA_SUPABASE_JWKS_URL=https://<project-ref>.supabase.co/auth/v1/.well-known/jwks.json
# Legacy HS256 projects only. Keep this server-side and never commit it.
# REVORA_SUPABASE_JWT_SECRET=<legacy-jwt-secret>

REVORA_DATABASE_URL=postgresql+psycopg://revora_runtime.<project-ref>:<runtime-password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
REVORA_DATABASE_LOGIN_ROLE=revora_runtime
REVORA_DATABASE_RUNTIME_ROLE=revora_app
REVORA_MIGRATION_DATABASE_URL=postgresql+psycopg://postgres.<project-ref>:<migration-password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require

# Optional: directory for app-generated model artifacts (default var/model-artifacts)
# REVORA_MODEL_ARTIFACT_DIR=var/model-artifacts

# Operational rate limits (not subscription entitlements). Defaults shown.
REVORA_RATE_LIMIT_ENABLED=true
REVORA_INTEGRATION_RATE_LIMIT_PER_MINUTE=120
REVORA_AGENT_RATE_LIMIT_PER_MINUTE=30
REVORA_MODEL_RATE_LIMIT_PER_MINUTE=10
REVORA_PRICING_RATE_LIMIT_PER_MINUTE=20

# Optional OpenAI-compatible adapter for the revenue assistant. Without these,
# the assistant runs deterministic guided analysis and labels itself as such.
# REVORA_AGENT_LLM_API_KEY=<provider-api-key>
# REVORA_AGENT_LLM_BASE_URL=https://api.groq.com/openai/v1
# REVORA_AGENT_LLM_MODEL=<provider-model-id>
# REVORA_AGENT_LLM_TIMEOUT_SECONDS=20
# REVORA_AGENT_LLM_MAX_TOKENS=700
```

Use the Supabase **Session Pooler** (`5432`), not the transaction pooler (`6543`), because tenant identity is transaction-scoped. `REVORA_DATABASE_URL` must use `revora_runtime`. `REVORA_MIGRATION_DATABASE_URL` is privileged, used only by Alembic, and must not be set on the deployed API service. Production CORS must list the exact deployed frontend origin; wildcards are rejected. `REVORA_MODEL_ARTIFACT_DIR` must be writable by the API process; the database stores model runs, metrics, provenance, timestamps, and predictions, and those are what serve requests. Joblib files are provenance artifacts only, so a persistent disk is not required and files may disappear after a free-tier restart.

## Authentication setup

In the Supabase dashboard:

1. Enable the Email provider. Turn on **Confirm email** if you want verification links.
2. Set **Site URL** to `http://localhost:3000` (or `3001`) for local development.
3. Add `http://localhost:3000/auth/callback` and `http://localhost:3001/auth/callback` to **Redirect URLs**. Add the production callback URL too.
4. Copy the project URL and publishable key into `apps/web/.env.local`.
5. For asymmetric signing keys, the API reads the project JWKS automatically. For legacy HS256 projects, set `REVORA_SUPABASE_JWT_SECRET` in `apps/api/.env`.

Signup sends `emailRedirectTo=/auth/callback?next=/onboarding`. The callback exchanges the PKCE code, then onboarding creates the first organization. Protected routes redirect to `/login`; authenticated users are sent from `/login` and `/signup` to `/dashboard`.

The API rejects missing, expired, malformed, wrong-audience, wrong-issuer, and unsupported-algorithm tokens. It uses the verified `sub` as the profile and tenant identity and never reads user or organization IDs from request bodies.

## Migrations

Run from `apps/api`, only with explicit approval for cloud databases:

```bash
./.venv/Scripts/python.exe -m alembic upgrade head --sql   # review SQL
./.venv/Scripts/python.exe -m alembic upgrade head          # apply
./.venv/Scripts/python.exe -m alembic downgrade -1          # roll back one
./.venv/Scripts/python.exe -m alembic revision --autogenerate -m "change"
```

Never use `create_all()` for production migrations. Review every generated migration.

The initial migration expects Supabase `auth.users` and creates the tenancy tables, `revora_app`, `revora_runtime`, RLS policies, helper functions, grants, and the last-owner guard. Revision `0003_hotels_bookings` adds hotels, booking imports, and bookings with forced RLS, column-level grants, and consistency policies. Revision `0004_synthetic_reset` adds the synthetic-replacement guard, `0005_forecasting_cancellations` adds the append-only demand and cancellation model-run tables with forced RLS, `0006_pricing_recommendations` adds pricing configuration and versioned recommendation runs with forced RLS, `0007_agentic_intelligence` adds agent conversations, runs, messages, durable workflow state and approvals with forced RLS, column-scoped grants, and the pricing common-scenario column, `0010_reservation_integration` adds nullable-import manual/integration bookings, append-only audit history, hashed hotel credentials, inbound event history, freshness helpers, and their RLS policies, and `0011_credential_protection` restores scoped own-row credential visibility and guards credential rows against self-revocation, self-unrevocation, and protected-field mutation. Applied migrations are immutable. Validate the chain offline before applying:

```bash
cd apps/api
./.venv/Scripts/python.exe -m alembic upgrade head --sql > /dev/null
```

The runtime password must be set manually after the initial migration:

```sql
ALTER ROLE revora_runtime WITH PASSWORD '<strong-password>';
```

Downgrade leaves cluster-level roles in place and does not touch Supabase-managed schemas.

## Tenant isolation

- Runtime requests log in as `revora_runtime`, which has no direct table privileges.
- Each authenticated transaction runs `SET LOCAL ROLE revora_app` and sets `app.current_user_id` with `set_config(..., true)`.
- RLS helper functions live in the `app` schema, are `SECURITY DEFINER`, schema-qualified, and use a fixed `search_path`.
- Cross-tenant rows are hidden; the backend must still validate membership and return `404` for cross-tenant resources.
- The runtime role is `NOINHERIT`, and pooled connections reset `ROLE` and `app.current_user_id` on checkout.
- The last-owner guard blocks `revora_app` operations that would remove an organization's final owner (`23514`). Privileged roles and `auth.users` cascades can still leave an organization ownerless; ownership transfer is not implemented yet.
- Role grants use column-level privileges. The bootstrap flow generates the organization UUID in Python, inserts without `RETURNING`, creates the owner membership, then reads the organization.

Known limitation: a compromised runtime credential could spoof `app.current_user_id`. Protect and rotate the credential; RLS is defense in depth, not a substitute for backend authorization.

Minimal non-destructive cross-tenant spot check for the hotel tables (replace the IDs; run as a role that can `SET ROLE revora_app`, or use the temporary grant in `scripts/verify_tenant_isolation.py`):

```sql
BEGIN;
SET LOCAL ROLE revora_app;
SELECT set_config('app.current_user_id', '<user-a-uuid>', true);
SELECT count(*) FROM public.hotels WHERE id = '<hotel-b-uuid>';   -- expect 0
SELECT count(*) FROM public.bookings WHERE hotel_id = '<hotel-b-uuid>'; -- expect 0
DELETE FROM public.bookings WHERE hotel_id = '<hotel-b-uuid>';    -- expect 0 rows
ROLLBACK;
```

## Verify against the development Supabase project

Never run the local integration tests against Supabase. Use the non-destructive script with two disposable Auth users created in **Authentication → Users** (enable **Auto Confirm User**):

```bash
cd apps/api
export REVORA_VERIFY_DATABASE_URL="postgresql+psycopg://postgres.<project-ref>:<migration-password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require"
export REVORA_VERIFY_RUNTIME_URL="postgresql+psycopg://revora_runtime.<project-ref>:<runtime-password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require"
export REVORA_VERIFY_ENVIRONMENT="development"
export REVORA_VERIFY_PROJECT_REF="<project-ref>"
export REVORA_VERIFY_CONFIRM="1"
export REVORA_VERIFY_AUTH_USER_A="<disposable-user-a-uuid>"
export REVORA_VERIFY_AUTH_USER_B="<disposable-user-b-uuid>"

./.venv/Scripts/python.exe scripts/verify_tenant_isolation.py
```

The script refuses production and ambiguous targets, requires confirmation, validates that both users exist, are distinct, and have no application rows, runs in one transaction, and rolls everything back. It checks the bootstrap flow, cross-tenant reads and writes, self-elevation, admin rules, owner self-demotion, the last-owner guard, and runtime least privilege. It prints the stage and SQLSTATE on failure without query text or credentials. Delete the disposable users afterward.

For the agent tables and the nonrecursive 0008 policies, run the agent-specific check with the same disposable users and environment variables:

```bash
./.venv/Scripts/python.exe scripts/verify_agent_rls.py
```

It seeds temporary agent rows in one transaction, confirms creator visibility, owner/admin approval access without conversation access, denial for analysts, and rolls everything back. It never runs migrations and never touches existing hotels or bookings.

For the reservation and integration tables, run the M8 check with the same disposable users and environment variables after `0011` is applied:

```bash
./.venv/Scripts/python.exe scripts/verify_m8_integration_rls.py
```

It seeds two tenants, hotels, a CSV import, reservations, and hashed credentials in one transaction. It verifies credential hotel scoping, cross-tenant denial, reservation and event inserts, duplicate-event protection, self-revocation and protected-field mutation denial, legitimate `last_used_at` tracking, owner/admin revocation, revoked-credential denial, and rollback. It never runs migrations, never commits, and leaves no rows behind.

## Production deployment (Render + Vercel)

**Status:** deployment-ready, not actually deployed from this repository. The API blueprint is in `render.yaml`; the Vercel project is configured in the dashboard because the Next.js app is an npm workspace. No cloud account, migration, or secret was changed during M9.

### Deployment order

1. Confirm migrations through `0011_credential_protection` are applied and the runtime role password is set.
2. Create the Render web service from `render.yaml` with production environment variables.
3. Create the Vercel project from `apps/web` and set the public environment variables.
4. Put the exact Vercel production origin into the API's `REVORA_CORS_ORIGINS` and redeploy the API.
5. Put the production site URL and callback URL into Supabase Authentication.
6. Run the smoke tests below. Do not run migrations from Render.

### 1. Supabase Authentication

In **Authentication → URL Configuration**:

- **Site URL:** `https://<vercel-production-domain>`
- **Redirect URLs:** `https://<vercel-production-domain>/auth/callback`
- Add `http://localhost:3000/auth/callback` and `http://localhost:3001/auth/callback` for local development.
- Add each Vercel preview callback only if preview deployments need to work; preview origins must also be added explicitly to CORS.

The frontend uses only the Supabase URL and publishable key. Never add the service-role key to Vercel or to browser code.

### 2. Render API

Use **New → Blueprint**, select this repository, and keep `render.yaml` at the repository root.

| Setting | Value |
|---|---|
| Root Directory | `apps/api` |
| Runtime | Python 3.11 (from `PYTHON_VERSION` / `.python-version`) |
| Build Command | `pip install --upgrade pip && pip install -r requirements.txt` |
| Start Command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --proxy-headers --forwarded-allow-ips=*` |
| Health Check Path | `/health` (liveness; do not use `/ready`) |
| Plan | Free |
| Workers | **1** |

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

Set `REVORA_AGENT_LLM_API_KEY` and `REVORA_AGENT_LLM_MODEL` together, or leave both unset to use the deterministic guided assistant. Do **not** set `REVORA_MIGRATION_DATABASE_URL` on Render.

Production configuration fails fast at startup if CORS is missing, contains `localhost`, uses plain HTTP, the runtime database URL is missing, JWT verification is unconfigured, or database TLS is disabled. The initial CORS value must be a valid HTTPS origin; a temporary placeholder is safer than weakening validation.

### 3. Vercel frontend

Import the repository in Vercel and set:

| Setting | Value |
|---|---|
| Root Directory | `apps/web` |
| Framework Preset | Next.js |
| Node.js Version | 22 (from `apps/web/.nvmrc`) |
| Install Command | Default (`npm ci` from the repository root; npm workspaces are supported) |
| Build Command | `npm run build` |
| Output Directory | Default (`.next`) |

Required public environment variables (build-time):

```text
NEXT_PUBLIC_API_BASE_URL=https://<render-service>.onrender.com
NEXT_PUBLIC_SUPABASE_URL=https://<project-ref>.supabase.co
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=<supabase-publishable-key>
NEXT_PUBLIC_API_TIMEOUT_MS=180000
```

Redeploy after changing any `NEXT_PUBLIC_*` value. Vercel preview deployments get different origins; add each one explicitly to the API CORS list or they will be blocked. The public `/demo` route is static and works without the API.

### 4. Migrations

Run migrations only from a trusted machine with `REVORA_MIGRATION_DATABASE_URL`, after reviewing the SQL and with explicit approval:

```bash
cd apps/api
./.venv/Scripts/python.exe -m alembic upgrade head --sql > /dev/null
./.venv/Scripts/python.exe -m alembic current
./.venv/Scripts/python.exe -m alembic upgrade head
```

Applied migrations are immutable. Do not run Alembic as a Render pre-deploy command on the free tier, and do not expose the migration URL to the API service.

### 5. Smoke tests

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

### 6. Rollback

- **Render:** roll back to the previous successful deploy, then verify `/health` and `/ready`.
- **Vercel:** promote the previous deployment.
- **Database:** downgrade only with explicit approval, a verified backup, and awareness that older application code may not understand newer columns. Prefer restoring the database or applying a forward fix.
- **Env change:** restore the previous value and redeploy; do not commit secrets.

### 7. Free-tier limitations and operations

- Render free services spin down after inactivity; the first request can take 30–60 seconds. The frontend retries safe `GET` requests, shows a retryable error, and keeps `/demo` independent of the API.
- One worker is intentional. Rate limits are process-local and reset on restart; a multi-instance deployment needs a shared store such as Redis.
- The free instance has limited memory. Model training runs inline and can fail under concurrent load; train one model at a time and expect slower responses.
- The free filesystem is ephemeral. Joblib artifacts are provenance files and are not used to serve forecasts, cancellation risk, or pricing. Model runs, predictions, metrics, provenance, and timestamps are persisted in PostgreSQL and remain available after a restart. No Supabase Storage bucket is required.
- Supabase connection limits are shared. Keep the runtime pool small and use the Session Pooler on port `5432`, never the transaction pooler on `6543`.
- Groq availability and rate limits are external. If the provider is unavailable, the assistant uses its deterministic fallback and core analytics continue to work.
- `/health` is liveness only. `/ready` checks the database and may return `503` during database maintenance; Render should health-check `/health` to avoid restart loops.

### Troubleshooting

| Symptom | Check |
|---|---|
| Render returns `502` after idle | Free-tier cold start; retry after 30–60 seconds. |
| Startup fails with a production configuration error | Set the exact HTTPS CORS origin, runtime database URL, Supabase URL/JWKS, and database TLS. |
| `/ready` returns `503 database_unavailable` | Runtime URL, Session Pooler port, password, SSL mode, and Supabase status. |
| Browser CORS error | Add the exact Vercel origin (scheme + host, no path) and redeploy the API. |
| Vercel build cannot resolve the app | Set Root Directory to `apps/web`; keep the repository root lockfile. |
| Sign-in returns to login | Supabase Site URL and redirect URLs must match the deployed domain. |
| Out-of-memory during training | Train one model at a time; upgrade memory before adding workers. |
| Artifacts missing after restart | Expected on ephemeral disk; database predictions and provenance still serve. |

## Quality checks

```bash
cd apps/api
./.venv/Scripts/python.exe -m ruff check app tests scripts
./.venv/Scripts/python.exe -m ruff format --check app tests scripts
./.venv/Scripts/python.exe -m pytest
./.venv/Scripts/python.exe -m alembic upgrade head --sql > /dev/null
```

Local integration tests require an explicit opt-in and a local database:

```bash
REVORA_RUN_DB_INTEGRATION_TESTS=1 \
REVORA_DATABASE_SSLMODE=disable \
REVORA_TEST_DATABASE_URL="postgresql+psycopg://postgres:postgres@127.0.0.1:5432/revora_test" \
./.venv/Scripts/python.exe -m pytest -m integration
```

They create a temporary `auth.users` stub and refuse non-local hosts. Use a local superuser (or a role with `BYPASSRLS`) because the migration validates the owner of the `SECURITY DEFINER` helpers.

Frontend, from the repository root:

```bash
npm run lint:web && npm run typecheck:web && npm run build:web
```

## Verification status

- Tenancy and hotel/booking migrations applied through `0003_hotels_bookings`; live hotel creation, synthetic import, duplicate rejection, analytics, and overview verification succeeded.
- The migration chain through `0011_credential_protection` is applied to the development Supabase project after explicit approval. The chain is also validated offline with `alembic upgrade head --sql`.
- Live two-user tenant-isolation verification passed against the development Supabase project.
- Database rollback, forced RLS, role permissions, and least-privilege runtime access verified for M1.
- Backend: **250 passed, 19 optional integration tests skipped**; Ruff check and format pass; offline Alembic SQL generation succeeds.
- Frontend: ESLint, TypeScript check, and production build pass.
- M9 adds regression tests for production configuration: missing runtime database URL, missing JWT verification, missing/HTTP/local/wildcard/path CORS origins, disabled TLS, non-HTTPS Supabase, and non-HTTPS LLM endpoints are rejected; a valid explicit HTTPS origin is accepted.
- Deployment readiness is verified locally only. `render.yaml`, Vercel, and Supabase production settings have not been applied, and no cloud migration was run in M9.
- Forecasting, cancellation, and pricing metrics and simulations come from deterministic synthetic data and synthetic tests; they are evaluation evidence, not claims about live hotel accuracy or realized uplift. Assistant tests mock the LLM; no billed provider calls run in CI.
- Remaining limitation: the two-user live check cannot exercise every synthetic analyst/viewer permutation; the opt-in local integration suite covers the full matrix. Integration tests have also not been run in this environment because no local PostgreSQL test database was configured. The hotel/booking cross-tenant RLS spot check below has not been executed in this environment.

## Data import

Canonical CSV columns: `booking_id`, `booking_date`, `arrival_date`, `departure_date`, `status`, `room_quantity`, `adr`, `market_segment`, `room_type`, `channel`. Statuses are `confirmed`, `checked_in`, `checked_out`, `cancelled`, and `no_show`. Uploads are limited to 5 MB and 50,000 rows, must be UTF-8, and are rejected if columns are missing or unknown. Guest names, emails, and other PII are not collected.

The hotel detail page provides the template, preview, import, import history, and an explicitly labelled synthetic sample covering roughly two years with seasonality and cancellations. The sample adapts rates and demand to the hotel currency and room capacity; INR uses plausible mid-market room rates. Importing the same file twice for a hotel returns `409`; booking IDs are unique per hotel. Replacing the synthetic sample requires typing `DELETE SYNTHETIC` and deletes only synthetic-sample imports and bookings, never uploaded rows. Inserts and deletes run in bounded batches so hosted statement timeouts are not exceeded; failures log a sanitized operation stage and SQLSTATE.

## Reservation management and integration API

Reservations are managed from `/dashboard/reservations`. Owners and admins can create, edit, transition, and cancel; all organization members can read. Completed, cancelled, and no-show reservations are preserved and audited; terminal statuses cannot be edited or cancelled again. Manual and integration bookings do not require a CSV import, while ordinary imports never silently overwrite existing bookings.

External systems post versioned events to `POST /integrations/bookings/events` with the header `X-Integration-Key`. The schema requires `event_id`, `event_type` (`booking.created`, `booking.updated`, or `booking.cancelled`), `event_timestamp`, `source`, `external_booking_id`, `booking_date`, `arrival_date`, `departure_date`, `status`, `room_quantity`, `adr`, `market_segment`, `room_type`, and `channel`, for example:

```json
{
  "event_id": "evt-0001",
  "event_type": "booking.updated",
  "event_timestamp": "2026-06-10T12:00:00Z",
  "source": "PMS",
  "external_booking_id": "B-1001",
  "booking_date": "2026-06-01",
  "arrival_date": "2026-06-10",
  "departure_date": "2026-06-12",
  "status": "confirmed",
  "room_quantity": 2,
  "adr": "175.00",
  "market_segment": "Leisure",
  "room_type": "Deluxe",
  "channel": "Direct"
}
```

Responses return `processed`, `duplicate`, `stale`, or `rejected`. Duplicate event IDs are detected per hotel, older timestamps are ignored, and updates may safely arrive before creates. Events never overwrite `csv_upload` or `synthetic_sample` bookings; those return `rejected` and remain in event history. Event IDs and per-booking writes are serialized with advisory locks plus row locks, and the unique constraint on `(hotel_id, event_id)` closes the concurrent retry race.

Credentials are hotel-scoped and shown once; only a SHA-256 hash and prefix are stored. They can only ingest bookings for their hotel and cannot read analytics, AI output, account data, or other hotels. Revocation is immediate. Owners and admins manage keys from `/dashboard/integrations`; other members can view status.

Run the local simulator against a development API:

```bash
cd apps/api
REVORA_INTEGRATION_KEY="rvr_..." ./.venv/Scripts/python.exe scripts/simulate_pms.py \
  --hotel-id <hotel-uuid> --base-url http://127.0.0.1:8001
```

Operational rate limits are process-local and configurable: integration `120/min` per credential, assistant `30/min` per user, model training `10/min`, and pricing generation `20/min`. A `429` includes `Retry-After` and `retry_after_seconds`. Multi-instance deployments must add a shared store such as Redis.

## Public demo

`/demo` is unauthenticated and fully static. It uses bundled deterministic synthetic fixtures for a hotel overview, revenue KPIs, a precomputed forecast, cancellation risk, pricing recommendations, an example assistant conversation and approval, and local booking creation/cancellation that updates the displayed simulated KPIs. It never calls the API, database, training jobs, or the LLM, never reads private data, and writes only to browser state.

## Not implemented yet

Room types, pricing policies, automatic rate pushing, billing, ownership transfer, invitations, password reset, and MFA. Pricing recommendations are advisory simulations, not automatic rate pushes; elasticity is an explicit assumption, not a learned causal fact. Forecast and cancellation models are trained on realized history, not external market signals, and the LLM never invents metrics. The assistant proposes a pricing run; it never modifies external prices and only executes after owner/admin approval. Do not start the next milestone without approval.
