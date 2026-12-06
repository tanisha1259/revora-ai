# Revora AI API

FastAPI backend for Revora AI.

## Setup

Git Bash is the preferred terminal on Windows.

```bash
cd apps/api
python -m venv .venv
if [ ! -f .env ]; then cp .env.example .env; fi
./.venv/Scripts/python.exe -m pip install --upgrade pip
./.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
```

Do not overwrite an existing `.env`. Add the database variables manually.

## Run

Port 8001 is used locally because port 8000 can produce `WinError 10013` on Windows.

```bash
./.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8001
```

- Health: `http://127.0.0.1:8001/health`
- Version: `http://127.0.0.1:8001/version`
- Database readiness: `http://127.0.0.1:8001/ready`
- OpenAPI docs: `http://127.0.0.1:8001/docs`

`/health` never connects to the database. `/ready` returns `503` with a generic
structured error when the database is not configured or unavailable.

## Database configuration

Runtime requests use `REVORA_DATABASE_URL` and must log in as `revora_runtime`.
Alembic uses `REVORA_MIGRATION_DATABASE_URL` with the privileged Supabase
`postgres` role. Never use the migration URL in request handlers.

```text
REVORA_DATABASE_URL=postgresql+psycopg://revora_runtime.<project-ref>:<runtime-password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
REVORA_DATABASE_LOGIN_ROLE=revora_runtime
REVORA_DATABASE_RUNTIME_ROLE=revora_app
REVORA_MIGRATION_DATABASE_URL=postgresql+psycopg://postgres.<project-ref>:<migration-password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
```

The application verifies `current_user` on each new runtime connection and
fails closed if the login role is not `revora_runtime`.

Use the Supabase **Session Pooler** (`5432`), not the transaction pooler
(`6543`). Do not set `REVORA_MIGRATION_DATABASE_URL` in the deployed API
service; run Alembic from a separate trusted environment.

## Migrations

Run from `apps/api`:

```bash
# Render SQL without connecting to a database.
./.venv/Scripts/python.exe -m alembic upgrade head --sql

# Apply approved migrations.
./.venv/Scripts/python.exe -m alembic upgrade head

# Roll back one revision.
./.venv/Scripts/python.exe -m alembic downgrade -1
```

The initial migration expects Supabase's `auth.users` table and must be run
only after explicit approval. It creates the tenancy tables, roles, helper
functions, grants, and RLS policies.

## Tenant isolation

Runtime sessions use a least-privilege login role. At the start of each
authenticated transaction, the application executes:

```sql
SET LOCAL ROLE revora_app;
SELECT set_config('app.current_user_id', '<verified-profile-uuid>', true);
```

RLS policies use the transaction-local identity. Without a verified identity,
table access fails closed. Backend authorization and cross-tenant `404`
behavior remain required.

The runtime role is `NOINHERIT`, and the `revora_app` membership is granted
with `INHERIT FALSE, SET TRUE` on PostgreSQL 16+. The runtime engine also
resets `ROLE` and `app.current_user_id` on every pooled connection checkout.

### Migration review notes

- The migration runs as the Supabase `postgres` role, which has `CREATEROLE`
  and `BYPASSRLS` but is not a superuser.
- Roles are created with `CREATE ROLE ... NOLOGIN/LOGIN NOINHERIT` only.
  PostgreSQL applies safe defaults for the remaining attributes, so the
  migration never issues superuser-class `ALTER ROLE` clauses that a
  non-superuser cannot execute. Existing roles are validated through
  `pg_roles`; privileged attributes fail closed with SQLSTATE `42501` and
  require out-of-band remediation by a PostgreSQL superuser.
- The migration role must have `BYPASSRLS` or `SUPERUSER` because it owns the
  `SECURITY DEFINER` helpers, and a table owner remains subject to
  `FORCE ROW LEVEL SECURITY`. The migration validates this and fails closed; it
  does not grant `BYPASSRLS` or transfer ownership.
- RLS helper functions are `SECURITY DEFINER`, schema-qualified, and pinned to
  `search_path = public, pg_temp`. `EXECUTE` is limited to `revora_app`.
- The `updated_at` trigger is `SECURITY DEFINER` so column-level `UPDATE`
  grants do not block timestamp maintenance.
- Table privileges are revoked from `anon`, `authenticated`, and
  `service_role`.
- Downgrade does not touch Supabase-managed schemas and intentionally leaves
  cluster-level roles in place.
- RLS prevents self-role changes and admin-to-owner escalation. A
  `BEFORE DELETE OR UPDATE` trigger also blocks `revora_app` operations that
  would remove the last owner. It serializes owner removal per organization
  with a transaction-scoped advisory lock, so concurrent owners cannot delete
  each other and leave the organization ownerless. Violations raise SQLSTATE
  `23514`.
- The last-owner guard applies only to `revora_app`. A privileged role or an
  `auth.users` cascade can still leave an organization without an owner;
  M1.2/M1.3 must add an ownership-transfer flow.

## Development Supabase verification

Do not run the local PostgreSQL integration tests against Supabase. After the
migration is applied to the development project, run the non-destructive RLS
verification script using two disposable Auth users created in the Supabase
dashboard:

1. Open **Authentication → Users → Add user → Create new user**.
2. Create two users with disposable emails and enable **Auto Confirm User**.
3. Copy each user's **ID** (UUID) from the Users table.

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

The UUIDs can also be passed as `--auth-user-a` and `--auth-user-b`. In this
mode the script never inserts into `auth.users`; it validates that both users
exist, are distinct, and have no `profiles` or `organization_memberships` rows,
then fails closed otherwise. It requires explicit confirmation, refuses
production and ambiguous targets, seeds temporary rows in one transaction,
checks the bootstrap flow, cross-tenant reads and writes, self-elevation, admin
assignment rules, the last-owner guard, and least privilege, and rolls
everything back. It temporarily grants the verifier a transaction-scoped `SET`
option on `revora_app` and briefly disables RLS inside a savepoint to exercise
the last-owner trigger; both changes are rolled back.

Failures print the verification stage and PostgreSQL SQLSTATE, never the query
text, parameters, credentials, or full connection string. Two users cannot
exercise every synthetic `analyst`/`viewer` permutation; use the local opt-in
integration tests for that matrix.

Delete the two disposable users from **Authentication → Users** when finished.
The verification transaction leaves no application rows behind.

## Test and lint

```bash
./.venv/Scripts/python.exe -m pytest
./.venv/Scripts/python.exe -m ruff check app tests scripts
./.venv/Scripts/python.exe -m ruff format --check app tests scripts
```

The default suite does not connect to PostgreSQL. Integration tests require a
local database and an explicit opt-in:

```bash
REVORA_RUN_DB_INTEGRATION_TESTS=1 \
REVORA_DATABASE_SSLMODE=disable \
REVORA_TEST_DATABASE_URL="postgresql+psycopg://postgres:postgres@127.0.0.1:5432/revora_test" \
./.venv/Scripts/python.exe -m pytest -m integration
```

Integration tests refuse non-local hosts and never target the Supabase cloud
project. Use a local PostgreSQL superuser (the example uses `postgres`); the
migration validates `BYPASSRLS` or `SUPERUSER` on the role that owns the
`SECURITY DEFINER` helpers and fails closed otherwise.

## Configuration

Configuration uses the `REVORA_` environment prefix. See `.env.example`.

Development CORS allows both local frontend ports:

```text
REVORA_CORS_ORIGINS=["http://localhost:3000","http://localhost:3001"]
```

Production must use the exact deployed frontend origin. Wildcards are rejected.
