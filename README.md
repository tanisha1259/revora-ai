# Revora AI

**Predict demand. Optimize pricing. Maximize revenue.**

Revora AI is a multi-tenant B2B SaaS platform for hotel revenue intelligence. It combines booking-data ingestion, deterministic revenue metrics, demand forecasting, cancellation risk, constrained pricing recommendations, simulations, and human-approved agentic workflows.

> Current status: **M1.1 — Database foundation and Supabase integration**. Registration, login, hotel management, ML, pricing, LangGraph, billing, and advanced dashboards are intentionally not implemented yet.

## What works

- Professional, responsive Revora AI landing page
- Next.js App Router frontend with TypeScript, Tailwind CSS, and ESLint
- FastAPI backend with environment-based configuration
- `GET /health` and `GET /version`
- `GET /ready` database readiness check, independent from `/health`
- SQLAlchemy 2.x and Psycopg 3 runtime connection management
- Lazy database engine creation and request-scoped sessions
- Alembic migration for `profiles`, `organizations`, and `organization_memberships`
- PostgreSQL RLS, least-privilege runtime role, and transaction-scoped user identity
- Development CORS for `http://localhost:3000` and `http://localhost:3001`
- Structured JSON errors with request IDs
- Basic request logging
- Live frontend-to-backend connectivity indicator
- Pytest tests for configuration, sessions, readiness, migrations, CORS, health, version, and structured errors
- Prepared PostgreSQL integration tests for constraints and tenant isolation
- GitHub Actions CI for frontend lint/typecheck/build and backend tests
- Git Bash setup and run instructions for Windows, with optional PowerShell helpers

## Architecture at a glance

```text
Browser
  │
  ▼
Next.js web app (Vercel)
  │  REST + JSON
  ▼
FastAPI API (Render)
  │
  ├── PostgreSQL + RLS (Supabase, M1.1)
  ├── Auth + Storage (Supabase, future)
  ├── Optional worker + Redis (future)
  └── Optional LLM provider (future)
```

This is a **modular monolith**. One backend deployment keeps the MVP simple while preserving clear module boundaries. Microservices, Kubernetes, Kafka, and other advanced infrastructure are deliberately excluded.

See:

- [`docs/architecture.md`](docs/architecture.md) — approved architecture and data rules
- [`docs/roadmap.md`](docs/roadmap.md) — 30-day milestone plan
- [`AGENTS.md`](AGENTS.md) — coding, security, testing, and workflow rules

## Repository structure

```text
.
├─ apps/
│  ├─ web/                  Next.js frontend
│  └─ api/                  FastAPI backend
│     ├─ app/db/            SQLAlchemy base and session management
│     ├─ app/modules/       Domain modules, including tenancy models
│     └─ alembic/           Database migrations
├─ docs/                    Architecture and roadmap
├─ scripts/                 Optional PowerShell developer helpers
├─ .github/workflows/       CI
├─ package.json             npm workspace and root scripts
├─ package-lock.json        Reproducible frontend dependency lock
├─ AGENTS.md
├─ .gitattributes
├─ .gitignore
└─ README.md
```

## Prerequisites

Verified local versions:

| Tool | Version |
|---|---|
| Node.js | 22.17.0 |
| npm | 10.9.2 |
| Python | 3.11.5 |
| Git | 2.52.0 |

The project does **not** require Docker, Redis, or a local PostgreSQL server. M1.1 uses the existing Supabase cloud PostgreSQL project. Do not install local PostgreSQL, Docker, or Redis for this milestone.

## Setup on Windows with Git Bash

Git Bash is the preferred development terminal for this project. PowerShell remains available for the optional helper scripts.

From the repository root:

```bash
cd "/c/Users/USER/OneDrive/Desktop/TANISHA_PRAKASH/RevPilot-AI"

# Optional prerequisite check (PowerShell helper)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/check-prerequisites.ps1

# Create the backend virtual environment
python -m venv apps/api/.venv

# Install backend dependencies
./apps/api/.venv/Scripts/python.exe -m pip install --upgrade pip
./apps/api/.venv/Scripts/python.exe -m pip install -r apps/api/requirements-dev.txt

# Install frontend dependencies
npm install

# Create local environment files only when they do not already exist
if [ ! -f apps/api/.env ]; then cp apps/api/.env.example apps/api/.env; fi
if [ ! -f apps/web/.env.local ]; then cp apps/web/.env.example apps/web/.env.local; fi
```

The optional PowerShell setup helper remains available:

```powershell
.\scripts\setup.ps1
```

## Run the backend

Use port **8001** locally. Port 8000 may be reserved by Windows and can produce `WinError 10013`.

```bash
cd "/c/Users/USER/OneDrive/Desktop/TANISHA_PRAKASH/RevPilot-AI/apps/api"
./.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8001
```

Alternative with an activated virtual environment:

```bash
cd "/c/Users/USER/OneDrive/Desktop/TANISHA_PRAKASH/RevPilot-AI/apps/api"
source .venv/Scripts/activate
python -m uvicorn app.main:app --reload --port 8001
```

## Run the frontend

Open a second Git Bash terminal:

```bash
cd "/c/Users/USER/OneDrive/Desktop/TANISHA_PRAKASH/RevPilot-AI"
npm run dev:web
```

Or:

```bash
cd "/c/Users/USER/OneDrive/Desktop/TANISHA_PRAKASH/RevPilot-AI/apps/web"
npm run dev
```

If port 3000 is occupied, Next.js automatically uses **3001**. Both origins are allowed in development CORS.

## Local URLs

| Service | URL |
|---|---|
| Landing page | http://localhost:3000 or http://localhost:3001 |
| API health | http://127.0.0.1:8001/health |
| API version | http://127.0.0.1:8001/version |
| Database readiness | http://127.0.0.1:8001/ready |
| OpenAPI docs | http://127.0.0.1:8001/docs |

The landing page shows **API connected** when the backend is running at the configured base URL. `/health` is a liveness check and does not depend on the database. `/ready` checks database connectivity and returns `503` with a generic structured error when the database is not configured or unavailable.

## Supabase database setup

The Supabase project already exists. M1.1 does **not** execute cloud migrations automatically. Run the migration only after explicit approval.

### 1. Configure the backend environment

Copy `apps/api/.env.example` to `apps/api/.env` if you do not already have a local file. Do not overwrite an existing `.env`.

Set these values manually:

```text
REVORA_SUPABASE_URL=https://<project-ref>.supabase.co
REVORA_SUPABASE_JWT_AUDIENCE=authenticated
REVORA_SUPABASE_JWT_ISSUER=https://<project-ref>.supabase.co/auth/v1

REVORA_DATABASE_URL=postgresql+psycopg://revora_runtime.<project-ref>:<runtime-password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
REVORA_DATABASE_LOGIN_ROLE=revora_runtime
REVORA_DATABASE_RUNTIME_ROLE=revora_app

REVORA_MIGRATION_DATABASE_URL=postgresql+psycopg://postgres.<project-ref>:<migration-password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
```

In the Supabase dashboard, open **Connect**, choose **Session pooler**, and copy the exact host and port. Shared-pooler usernames use the form `<role>.<project-ref>`. Use the Session Pooler port (`5432`), not the transaction pooler port (`6543`): the runtime relies on transaction-scoped `SET LOCAL ROLE` and `set_config(..., true)`.

- `REVORA_DATABASE_URL` is the runtime connection and must use `revora_runtime`.
- `REVORA_MIGRATION_DATABASE_URL` is privileged and is used only by Alembic.
- Do not set `REVORA_MIGRATION_DATABASE_URL` in the deployed API service. Run migrations from a separate trusted environment or terminal.
- The API verifies `current_user` on every new runtime connection and fails closed if the connection is not using `revora_runtime`.
- Never put the Supabase service-role key in the frontend or use it for normal API requests.

### 2. Configure the frontend environment

Add these to `apps/web/.env.local` manually:

```text
NEXT_PUBLIC_SUPABASE_URL=https://<project-ref>.supabase.co
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=<supabase-publishable-key>
```

The frontend does not yet use authentication screens. These values are prepared for M1.2.

### 3. Run the migration after approval

From `apps/api`:

```bash
./.venv/Scripts/python.exe -m alembic upgrade head
```

The migration creates:

- `public.profiles`
- `public.organizations`
- `public.organization_memberships`
- `revora_app` (RLS-enabled application role, no login)
- `revora_runtime` (least-privilege login role, member of `revora_app`)
- RLS policies, helper functions, and a last-owner guard trigger in the `app` schema

The migration does not set a password for `revora_runtime`. In the Supabase dashboard, open **SQL Editor** and set a strong password manually after the migration:

```sql
ALTER ROLE revora_runtime WITH PASSWORD '<strong-password>';
```

Then verify the roles:

```sql
SELECT rolname, rolcanlogin, rolsuper, rolcreatedb, rolcreaterole,
       rolbypassrls, rolreplication, rolinherit
FROM pg_roles
WHERE rolname IN ('revora_app', 'revora_runtime');
```

Expected: `revora_app` cannot log in; `revora_runtime` can log in; both are `NOINHERIT`; neither is superuser, can create databases or roles, bypasses RLS, or has the replication attribute.

The migration creates missing roles with `CREATE ROLE ... NOLOGIN/LOGIN NOINHERIT` and relies on PostgreSQL's safe defaults for the remaining attributes. It never issues `ALTER ROLE` with superuser-class clauses, because the Supabase `postgres` role is not a superuser. If a role already exists with a privileged attribute (`rolsuper`, `rolcreatedb`, `rolcreaterole`, `rolbypassrls`, or `rolreplication`), the migration fails closed with SQLSTATE `42501` and requires out-of-band remediation by a PostgreSQL superuser. It also validates that the migration role has `BYPASSRLS` (or is a superuser) before creating `SECURITY DEFINER` helpers, because a table owner is still subject to `FORCE ROW LEVEL SECURITY`.

Before retrying a failed migration, use these read-only checks to confirm that no partial application objects remain:

```sql
-- Application tables (expect NULL before the initial migration is applied).
SELECT to_regclass('public.profiles') AS profiles,
       to_regclass('public.organizations') AS organizations,
       to_regclass('public.organization_memberships') AS organization_memberships;

-- Application helper functions (expect no rows before the initial migration).
SELECT n.nspname AS schema_name, p.proname AS function_name
FROM pg_proc AS p
JOIN pg_namespace AS n ON n.oid = p.pronamespace
WHERE n.nspname = 'app'
ORDER BY p.proname;

-- Application roles (expect no rows when the roles were never created or
-- were removed after a failed attempt).
SELECT rolname, rolcanlogin, rolsuper, rolcreatedb, rolcreaterole,
       rolbypassrls, rolreplication, rolinherit
FROM pg_roles
WHERE rolname IN ('revora_app', 'revora_runtime');

-- Alembic revision. The first statement reports whether the table exists;
-- run the second only when it returns a non-NULL table name.
SELECT to_regclass('public.alembic_version') AS alembic_version_table;
SELECT version_num FROM public.alembic_version;
```

### 4. Verify database connectivity

Start the API on port 8001, then:

```bash
curl -s http://127.0.0.1:8001/ready
```

Expected:

```json
{"status":"ok","database":"ok","latency_ms":12.34}
```

A failure returns `503` and a generic error. Internal database errors and connection strings are not exposed.

### 5. Migration workflow

```bash
cd apps/api

# Review the current migration SQL without connecting.
./.venv/Scripts/python.exe -m alembic upgrade head --sql

# Apply approved migrations.
./.venv/Scripts/python.exe -m alembic upgrade head

# Roll back one revision.
./.venv/Scripts/python.exe -m alembic downgrade -1

# Create a future migration after changing models.
./.venv/Scripts/python.exe -m alembic revision --autogenerate -m "describe change"
```

Do not use `Base.metadata.create_all()` as a production migration mechanism. Review every autogenerated migration before applying it.

### 6. RLS and tenant isolation

- The runtime connection logs in as `revora_runtime`, which has no direct table privileges.
- At the start of each transaction, the API executes `SET LOCAL ROLE revora_app` and sets `app.current_user_id` with `set_config(..., true)`.
- RLS policies use helper functions in the `app` schema to check organization membership and roles.
- Without a verified identity, runtime table access fails closed.
- Cross-tenant rows are filtered by RLS; the application must also validate membership and return `404` for cross-tenant resources.
- The privileged migration connection is never used by request handlers.
- RLS is defense in depth, not a replacement for backend authorization.

Known limitation: a compromised runtime database credential could attempt to set `app.current_user_id` itself. Protect the runtime credential, rotate it if exposed, and keep application authorization checks in place.

#### Bootstrap sequence for the first profile, organization, and owner

M1.2/M1.3 must perform the bootstrap in one transaction with the verified user identity already set. The current RLS policies support this without weakening isolation:

1. Verify the Supabase JWT and set `app.current_user_id` to the verified `sub`.
2. Insert the caller's `profiles` row. The `profiles_insert` policy requires `id = app.current_user_id()`.
3. Insert the `organizations` row with `created_by = app.current_user_id()`.
4. Insert the caller's `organization_memberships` row with `profile_id = app.current_user_id()`, `role = 'owner'`, and the new organization ID. The bootstrap branch of `memberships_insert` allows this only while the caller is the creator and the organization has no members.
5. Commit only after the owner membership exists. If any step fails, roll back the whole transaction.

Do not use the service role for this flow, and do not insert an organization without its first owner membership.

### 7. Migration and security review notes

- The migration account is the Supabase `postgres` role. It has `CREATEROLE` and `BYPASSRLS`, which are required to create `revora_app`/`revora_runtime`, create the tenancy tables, and manage RLS policies. It is not a superuser.
- Roles are created with `CREATE ROLE ... NOLOGIN/LOGIN NOINHERIT` only. PostgreSQL applies the safe defaults (`NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOREPLICATION`, `NOBYPASSRLS`), so the migration never sends superuser-class `ALTER ROLE` clauses that a non-superuser cannot execute. Existing roles are validated through `pg_roles`; privileged attributes fail closed and require out-of-band remediation by a PostgreSQL superuser.
- The `SECURITY DEFINER` helpers are owned by the migration role. The migration validates that this owner has `BYPASSRLS` or is a superuser, because a table owner remains subject to `FORCE ROW LEVEL SECURITY`; without that privilege the membership helper would recurse through its own RLS policy. The migration does not grant `BYPASSRLS` or transfer ownership.
- `revora_runtime` is `NOINHERIT`. On PostgreSQL 16+ the migration grants the `revora_app` membership with `INHERIT FALSE, SET TRUE`, so the runtime role cannot use `revora_app` privileges without an explicit `SET ROLE`.
- RLS helper functions are `SECURITY DEFINER`, owned by the migration role, schema-qualified, and pinned to `search_path = public, pg_temp`. `EXECUTE` is revoked from `PUBLIC` and granted only to `revora_app`.
- The `updated_at` trigger function is also `SECURITY DEFINER` with a fixed `search_path`. This is required because the runtime role has only column-level `UPDATE` grants and cannot update `updated_at` directly.
- The migration revokes table privileges from Supabase's `anon`, `authenticated`, and `service_role` roles. The service role is privileged but is not used for normal business requests.
- The runtime engine explicitly uses `pool_reset_on_return="rollback"` and resets `ROLE` and `app.current_user_id` on every pooled connection checkout. `SET LOCAL` and `set_config(..., true)` remain transaction-scoped.
- `/ready` executes only `SELECT 1` as `revora_runtime`. It does not require table privileges and does not set tenant identity.
- Downgrade drops only the application tables, functions, and `app` schema, revokes application grants, and leaves the cluster-level roles in place. It does not modify Supabase-managed schemas such as `auth`.
- The RLS policies prevent self-role changes, admin-to-owner escalation, and cross-tenant membership writes. They also prevent an owner from removing or demoting themselves.
- A `BEFORE DELETE OR UPDATE` trigger on `organization_memberships` enforces that `revora_app` operations cannot remove the last owner. It serializes owner removal per organization with a transaction-scoped advisory lock, so two owners cannot concurrently delete each other and leave the organization ownerless. A violation raises SQLSTATE `23514` (`check_violation`).
- The guard runs as `SECURITY INVOKER` and applies only when `current_user = 'revora_app'`. Privileged maintenance and Supabase Auth cascades are allowed to proceed.
- Remaining limitation: a privileged role or a direct `auth.users` cascade deletion can still leave an organization without an owner. M1.2/M1.3 must add an ownership-transfer flow; the guard does not replace that workflow.

### 8. Safe tenant-isolation verification against the development Supabase database

Do not run the local PostgreSQL integration tests against Supabase. They create and drop `auth.users` stubs and are intended only for a disposable local database.

After applying the migration to the **development** Supabase project, use the non-destructive verification script. It seeds temporary rows inside one transaction, exercises the RLS policies as different users, and rolls everything back.

The preferred live mode uses two disposable Auth users that you create once in the Supabase dashboard. In this mode the script never inserts into `auth.users` and never deletes or modifies the Auth users themselves.

1. In the Supabase dashboard for the **development** project, open **Authentication → Users**.
2. Choose **Add user → Create new user**. Enter a disposable email and password, enable **Auto Confirm User**, and create the user.
3. Repeat for a second disposable user with a different email.
4. Copy each user's UUID from the **Users** table (the **ID** column). Do not use real accounts.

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

You can pass the IDs as flags instead of environment variables:

```bash
./.venv/Scripts/python.exe scripts/verify_tenant_isolation.py \
  --auth-user-a "<disposable-user-a-uuid>" \
  --auth-user-b "<disposable-user-b-uuid>"
```

Both users must exist, be distinct, and have no `profiles` or `organization_memberships` rows. The script fails closed otherwise, before seeding anything.

Safety rules enforced by the script:

- It refuses to run unless the environment is `development` or `test`.
- It requires explicit confirmation.
- It requires a matching project ref for remote Supabase hosts.
- It never runs migrations and never commits. All test rows are rolled back on success and on failure.
- It verifies the bootstrap profile/organization/owner flow, cross-tenant reads and writes, self-elevation, admin assignment rules, owner self-demotion, the last-owner guard, and the least-privilege runtime role.
- It temporarily grants the verifier a transaction-scoped `SET` option on `revora_app` and briefly disables RLS inside a savepoint to exercise the last-owner trigger directly. Both changes are rolled back.
- It prints only the host and database name, never the password or full connection string.
- If a stage fails, it prints the stage name and PostgreSQL SQLSTATE without query text, parameters, or credentials.

With only two Auth users, the synthetic `analyst`/`viewer` role matrix and some same-tenant permutations cannot be exercised live. Use the local opt-in integration tests for that full matrix; do not weaken `auth.users` privileges to create extra users from the script.

When you are done, delete the two disposable users in **Authentication → Users** (row menu → **Delete user**). The verification transaction left no profiles, organizations, or memberships behind, so no application cleanup is required. If you previously created users only for this check, deleting them also removes any residual Auth sessions.

## Port conflict workarounds

### Backend: `WinError 10013` on port 8000

Windows may reserve port 8000. Use 8001 instead:

```bash
./.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8001
```

Keep `apps/web/.env.local` aligned:

```text
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8001
```

To inspect a port on Windows:

```powershell
netstat -ano | findstr :8000
Get-Process -Id <PID>
```

Only stop a process after confirming it is safe to terminate.

### Frontend: port 3000 already in use

Next.js will choose another port, commonly 3001. Development CORS allows both:

```text
REVORA_CORS_ORIGINS=["http://localhost:3000","http://localhost:3001"]
```

If you intentionally change the frontend port, add that exact origin to `REVORA_CORS_ORIGINS` and restart the API. Wildcards are not allowed.

## Configuration

### Frontend

`apps/web/.env.local`:

```text
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8001
NEXT_PUBLIC_SUPABASE_URL=https://<project-ref>.supabase.co
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=<supabase-publishable-key>
```

### Backend

`apps/api/.env`:

```text
REVORA_ENVIRONMENT=development
REVORA_LOG_LEVEL=INFO
REVORA_CORS_ORIGINS=["http://localhost:3000","http://localhost:3001"]

REVORA_SUPABASE_URL=https://<project-ref>.supabase.co
REVORA_SUPABASE_JWT_AUDIENCE=authenticated
REVORA_SUPABASE_JWT_ISSUER=https://<project-ref>.supabase.co/auth/v1

REVORA_DATABASE_URL=postgresql+psycopg://revora_runtime.<project-ref>:<runtime-password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
REVORA_DATABASE_LOGIN_ROLE=revora_runtime
REVORA_DATABASE_RUNTIME_ROLE=revora_app
REVORA_MIGRATION_DATABASE_URL=postgresql+psycopg://postgres.<project-ref>:<migration-password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require

REVORA_DATABASE_SSLMODE=require
REVORA_DATABASE_CONNECT_TIMEOUT_SECONDS=10
REVORA_DATABASE_POOL_SIZE=5
REVORA_DATABASE_MAX_OVERFLOW=5
REVORA_DATABASE_POOL_TIMEOUT_SECONDS=30
REVORA_DATABASE_POOL_RECYCLE_SECONDS=1800
```

CORS origins are a JSON array. Use explicit origins only; `*` is rejected. For production, set the exact deployed frontend origin:

```text
REVORA_ENVIRONMENT=production
REVORA_CORS_ORIGINS=["https://your-revora-app.vercel.app"]
```

Do not commit `.env` or `.env.local` files. Both are gitignored; the `.env.example` files are safe to commit because they contain placeholders only.

## Quality checks

### Backend

```bash
cd "/c/Users/USER/OneDrive/Desktop/TANISHA_PRAKASH/RevPilot-AI/apps/api"
./.venv/Scripts/python.exe -m ruff check app tests
./.venv/Scripts/python.exe -m ruff format --check app tests
./.venv/Scripts/python.exe -m pytest
./.venv/Scripts/python.exe -m alembic upgrade head --sql > /dev/null
```

The default test suite does not connect to PostgreSQL. Database integration tests are skipped unless a local test database is explicitly configured:

```bash
REVORA_RUN_DB_INTEGRATION_TESTS=1 \
REVORA_DATABASE_SSLMODE=disable \
REVORA_TEST_DATABASE_URL="postgresql+psycopg://postgres:postgres@127.0.0.1:5432/revora_test" \
./.venv/Scripts/python.exe -m pytest -m integration
```

The integration tests only run against a local host and create a temporary `auth.users` stub. They do not target the Supabase cloud project.

Run them with a local PostgreSQL superuser (the example uses `postgres`). The migration validates that the role owning the `SECURITY DEFINER` helpers has `BYPASSRLS` or `SUPERUSER`, so a plain database owner without either attribute will fail closed by design.

### Frontend

From the repository root:

```bash
npm run lint:web
npm run typecheck:web
npm run build:web
```

## Verification results

| Check | Result |
|---|---|
| Backend Ruff lint | Passed |
| Backend Ruff format check | Passed |
| Backend Pytest | 39 passed, 8 integration tests skipped |
| Migration security review | Supabase-compatible role creation, `pg_roles` fail-closed validation, trigger, `search_path`, and grant fixes applied |
| Dev Supabase verification script | Added; safety-gate tests pass, not run against cloud |
| Alembic offline upgrade SQL | Rendered successfully |
| Alembic offline downgrade SQL | Rendered successfully |
| Frontend ESLint | Passed |
| Frontend TypeScript | Passed |
| Next.js production build | Passed |
| API health endpoint | `200` with expected JSON |
| API version endpoint | `200` with expected JSON |
| API readiness without database | `503` with generic `database_not_configured` error |
| API readiness with unreachable database | `503` with generic `database_unavailable` error |
| Readiness response leak check | No credentials or internal database details |
| CORS from `http://localhost:3000` | Allowed |
| CORS from `http://localhost:3001` | Allowed |
| CORS from unauthorized origin | Rejected; no allow-origin header |
| CORS preflight from port 3001 | `200` |
| Wildcard CORS origin | Rejected by configuration validation |
| Structured 404 | Returned error code and request ID |
| Frontend production server | `200`; branding and tagline present |
| npm audit | 0 vulnerabilities |
| pip check | No broken requirements |
| Local `.env` files gitignored | Confirmed |

The 8 skipped tests are PostgreSQL integration tests. They require
`REVORA_RUN_DB_INTEGRATION_TESTS=1` and a local test database; they are designed
to refuse non-local hosts so they cannot accidentally modify the Supabase cloud
project.

Two dependency deprecation warnings appear during backend tests:

- FastAPI's OpenTelemetry logs import emits a deprecation warning.
- Starlette's TestClient emits a warning about `httpx` versus `httpx2`.

Neither warning affects M1.1 behavior. They are recorded for a later dependency
review.

## Data and AI principles

- Historical bookings do not contain competitor rates, room inventory, or causal price elasticity.
- Occupancy requires an explicit inventory denominator.
- Realized historical occupancy, future booked occupancy, and forecast occupancy are separate measures.
- Price elasticity is a simulation assumption, not a learned fact.
- Cancellation risk is applied once to the correct base and is not double-counted.
- No-show fees are separate from occupancy-based room metrics.
- Synthetic, uploaded, public-dataset, and simulated data are labelled separately.
- Core analytics and pricing work without an LLM.
- The LLM never invents prices, forecasts, or financial metrics.
- Human approval is required before a recommendation becomes active.

## Not implemented yet

- Registration, login, JWT verification, and frontend authentication screens
- Organization onboarding and membership-management APIs
- Hotel, room-type, booking, forecast, pricing, and subscription tables
- CSV ingestion
- Analytics dashboard
- Forecasting and cancellation models
- Pricing engine and simulations
- LangGraph workflows and assistant
- Billing
- Audit log UI

These are planned in reviewed milestones. Do not start M1.2 without approval.

## Suggested commit message

```text
feat: add M1.1 database foundation and Supabase integration
```
