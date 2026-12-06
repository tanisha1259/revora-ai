# Revora AI — Architecture

Status: M1.1 database foundation implemented; authentication starts in M1.2.
Last updated: 2026-12-05.

## 1. Product scope

Revora AI is a multi-tenant B2B SaaS platform for hotel revenue intelligence. It helps revenue teams:

- Ingest booking data through CSV uploads.
- Compute realized occupancy, ADR, RevPAR, and cancellation metrics.
- Forecast future demand with a baseline and a trained model.
- Predict cancellation risk at booking level.
- Generate constrained pricing recommendations with explicit assumptions.
- Simulate what-if pricing scenarios.
- Review and approve recommendations with a full audit trail.
- Ask an AI assistant to explain structured analytics.

The LLM is optional. Core analytics, forecasts, pricing, and approvals work without it.

## 2. Non-goals for the MVP

- PMS or channel-manager integration
- Automatic rate pushing
- Competitor rate scraping
- Real-time pricing
- Profit or margin optimization without cost data
- Guest CRM or marketing automation
- Mobile application
- Enterprise SSO
- Certified compliance programs

## 3. Approved decisions

| Decision | Choice |
|---|---|
| Architecture | Modular monolith in a monorepo |
| Frontend | Next.js App Router, TypeScript, Tailwind CSS, ESLint |
| Backend | Python 3.11, FastAPI, Pydantic |
| Database | PostgreSQL via Supabase |
| Database access | SQLAlchemy 2.x + Psycopg 3 |
| Migrations | Alembic |
| Auth | Supabase Auth |
| Storage | Supabase Storage |
| ML | Pandas, NumPy, scikit-learn, XGBoost, SHAP |
| Agents | LangGraph with a provider-independent LLM adapter |
| Jobs | Inline first; Redis + RQ only when required |
| Payments | Simulated subscriptions first; Stripe test mode later |
| Frontend hosting | Vercel |
| Backend hosting | Render |
| Demo | Public read-only synthetic demo in the final application |
| Package manager | npm initially; no pnpm requirement |
| Python environment | Virtual environment with pinned manifests |

## 4. System context

```text
Browser
  │
  ├── Supabase Auth session
  ▼
Next.js web app (Vercel)
  │  REST API + JWT
  ▼
FastAPI API (Render)
  ├── PostgreSQL (Supabase)
  ├── Supabase Storage
  ├── Optional Redis + worker
  └── Optional LLM provider
```

### Why a modular monolith?

A single deployable backend with clear module boundaries is cheaper, easier to test, and faster to ship than microservices. The modules can be extracted later if a real scaling or organizational need appears. Microservices, Kubernetes, Kafka, and a feature store are intentionally excluded from the MVP.

## 5. Repository structure

```text
apps/web        Next.js landing page and future product UI
apps/api        FastAPI service
apps/api/alembic  Database migrations
docs            Architecture and roadmap
scripts         Optional PowerShell developer helpers
.github         CI workflows
data            Small samples; generated data is gitignored
```

Frontend and backend have separate dependency manifests. The root package.json provides convenience scripts for the npm workspace.

## 6. Backend module plan

```text
app/
  main.py                 FastAPI application factory and middleware
  api/routes/             Thin HTTP routers
  core/                   Config, logging, errors, middleware
  modules/                Domain services
  ml/                     Framework-independent ML code (future)
  agents/                 Framework-independent agent code (future)
  jobs/                   Job runner abstraction (future)
```

Current modules:

- `core/config.py` — environment-based settings, including database and Supabase configuration
- `core/logging.py` — central logging configuration
- `core/errors.py` — structured error handlers
- `core/middleware.py` — request ID and request logging
- `db/base.py` — SQLAlchemy declarative base and naming conventions
- `db/session.py` — lazy engine, request-scoped sessions, tenant identity, readiness ping
- `modules/tenancy/models.py` — profiles, organizations, and memberships
- `modules/system/` — health, version, and readiness services
- `api/routes/system.py` — `GET /health`, `GET /version`, and `GET /ready`
- `alembic/` — migration environment and versioned schema

Future modules are created only when they contain working code and tests. Empty placeholders are prohibited.

## 7. Authentication and multi-tenancy

The database foundation is implemented in M1.1. JWT verification and authentication APIs start in M1.2.

- Supabase Auth handles signup, login, refresh, and password reset.
- FastAPI will verify Supabase JWTs using JWKS, issuer, audience, expiry, and subject.
- `profiles.id` references `auth.users.id`. Passwords are never stored in application tables.
- Organizations are independent tenants. Memberships connect profiles to organizations with roles.
- API routes include the organization explicitly.
- Every request validates membership before accessing data.
- Roles: owner, admin, analyst, viewer.
- Cross-tenant resources return `404`.
- RLS is enabled and forced on all three application tables.
- The runtime database role does not bypass RLS.
- The service-role key is server-side only and is not used for normal requests.

## 8. Data model overview

Implemented M1.1 entities:

- `profiles` — application profile linked one-to-one to `auth.users`
- `organizations` — independent SaaS tenants
- `organization_memberships` — profile-to-organization roles

Future core entities:

- `invitations`
- `hotels`, `room_types`, `pricing_policies`
- `import_batches`, `bookings`
- `daily_metrics`
- `model_runs`, `forecasts`, `cancellation_predictions`
- `pricing_recommendations`, `approval_events`
- `simulation_runs`
- `workflow_runs`, `conversations`, `messages`
- `plans`, `subscriptions`, `usage_counters`
- `audit_logs`, `idempotency_keys`

### Nullable room-type uniqueness

`daily_metrics` and pricing recommendations may have a nullable `room_type_id` for hotel-level records. PostgreSQL treats `NULL` values as distinct in ordinary unique indexes. Use:

```sql
UNIQUE NULLS NOT DISTINCT (hotel_id, room_type_id, stay_date)
```

or an equivalent expression index using `COALESCE(room_type_id, sentinel_uuid)`. This prevents duplicate hotel-level rows.

### M1.1 schema

```text
auth.users (Supabase-managed)
    │ 1:1
    ▼
profiles
    │ 1:N
    ▼
organization_memberships ──────► organizations
        role: owner | admin | analyst | viewer
```

Constraints and indexes:

- UUID primary keys.
- `profiles.id` foreign key to `auth.users.id` with `ON DELETE CASCADE`.
- `organizations.created_by` foreign key to `profiles.id` with `ON DELETE SET NULL`.
- Membership foreign keys to organizations and profiles with `ON DELETE CASCADE`.
- Unique membership on `(organization_id, profile_id)`.
- Database check constraint on membership role.
- Index on `organizations.created_by`.
- Index on `organization_memberships(profile_id)`.
- Index on `organization_memberships(organization_id, role)`.
- `created_at` and `updated_at` timestamps; an update trigger maintains `updated_at`.

### M1.1 database roles and tenant isolation

Two cluster roles are created by the initial migration:

| Role | Login | Purpose |
|---|---|---|
| `revora_runtime` | Yes, password set manually | Least-privilege runtime login used by SQLAlchemy |
| `revora_app` | No | RLS-enabled role that owns no tables but has the minimum table privileges |

The runtime connection must log in as `revora_runtime`. The application verifies `current_user` on each new connection and fails closed if a privileged role is used. `revora_runtime` has no direct table privileges.

`revora_runtime` is `NOINHERIT`. On PostgreSQL 16+ the migration grants the `revora_app` membership with `INHERIT FALSE, SET TRUE`, so the runtime role cannot use `revora_app` privileges without an explicit `SET ROLE`. On older PostgreSQL the `NOINHERIT` role attribute provides the same protection. Use the Supabase Session Pooler (`5432`) or a direct connection; do not use the transaction pooler (`6543`) for this transaction-scoped role pattern.

The migration creates missing roles with only ordinary attributes (`NOLOGIN`/`LOGIN`, `NOINHERIT`) and relies on PostgreSQL's safe defaults for `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOREPLICATION`, and `NOBYPASSRLS`. It never sends superuser-class `ALTER ROLE` clauses, because Supabase's `postgres` role has `CREATEROLE` but is not a true superuser. Pre-existing roles are validated from `pg_roles`; if a role already has a privileged attribute, the migration fails closed with SQLSTATE `42501` and requires out-of-band remediation by a PostgreSQL superuser.

The `SECURITY DEFINER` helpers are owned by the migration role. Because a table owner remains subject to `FORCE ROW LEVEL SECURITY`, the migration validates that this owner has `BYPASSRLS` or is a superuser; otherwise the membership helper would recurse through its own policy. The migration does not grant `BYPASSRLS` or transfer ownership.

Each database transaction that serves an authenticated request:

```sql
SET LOCAL ROLE revora_app;
SELECT set_config('app.current_user_id', '<verified-profile-uuid>', true);
```

`SET LOCAL` and `set_config(..., true)` are transaction-scoped. The RLS helper functions read `app.current_user_id()`. Without a verified identity, table access fails closed.

RLS helper functions live in the `app` schema and are `SECURITY DEFINER` with a fixed `search_path = public, pg_temp`. They are owned by the privileged migration role, schema-qualify every table reference, and have `EXECUTE` revoked from `PUBLIC` and granted only to `revora_app`. This avoids recursive policies when memberships are checked from organizations and profiles. The `updated_at` trigger is also `SECURITY DEFINER` with a fixed `search_path`, because the runtime role has only column-level `UPDATE` grants and cannot update `updated_at` directly.

Policy summary:

- `profiles`: users can read their own profile and profiles of users in a shared organization. They can insert and update only their own profile.
- `organizations`: members can read their organizations. A user can create an organization with themselves as creator. Owners and admins can update the organization name.
- `organization_memberships`: members can read memberships in their organizations. Owners can add or change any membership. Admins can add or change analyst/viewer memberships. Users cannot change their own role, and admins cannot grant owner/admin roles.
- Membership deletion prevents self-removal and prevents admins from deleting owners/admins.

Column-level grants further restrict writes: runtime users cannot change organization IDs, profile IDs, `created_at`, or ownership columns through the application role.

Bootstrap sequence for the first profile, organization, and owner:

1. Verify the JWT and set `app.current_user_id`.
2. Insert `profiles` with `id = app.current_user_id()`.
3. Insert `organizations` with `created_by = app.current_user_id()`.
4. Insert `organization_memberships` with `profile_id = app.current_user_id()`, `role = 'owner'`, and the new organization ID. The bootstrap branch of `memberships_insert` requires the caller to be the creator and the organization to have no members.
5. Commit only after the owner membership exists; otherwise roll back the whole transaction.

The API must not use the service role for bootstrap and must not create an organization without its first owner membership.

Limitations:

- RLS protects against application scoping mistakes, not against a fully compromised runtime credential. A compromised credential could attempt to spoof the transaction-local user ID. Protect and rotate the runtime password.
- The privileged migration connection bypasses RLS. It must never be used by request handlers or deployed with the runtime service.
- The Supabase service-role key bypasses RLS. It is not used for normal requests. The migration also revokes table privileges from `service_role` so a leaked service key does not automatically expose tenancy tables.
- Future tables require their own grants and policies, including revoking Supabase default grants from `anon`, `authenticated`, and `service_role`.
- Backend authorization and `404` behavior for cross-tenant resources remain mandatory even with RLS.
- RLS prevents self-role changes and admin-to-owner escalation. It also prevents an owner from removing or demoting themselves.
- A `BEFORE DELETE OR UPDATE` trigger on `organization_memberships` blocks `revora_app` operations that would remove the last owner. It takes a transaction-scoped advisory lock keyed on the organization ID, so concurrent owner removals serialize and the second transaction sees the committed result. A violation raises SQLSTATE `23514` (`check_violation`).
- The last-owner guard is `SECURITY INVOKER` and applies only when `current_user = 'revora_app'`. Privileged maintenance and Supabase Auth cascades are allowed to proceed.
- A privileged role or an `auth.users` cascade deletion can still leave an organization without an owner. M1.2/M1.3 must add an ownership-transfer flow; the guard does not replace it.
- The runtime engine uses `pool_reset_on_return="rollback"` and resets `ROLE` and `app.current_user_id` on pooled connection checkout. `SET LOCAL` and `set_config(..., true)` remain transaction-scoped.
- The non-destructive verification script (`apps/api/scripts/verify_tenant_isolation.py`) is the supported way to check RLS against the development Supabase database. The local PostgreSQL integration tests must not be run against Supabase.
- For live verification, the script accepts two disposable Auth users created through the Supabase dashboard and never inserts into `auth.users`. It validates that both users exist, are distinct, and have no application profile or membership before seeding temporary rows in one transaction that is always rolled back.

## 9. Metric definitions and data corrections

### Realized historical occupancy

For a past stay date:

```text
realized_occupancy = actual rooms sold / rooms available
```

Only stays that actually occurred count. This is a historical fact.

### Future booked occupancy

For a future stay date:

```text
booked_occupancy = rooms currently on books / rooms available
```

This is not a forecast. It changes as new bookings and cancellations arrive. The UI must label it separately from realized and forecast occupancy.

### Forecast occupancy

```text
forecast_occupancy = predicted net rooms sold / rooms available
```

A forecast is an estimate, not a booking. It must carry a model version, horizon, and interval.

### ADR and RevPAR

```text
ADR = room revenue / rooms sold
RevPAR = room revenue / rooms available
RevPAR = occupancy × ADR
```

Use `Decimal` and `numeric` database columns. Round only for display.

### Cancellation risk

Cancellation risk must be applied exactly once to the correct base:

- If rooms sold are already net of cancellations, do not subtract cancellation probability again.
- If a gross demand forecast is used, apply the cancellation adjustment once.
- Store which convention was used in the recommendation evidence.

### No-show fees

No-show fees are a separate revenue line. They do not increase rooms sold and must not inflate occupancy or ADR. If a hotel recognizes no-show revenue, record it separately from room revenue.

### Overbooking

Allow `rooms_sold > rooms_available` but flag it. Do not silently clamp historical facts. Forecasts may be capped by policy where appropriate.

## 10. Data provenance

Every dataset and derived output carries a `data_origin`:

- `uploaded` — tenant-provided CSV data
- `synthetic` — generated demo or test data
- `public_dataset` — public research dataset
- `simulated` — what-if scenario output

Rules:

- Synthetic and uploaded data are never silently mixed.
- Derived rows inherit the origin of their source.
- The UI labels synthetic and simulated outputs.
- The public demo is read-only and synthetic.
- Model cards state the data source and limitations.

## 11. ML pipeline plan

### Forecasting

- Target: daily net rooms sold per hotel, optionally per room type.
- Baselines: seasonal naive, moving average, same period last year when available.
- Model: global gradient-boosted regressor with quantile outputs for p10/p50/p90.
- Features: calendar, holidays, lags, rolling means, hotel characteristics, lagged ADR, and booking pace only when reconstructable without future data.
- Validation: rolling-origin backtest, never random split.
- Metrics: MAE, RMSE, WAPE, bias, interval coverage.
- A model is used only if it improves on the baseline by a defined margin. Otherwise the baseline is shown honestly.

### Cancellation prediction

- Target: probability a booking cancels.
- Prediction time: booking creation and optional pre-arrival refresh.
- Features must be available at prediction time.
- Forbidden features: final cancellation status, cancellation date, and post-booking outcomes.
- Models: calibrated logistic regression baseline and XGBoost classifier.
- Metrics: ROC-AUC, PR-AUC, Brier score, calibration.
- Explainability: SHAP factors stored as structured JSON.

### Pricing

Pricing is deterministic and constrained:

```text
demand_multiplier = (candidate_price / current_price) ^ (-elasticity)
expected_rooms = min(forecast_rooms × demand_multiplier, rooms_available)
expected_revenue = candidate_price × expected_rooms
```

- Elasticity is an explicit simulation assumption, not a learned causal effect.
- Show low/base/high sensitivity.
- Enforce rate floors, ceilings, and maximum daily change.
- Do not recommend beyond the forecast horizon.
- If no candidate improves the baseline, recommend holding the current rate.
- Store the full calculation evidence with every recommendation.

### Leakage prevention

- Split by time.
- Use only information available at the prediction origin.
- Fit encoders, scalers, and imputers on training data only.
- Never use future ADR, inventory, or cancellation outcomes.
- Test these rules explicitly.

## 12. Agentic workflow plan

LangGraph is the workflow skeleton. Python tools perform all calculations.

Planned graph:

```text
parse_request → load_context → diagnose → propose_candidates
→ validate_guardrails → explain → await_human_approval → persist_and_audit
```

- Tools are typed and allowlisted.
- The LLM cannot execute SQL or arbitrary code.
- The LLM narrates structured evidence and never invents numbers.
- Pending recommendations are persisted before the approval interrupt.
- Approval is required before a recommendation becomes active.
- If the LLM is unavailable, deterministic diagnosis and template explanations are used.
- Provider adapters support OpenAI-compatible endpoints, Anthropic, Ollama, and a null provider.

## 13. API conventions

- Base path for future business endpoints: `/v1`.
- System endpoints: `/health`, `/version`.
- JSON responses.
- Structured errors:

```json
{
  "error": {
    "code": "not_found",
    "message": "Resource not found.",
    "details": null,
    "request_id": "..."
  }
}
```

- Request ID returned in `X-Request-ID`.
- Idempotency keys for imports, model runs, recommendation generation, and approvals.
- OpenAPI schema is the contract for the generated frontend client.

## 14. Deployment

- Frontend: Vercel.
- API: Render web service.
- Worker: Render background worker when jobs are enabled.
- Database, auth, storage: Supabase.
- Redis: only when background jobs are justified.
- CI: GitHub Actions.
- Local development: Git Bash on Windows, npm, Python virtual environment.
- Local API port: 8001. Port 8000 can produce `WinError 10013` on Windows.
- Local frontend ports: 3000 or 3001 when 3000 is occupied.
- Development CORS allows `http://localhost:3000` and `http://localhost:3001`.
- Production CORS uses an explicit deployed frontend origin and rejects wildcards.
- Database: Supabase PostgreSQL through the Session Pooler for IPv4-compatible local and Render connections.
- Runtime database role: `revora_runtime`, a member of `revora_app`.
- Migration database role: privileged Supabase `postgres` role, used only by Alembic.
- Database readiness: `GET /ready`; liveness: `GET /health`.

### Windows constraints

- Use Git Bash as the preferred terminal; PowerShell scripts are optional helpers.
- Keep LF line endings via `.gitattributes`.
- Avoid symlinks and Windows-specific paths in code.
- Set UTF-8 mode where needed.
- Do not require Docker, Redis, or PostgreSQL for M0.

## 15. Security baseline

- Environment variables for all configuration.
- No credentials in source control.
- JWT verification and membership checks.
- RLS and application-level tenant scoping.
- Least-privilege runtime database role with transaction-scoped identity.
- Privileged migration connection separated from the runtime connection.
- Explicit CORS origins; wildcards rejected.
- Append-only audit logs.
- Upload validation.
- Rate limiting on expensive endpoints.
- Dependency and secret scanning in CI.
- No guest PII in prompts or logs.
- LLM output schema validation and numeric consistency checks.

## 16. M0 boundaries

M0 includes only:

- Repository foundation
- Documentation
- Landing page
- FastAPI health/version endpoints
- CORS and structured errors
- Frontend connectivity indicator
- Backend tests
- CI workflow

M0 excludes authentication, database tables, ML, pricing, LangGraph, billing, and dashboards.

## 17. M1.1 boundaries

M1.1 includes only:

- Database configuration and lazy SQLAlchemy sessions
- Supabase Session Pooler support
- Alembic configuration and the initial tenancy migration
- `profiles`, `organizations`, and `organization_memberships`
- RLS, least-privilege roles, and transaction-scoped identity
- Database readiness endpoint
- Unit and prepared integration tests
- Documentation

M1.1 excludes registration, login, JWT verification, onboarding APIs, hotel data, ML, pricing, LangGraph, billing, and subscriptions.
