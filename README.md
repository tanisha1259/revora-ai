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
- LangGraph revenue assistant with allowlisted read-only tools, evidence-backed answers, provider-optional guided fallback, durable conversations, and owner/admin approval for pricing generation. Approval resume reconstructs durable state from the database rather than relying on in-process LangGraph checkpoints.
- Versioned model runs with stored provenance, feature schema, metrics, predictions, and joblib artifacts under a configurable directory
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

# Optional OpenAI-compatible adapter for the revenue assistant. Without these,
# the assistant runs deterministic guided analysis and labels itself as such.
# REVORA_AGENT_LLM_API_KEY=<provider-api-key>
# REVORA_AGENT_LLM_BASE_URL=https://api.groq.com/openai/v1
# REVORA_AGENT_LLM_MODEL=<provider-model-id>
# REVORA_AGENT_LLM_TIMEOUT_SECONDS=20
# REVORA_AGENT_LLM_MAX_TOKENS=700
```

Use the Supabase **Session Pooler** (`5432`), not the transaction pooler (`6543`), because tenant identity is transaction-scoped. `REVORA_DATABASE_URL` must use `revora_runtime`. `REVORA_MIGRATION_DATABASE_URL` is privileged, used only by Alembic, and must not be set on the deployed API service. Production CORS must list the exact deployed frontend origin; wildcards are rejected. `REVORA_MODEL_ARTIFACT_DIR` must be writable by the API process and should use persistent storage in deployment; the database stores the metadata and predictions, while the joblib file is a versioned artifact.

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

The initial migration expects Supabase `auth.users` and creates the tenancy tables, `revora_app`, `revora_runtime`, RLS policies, helper functions, grants, and the last-owner guard. Revision `0003_hotels_bookings` adds hotels, booking imports, and bookings with forced RLS, column-level grants, and consistency policies. Revision `0004_synthetic_reset` adds the synthetic-replacement guard, `0005_forecasting_cancellations` adds the append-only demand and cancellation model-run tables with forced RLS, `0006_pricing_recommendations` adds pricing configuration and versioned recommendation runs with forced RLS, and `0007_agentic_intelligence` adds agent conversations, runs, messages, durable workflow state and approvals with forced RLS, column-scoped grants, and the pricing common-scenario column. Validate the chain offline before applying:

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
- `0004_synthetic_reset`, `0005_forecasting_cancellations`, `0006_pricing_recommendations`, and `0007_agentic_intelligence` are written and offline-validated; apply them with explicit approval before using synthetic replacement, the model-run tables, pricing, or the assistant.
- Live two-user tenant-isolation verification passed against the development Supabase project.
- Database rollback, forced RLS, role permissions, and least-privilege runtime access verified for M1.
- Backend: **184 passed, 10 optional integration tests skipped**; Ruff check pass.
- Frontend: ESLint, TypeScript check, and production build pass.
- Forecasting, cancellation, and pricing metrics and simulations come from deterministic synthetic data and synthetic tests; they are evaluation evidence, not claims about live hotel accuracy or realized uplift. Assistant tests mock the LLM; no billed provider calls run in CI.
- Remaining limitation: the two-user live check cannot exercise every synthetic analyst/viewer permutation; the opt-in local integration suite covers the full matrix. Integration tests have also not been run in this environment because no local PostgreSQL test database was configured. The hotel/booking cross-tenant RLS spot check below has not been executed in this environment.

## Data import

Canonical CSV columns: `booking_id`, `booking_date`, `arrival_date`, `departure_date`, `status`, `room_quantity`, `adr`, `market_segment`, `room_type`, `channel`. Statuses are `confirmed`, `checked_in`, `checked_out`, `cancelled`, and `no_show`. Uploads are limited to 5 MB and 50,000 rows, must be UTF-8, and are rejected if columns are missing or unknown. Guest names, emails, and other PII are not collected.

The hotel detail page provides the template, preview, import, import history, and an explicitly labelled synthetic sample covering roughly two years with seasonality and cancellations. The sample adapts rates and demand to the hotel currency and room capacity; INR uses plausible mid-market room rates. Importing the same file twice for a hotel returns `409`; booking IDs are unique per hotel. Replacing the synthetic sample requires typing `DELETE SYNTHETIC` and deletes only synthetic-sample imports and bookings, never uploaded rows. Inserts and deletes run in bounded batches so hosted statement timeouts are not exceeded; failures log a sanitized operation stage and SQLSTATE.

## Not implemented yet

Room types, pricing policies, automatic rate pushing, billing, audit-log UI, ownership transfer, invitations, password reset, and MFA. Pricing recommendations are advisory simulations, not automatic rate pushes; elasticity is an explicit assumption, not a learned causal fact. Forecast and cancellation models are trained on realized history, not external market signals, and the LLM never invents metrics. The assistant proposes a pricing run; it never modifies external prices and only executes after owner/admin approval. Do not start the next milestone without approval.
