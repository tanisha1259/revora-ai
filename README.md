# Revora AI

**Predict demand. Optimize pricing. Maximize revenue.**

Revora AI is a multi-tenant B2B SaaS platform for hotel revenue intelligence.

> Current status: **M1.1 database foundation**, **M1.2 authentication**, and **M1.3 organization onboarding** are implemented. Hotel management, data import, analytics, ML, pricing, LangGraph, and billing are not implemented. Do not start M2 without approval.

## What works

- Supabase email/password signup, login, email confirmation, logout, and SSR cookie sessions
- Protected onboarding and dashboard routes with session refresh in `proxy.ts`
- FastAPI JWT verification (HS256 secret or asymmetric JWKS), `GET /me`, and organization APIs
- Organization creation with a Python-generated UUID, first owner membership, and RLS-scoped identity
- Responsive Next.js workspace shell with Overview, Hotels, Analytics, Forecasting, Pricing, and AI Insights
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
```

Use the Supabase **Session Pooler** (`5432`), not the transaction pooler (`6543`), because tenant identity is transaction-scoped. `REVORA_DATABASE_URL` must use `revora_runtime`. `REVORA_MIGRATION_DATABASE_URL` is privileged, used only by Alembic, and must not be set on the deployed API service. Production CORS must list the exact deployed frontend origin; wildcards are rejected.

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

The initial migration expects Supabase `auth.users` and creates the tenancy tables, `revora_app`, `revora_runtime`, RLS policies, helper functions, grants, and the last-owner guard. Set the runtime password manually afterward:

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

- M1.1 migration applied through `670f4036467f`.
- Live two-user tenant-isolation verification passed against the development Supabase project.
- Database rollback, forced RLS, role permissions, and least-privilege runtime access verified.
- Backend: **74 passed, 10 optional integration tests skipped**.
- Frontend: ESLint, TypeScript check, and production build pass.
- Remaining limitation: the two-user live check cannot exercise every synthetic analyst/viewer permutation; the opt-in local integration suite covers the full matrix. Integration tests have also not been run in this environment because no local PostgreSQL test database was configured.

## Not implemented yet

Hotels, CSV ingestion, analytics, forecasting, cancellation, pricing, LangGraph, billing, audit-log UI, ownership transfer, invitations, password reset, and MFA. Do not start M2 without approval.
