# Revora AI API

FastAPI backend for Revora AI. See the root `README.md` for full setup.

## Setup and run

Git Bash is preferred on Windows. API port **8001** avoids `WinError 10013` on Windows.

```bash
cd apps/api
python -m venv .venv
if [ ! -f .env ]; then cp .env.example .env; fi
./.venv/Scripts/python.exe -m pip install --upgrade pip
./.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
./.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8001
```

Endpoints: `/health`, `/version`, `/ready`, `/me`, `/organizations`, `/organizations/{id}/memberships`, `/docs`. `/health` never connects to the database; `/ready` returns a generic `503` when the database is unavailable.

`/me` and the organization routes require `Authorization: Bearer <supabase-access-token>`. The API verifies the signature, issuer, audience, expiry, and subject, then uses that verified subject for the profile and RLS identity. It never accepts a user or organization identity from the request body.

## JWT verification

Set `REVORA_SUPABASE_URL` plus `REVORA_SUPABASE_JWT_AUDIENCE` (default `authenticated`). The issuer and JWKS URL are derived from the project URL. Asymmetric signing keys are verified through the project JWKS; legacy HS256 projects use `REVORA_SUPABASE_JWT_SECRET`. Both may be overridden with `REVORA_SUPABASE_JWT_ISSUER` and `REVORA_SUPABASE_JWKS_URL`. Missing configuration fails closed with a generic `503`; invalid tokens return `401`.

## Database configuration

Runtime requests use `REVORA_DATABASE_URL` and must log in as `revora_runtime`. Alembic uses `REVORA_MIGRATION_DATABASE_URL` with the privileged Supabase `postgres` role. Never use the migration URL in request handlers.

```text
REVORA_DATABASE_URL=postgresql+psycopg://revora_runtime.<project-ref>:<runtime-password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
REVORA_DATABASE_LOGIN_ROLE=revora_runtime
REVORA_DATABASE_RUNTIME_ROLE=revora_app
REVORA_MIGRATION_DATABASE_URL=postgresql+psycopg://postgres.<project-ref>:<migration-password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
```

Use the Session Pooler (`5432`), not the transaction pooler (`6543`). The application verifies `current_user` on each new runtime connection and fails closed if it is not `revora_runtime`. Do not set the migration URL on the deployed API service.

## Migrations

```bash
./.venv/Scripts/python.exe -m alembic upgrade head --sql   # review
./.venv/Scripts/python.exe -m alembic upgrade head          # apply after approval
./.venv/Scripts/python.exe -m alembic downgrade -1
```

The initial migration expects Supabase `auth.users` and creates the tenancy tables, roles, helper functions, grants, and RLS policies. The follow-up migration `670f4036467f` grants `INSERT (id)` on organizations so the bootstrap flow can supply a Python-generated UUID without `RETURNING`. Set the runtime password manually after migration:

```sql
ALTER ROLE revora_runtime WITH PASSWORD '<strong-password>';
```

Downgrade leaves cluster-level roles in place and does not touch Supabase-managed schemas.

## Tenant isolation

Runtime sessions use a least-privilege login role. Each authenticated transaction runs:

```sql
SET LOCAL ROLE revora_app;
SELECT set_config('app.current_user_id', '<verified-profile-uuid>', true);
```

RLS policies use the transaction-local identity; without it, table access fails closed. Backend authorization and cross-tenant `404` behavior remain required. `revora_runtime` is `NOINHERIT`, `revora_app` membership is granted with `INHERIT FALSE, SET TRUE` on PostgreSQL 16+, and pooled connections reset `ROLE` and `app.current_user_id` on checkout.

Key security notes:

- Roles are created with `CREATE ROLE ... NOLOGIN/LOGIN NOINHERIT` and safe defaults; existing roles are validated via `pg_roles` and privileged attributes fail closed (`42501`).
- The migration role needs `BYPASSRLS` or `SUPERUSER` because it owns `SECURITY DEFINER` helpers; the migration validates this and does not grant it.
- RLS helpers are schema-qualified, pinned to `search_path = public, pg_temp`, and executable only by `revora_app`.
- Table grants are column-level, and default grants are revoked from `anon`, `authenticated`, and `service_role`.
- Self-role changes, admin-to-owner escalation, and cross-tenant writes are blocked. A trigger blocks `revora_app` from removing an organization's last owner (`23514`). A privileged role or `auth.users` cascade can still leave an organization ownerless; ownership transfer is not implemented yet.

Bootstrap a new organization in one transaction: insert the profile, generate the organization UUID in Python and insert without `RETURNING`, insert the first owner membership, then read the organization and commit.

## Development Supabase verification

Never run the local PostgreSQL integration tests against Supabase. After migration, use the non-destructive script with two disposable Auth users created in **Authentication → Users** (enable **Auto Confirm User**):

```bash
export REVORA_VERIFY_DATABASE_URL="postgresql+psycopg://postgres.<project-ref>:<migration-password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require"
export REVORA_VERIFY_RUNTIME_URL="postgresql+psycopg://revora_runtime.<project-ref>:<runtime-password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require"
export REVORA_VERIFY_ENVIRONMENT="development"
export REVORA_VERIFY_PROJECT_REF="<project-ref>"
export REVORA_VERIFY_CONFIRM="1"
export REVORA_VERIFY_AUTH_USER_A="<disposable-user-a-uuid>"
export REVORA_VERIFY_AUTH_USER_B="<disposable-user-b-uuid>"

./.venv/Scripts/python.exe scripts/verify_tenant_isolation.py
```

The script never inserts into `auth.users` in this mode. It validates both users, requires confirmation, refuses production/ambiguous targets, runs in one transaction, and rolls everything back. It checks bootstrap, cross-tenant reads/writes, self-elevation, admin rules, owner self-demotion, the last-owner guard, and runtime least privilege. Failures print the stage and SQLSTATE without query text or credentials.

**Live result:** two-user verification passed against the development project. The two users cannot cover every synthetic analyst/viewer permutation; the local opt-in integration suite covers that matrix. Delete the disposable users afterward.

## Test and lint

```bash
./.venv/Scripts/python.exe -m pytest
./.venv/Scripts/python.exe -m ruff check app tests scripts
./.venv/Scripts/python.exe -m ruff format --check app tests scripts
```

The default suite does not connect to PostgreSQL. Integration tests require a local database and explicit opt-in:

```bash
REVORA_RUN_DB_INTEGRATION_TESTS=1 \
REVORA_DATABASE_SSLMODE=disable \
REVORA_TEST_DATABASE_URL="postgresql+psycopg://postgres:postgres@127.0.0.1:5432/revora_test" \
./.venv/Scripts/python.exe -m pytest -m integration
```

They create a temporary `auth.users` stub, refuse non-local hosts, and never target Supabase. Use a local superuser or a role with `BYPASSRLS`.

## Configuration

Configuration uses the `REVORA_` prefix; see `.env.example`. Development CORS allows both local frontend ports:

```text
REVORA_CORS_ORIGINS=["http://localhost:3000","http://localhost:3001"]
```

Production must use the exact deployed frontend origin. Wildcards are rejected.

## Production deployment

The repository-root `render.yaml` defines the Render API service: Python 3.11, one Uvicorn worker, `0.0.0.0:$PORT`, and a `/health` liveness check. `REVORA_ENVIRONMENT=production` validates the runtime database URL, TLS, JWT issuer/keys, and an exact HTTPS CORS origin at startup, and fails closed on unsafe values. Do not set `REVORA_MIGRATION_DATABASE_URL` here.

Model runs, metrics, provenance, timestamps, and predictions are persisted in PostgreSQL and serve requests after a restart. Joblib files under `REVORA_MODEL_ARTIFACT_DIR` are provenance artifacts only; a persistent disk is not required. See the root `README.md` for the full deployment order, Vercel settings, Supabase Auth URLs, smoke tests, and rollback.
