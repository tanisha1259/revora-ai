# Revora AI: Development Guide

Setup, configuration, migrations, verification, and testing details for local development.

Related docs: [Architecture](architecture.md), [Deployment](deployment.md), [Roadmap](roadmap.md).

## Prerequisites

Verified local versions: Node.js 22.17.0, npm 10.9.2, Python 3.11.5, Git 2.52.0.

Do not install Docker, Redis, or local PostgreSQL for the current workflow. Development uses the configured Supabase project. Docker and Redis are only needed for future background jobs or multi-instance rate limiting.

## Setup (Windows, Git Bash preferred)

```bash
git clone https://github.com/tanisha1259/revora-ai.git
cd revora-ai

python -m venv apps/api/.venv
./apps/api/.venv/Scripts/python.exe -m pip install --upgrade pip
./apps/api/.venv/Scripts/python.exe -m pip install -r apps/api/requirements-dev.txt
npm install

if [ ! -f apps/api/.env ]; then cp apps/api/.env.example apps/api/.env; fi
if [ ! -f apps/web/.env.local ]; then cp apps/web/.env.example apps/web/.env.local; fi
```

Fill in both environment files manually. Never commit them, print secrets, or place real credentials in `.env.example`.

## Environment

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

Use the Supabase Session Pooler on port `5432`, not the transaction pooler on `6543`, because tenant identity is transaction-scoped. `REVORA_DATABASE_URL` must use `revora_runtime`. `REVORA_MIGRATION_DATABASE_URL` is privileged, used only by Alembic, and must not be set on the deployed API service.

`REVORA_MODEL_ARTIFACT_DIR` must be writable by the API process. Model runs, metrics, provenance, timestamps, and predictions are stored in PostgreSQL and serve requests. Joblib files under the artifact directory are provenance artifacts only.

## Run locally

Use API port `8001`; Windows may reserve `8000` and raise `WinError 10013`. The frontend uses `3000`, or `3001` when occupied.

```bash
# Terminal 1
cd apps/api
./.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8001

# Terminal 2, from the repository root
npm run dev:web
```

| Service | URL |
|---|---|
| Frontend | `http://localhost:3000` or `http://localhost:3001` |
| OpenAPI docs | `http://127.0.0.1:8001/docs` |
| Health and version | `http://127.0.0.1:8001/health`, `/version` |
| Database readiness | `http://127.0.0.1:8001/ready` |

`/health` never touches the database. `/ready` checks connectivity and returns a generic `503` when unavailable. See the [API surface](architecture.md#api-surface) for the full endpoint list.

## Authentication setup

In the Supabase dashboard:

1. Enable the Email provider. Turn on Confirm email if you want verification links.
2. Set Site URL to `http://localhost:3000` or `http://localhost:3001`.
3. Add `http://localhost:3000/auth/callback` and `http://localhost:3001/auth/callback` to Redirect URLs. Add the production callback URL too.
4. Copy the project URL and publishable key into `apps/web/.env.local`.
5. For asymmetric signing keys, the API reads the project JWKS automatically. For legacy HS256 projects, set `REVORA_SUPABASE_JWT_SECRET` in `apps/api/.env`.

Signup sends `emailRedirectTo=/auth/callback?next=/onboarding`. The callback exchanges the PKCE code, then onboarding creates the first organization. Protected routes redirect to `/login`; authenticated users are sent from `/login` and `/signup` to `/dashboard`.

## Migrations

Run from `apps/api`, with explicit approval for shared or cloud databases:

```bash
./.venv/Scripts/python.exe -m alembic upgrade head --sql   # review SQL
./.venv/Scripts/python.exe -m alembic current
./.venv/Scripts/python.exe -m alembic upgrade head          # apply
./.venv/Scripts/python.exe -m alembic downgrade -1          # roll back one
./.venv/Scripts/python.exe -m alembic revision --autogenerate -m "change"
```

Never use `create_all()` for production migrations. Review every generated migration. Applied migrations are immutable. Validate the chain offline before applying:

```bash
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
- Cross-tenant rows are hidden; the backend still validates membership and returns `404` for cross-tenant resources.
- The runtime role is `NOINHERIT`, and pooled connections reset `ROLE` and `app.current_user_id` on checkout.
- The last-owner guard blocks `revora_app` operations that would remove an organization's final owner. Ownership transfer is not implemented.

Known limitation: a compromised runtime credential could spoof `app.current_user_id`. Protect and rotate the credential. RLS is defense in depth, not a substitute for backend authorization.

To verify against the development Supabase project, never run local integration tests against Supabase. Use the non-destructive scripts with two disposable Auth users created in the Supabase dashboard:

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
./.venv/Scripts/python.exe scripts/verify_agent_rls.py
./.venv/Scripts/python.exe scripts/verify_m8_integration_rls.py
```

Each script refuses production and ambiguous targets, requires confirmation, runs in one transaction, checks tenant boundaries and privilege rules, and rolls everything back. Delete the disposable users afterward.

## Data import

Canonical CSV columns: `booking_id`, `booking_date`, `arrival_date`, `departure_date`, `status`, `room_quantity`, `adr`, `market_segment`, `room_type`, `channel`. Statuses are `confirmed`, `checked_in`, `checked_out`, `cancelled`, and `no_show`. Uploads are limited to 5 MB and 50,000 rows, must be UTF-8, and are rejected if columns are missing or unknown. Guest names, emails, and other PII are not collected.

The hotel detail page provides the template, preview, import history, and an explicitly labelled synthetic sample covering roughly two years with seasonality and cancellations. The sample adapts rates and demand to the hotel currency and room capacity. Importing the same file twice for a hotel returns `409`; booking IDs are unique per hotel. Replacing the synthetic sample requires typing `DELETE SYNTHETIC` and deletes only synthetic-sample imports and bookings, never uploaded rows. Inserts and deletes run in bounded batches so hosted statement timeouts are not exceeded.

## Reservation and integration API

Reservations are managed from `/dashboard/reservations`. Owners and admins can create, edit, transition, and cancel; all organization members can read. Completed, cancelled, and no-show reservations are preserved and audited. Manual and integration bookings do not require a CSV import, while ordinary imports never silently overwrite existing bookings.

External systems post versioned events to `POST /integrations/bookings/events` with the header `X-Integration-Key`:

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

Allowed event types are `booking.created`, `booking.updated`, and `booking.cancelled`. Responses return `processed`, `duplicate`, `stale`, or `rejected`. Duplicate event IDs are detected per hotel, older timestamps are ignored, and updates may safely arrive before creates. Events never overwrite `csv_upload` or `synthetic_sample` bookings; those return `rejected` and remain in event history. Event IDs and per-booking writes are serialized with advisory locks plus row locks.

Credentials are hotel-scoped and shown once; only a SHA-256 hash and prefix are stored. They can only ingest bookings for their hotel and cannot read analytics, AI output, account data, or other hotels. Revocation is immediate. Owners and admins manage keys from `/dashboard/integrations`.

Run the local simulator against a development API:

```bash
cd apps/api
REVORA_INTEGRATION_KEY="rvr_..." ./.venv/Scripts/python.exe scripts/simulate_pms.py \
  --hotel-id <hotel-uuid> --base-url http://127.0.0.1:8001
```

Operational rate limits are process-local and configurable: integration `120/min` per credential, assistant `30/min` per user, model training `10/min`, and pricing generation `20/min`. A `429` includes `Retry-After` and `retry_after_seconds`. Multi-instance deployments need a shared store such as Redis.

## Public demo

`/demo` is unauthenticated and fully static. It uses bundled deterministic synthetic fixtures for a hotel overview, revenue KPIs, a precomputed forecast, cancellation risk, pricing recommendations, an example assistant conversation and approval, and local booking creation and cancellation that update simulated KPIs. It never calls the API, database, training jobs, or the LLM, never reads private data, and writes only to browser state.

## Quality checks

```bash
cd apps/api
./.venv/Scripts/python.exe -m ruff check app tests scripts
./.venv/Scripts/python.exe -m ruff format --check app tests scripts
./.venv/Scripts/python.exe -m pytest
./.venv/Scripts/python.exe -m alembic upgrade head --sql > /dev/null
```

Local integration tests require explicit opt-in and a local database:

```bash
REVORA_RUN_DB_INTEGRATION_TESTS=1 \
REVORA_DATABASE_SSLMODE=disable \
REVORA_TEST_DATABASE_URL="postgresql+psycopg://postgres:postgres@127.0.0.1:5432/revora_test" \
./.venv/Scripts/python.exe -m pytest -m integration
```

They create a temporary `auth.users` stub and refuse non-local hosts. Use a local superuser or a role with `BYPASSRLS` because the migration validates the owner of the `SECURITY DEFINER` helpers.

Frontend, from the repository root:

```bash
npm run lint:web && npm run typecheck:web && npm run build:web
```

## Verification status

- The migration chain through `0011_credential_protection` is applied to the development Supabase project and also validates offline with `alembic upgrade head --sql`.
- Live two-user tenant-isolation verification passed against the development Supabase project, including cross-tenant reads and writes, self-elevation denial, and the last-owner guard.
- Backend suite: **250 passed, 19 optional PostgreSQL integration tests skipped**. Ruff check and format pass.
- Frontend: ESLint and TypeScript checks pass; the production Next.js build succeeds.
- The optional integration suite has not been run in this environment because no local PostgreSQL test database is configured. It never targets Supabase.
- Forecasting, cancellation, and pricing evidence comes from deterministic synthetic data and synthetic tests. Assistant tests mock the LLM, and no billed provider calls run in CI.
