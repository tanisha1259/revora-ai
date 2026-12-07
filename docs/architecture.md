# Revora AI — Architecture

Status: M1.1 database foundation, M1.2 authentication, and M1.3 organization onboarding implemented.
Last updated: 2026-12-07.

## 1. Product scope

Revora AI is a multi-tenant B2B SaaS for hotel revenue intelligence: CSV booking ingestion, occupancy/ADR/RevPAR metrics, demand forecasting, cancellation risk, constrained pricing recommendations, simulations, and human-approved agentic explanations. The LLM is optional; core analytics, forecasts, pricing, and approvals work without it.

Non-goals for the MVP: PMS/channel-manager integration, automatic rate pushing, competitor scraping, real-time pricing, profit optimization without costs, CRM/marketing, mobile, SSO, and compliance certification.

## 2. Approved decisions

| Area | Choice |
|---|---|
| Architecture | Modular monolith in a monorepo |
| Frontend | Next.js App Router, TypeScript, Tailwind CSS, ESLint |
| Backend | Python 3.11, FastAPI, Pydantic |
| Database | PostgreSQL on Supabase, SQLAlchemy 2.x + Psycopg 3 |
| Migrations | Alembic (never `create_all()` in production) |
| Auth / storage | Supabase |
| ML | Pandas, NumPy, scikit-learn, XGBoost, SHAP |
| Agents | LangGraph with a provider-independent LLM adapter |
| Jobs / payments | Inline first; Redis + RQ only when justified. Simulated subscriptions, then Stripe test mode |
| Hosting | Vercel (web), Render (API) |

A single deployable backend with clear module boundaries is cheaper and faster to ship than microservices. Kubernetes, Kafka, and a feature store are excluded from the MVP.

## 3. Repository and backend modules

```text
apps/web              Next.js frontend
apps/api              FastAPI backend
apps/api/alembic      Database migrations
docs                  Architecture and roadmap
scripts               Optional PowerShell helpers
.github               CI workflows
data                  Small samples; generated data is gitignored
```

Current backend modules:

- `core/` — config, logging, structured errors, request middleware
- `db/` — SQLAlchemy base, lazy engine, request-scoped sessions, tenant identity, readiness
- `modules/auth/` — Supabase JWT verification and current-user schemas
- `modules/tenancy/` — profiles, organizations, memberships, onboarding service
- `modules/system/` — health, version, readiness
- `api/routes/` — thin HTTP routers for system, authentication, and organizations
- `api/deps.py` — verified-user and RLS-scoped session dependencies

Create a module only when it contains working code and tests. Do not import FastAPI into future ML or agent modules.

## 4. Authentication and tenancy

Supabase Auth owns credentials and sessions. The Next.js app uses `@supabase/ssr` with HttpOnly cookies and refreshes the session in `proxy.ts`; the browser only holds the publishable key. The API verifies each access token before touching tenant data.

- `profiles.id` references `auth.users.id` with `ON DELETE CASCADE`; passwords are never stored in application tables.
- Organizations are tenants. Memberships connect profiles to organizations with role `owner`, `admin`, `analyst`, or `viewer`.
- Every request must validate membership; cross-tenant resources return `404`.
- RLS is enabled and forced on all three application tables.
- The service-role key stays server-side and is not used for normal requests.

### JWT verification

`modules/auth/jwt.py` accepts only an explicit algorithm allowlist. It verifies the signature, issuer, audience, expiry, and required claims, then returns the verified `sub` as the profile identity. Asymmetric tokens use the project JWKS (`/auth/v1/.well-known/jwks.json`); legacy projects may use a shared HS256 secret. Missing configuration fails closed with a generic `503`. The API never reads a user ID, organization ID, or role from the request body for identity decisions.

### API surface

| Endpoint | Behavior |
|---|---|
| `GET /me` | Ensures the caller's profile exists, then returns verified user, profile, and organization roles |
| `GET /organizations` | Lists organizations visible to the caller through RLS |
| `POST /organizations` | Ensures the profile, then creates the organization and first owner membership |
| `GET /organizations/{id}/memberships` | Lists members after an explicit membership check; otherwise `404` |

The frontend onboarding flow creates the first organization, then redirects to `/dashboard`. The dashboard fetches `/me` on the server with the SSR access token. Planned modules render an explicit "not available in this milestone" state rather than invented metrics.

### Database roles

| Role | Login | Purpose |
|---|---|---|
| `revora_runtime` | Yes, password set manually | Least-privilege runtime login |
| `revora_app` | No | RLS-enabled application role with minimum table privileges |

`revora_runtime` has no direct table privileges and is `NOINHERIT`. On PostgreSQL 16+ the `revora_app` membership uses `INHERIT FALSE, SET TRUE`; older versions rely on `NOINHERIT`. Use the Session Pooler (`5432`) or a direct connection, not the transaction pooler (`6543`).

Roles are created with ordinary `CREATE ROLE ... NOLOGIN/LOGIN NOINHERIT` attributes and PostgreSQL's safe defaults. Existing roles are validated through `pg_roles`; privileged attributes fail closed (`42501`) and require out-of-band remediation. The migration role must have `BYPASSRLS` or `SUPERUSER` because it owns `SECURITY DEFINER` helpers under `FORCE ROW LEVEL SECURITY`.

Each authenticated transaction runs:

```sql
SET LOCAL ROLE revora_app;
SELECT set_config('app.current_user_id', '<verified-profile-uuid>', true);
```

Helper functions in the `app` schema are `SECURITY DEFINER`, schema-qualified, pinned to `search_path = public, pg_temp`, and executable only by `revora_app`. Column-level grants prevent the runtime role from changing IDs, timestamps, or ownership columns.

Policy summary:

- `profiles`: read own profile and profiles in shared organizations; insert/update own profile only.
- `organizations`: members read their organizations; creators create with themselves as creator; owners/admins update the name.
- `organization_memberships`: members read; owners manage any membership; admins manage analyst/viewer memberships; users cannot change their own role; admins cannot grant owner/admin.
- Deletion blocks self-removal and admin removal of owners/admins.
- A `BEFORE DELETE OR UPDATE` trigger blocks `revora_app` from removing the last owner, serializing per organization with an advisory lock. Violations raise `23514`. Privileged roles and `auth.users` cascades are exempt; ownership transfer is not implemented yet.

Bootstrap sequence for a first profile/organization/owner:

1. Verify the JWT and set `app.current_user_id`.
2. Insert the profile with `id = app.current_user_id()`.
3. Generate the organization UUID in Python and insert it **without `RETURNING`**, with `created_by = app.current_user_id()`.
4. Insert the owner membership for the new organization. The policy requires the caller to be the creator and the organization to have no members.
5. Read the organization after the membership exists, then commit. Roll back on any failure.

Do not use the service role for bootstrap and never create an organization without its first owner.

Limitations:

- RLS does not protect against a fully compromised runtime credential that spoofs `app.current_user_id`; protect and rotate the credential.
- The privileged migration connection bypasses RLS and must never be used by request handlers.
- Future tables need their own grants and policies, including revoking Supabase default grants from `anon`, `authenticated`, and `service_role`.
- The local PostgreSQL integration tests are local-only. The non-destructive verification script is the supported live check.

## 5. Metric and data rules

- `realized_occupancy = actual rooms sold / rooms available` (historical fact).
- `booked_occupancy = rooms currently on books / rooms available` (not a forecast).
- `forecast_occupancy = predicted net rooms sold / rooms available` (estimate with model version, horizon, interval).
- `ADR = room revenue / rooms sold`; `RevPAR = room revenue / rooms available = occupancy × ADR`.
- Use `Decimal`/`numeric`; round only for display.
- Apply cancellation risk exactly once to the correct base and record which convention was used.
- No-show fees are separate from room revenue and do not inflate occupancy or ADR.
- Allow `rooms_sold > rooms_available` but flag overbooking; do not silently clamp historical facts.

Every dataset and derived output carries `data_origin`: `uploaded`, `synthetic`, `public_dataset`, or `simulated`. Never mix synthetic and uploaded data silently. Derived rows inherit their source origin; the UI labels synthetic and simulated outputs; the public demo is read-only and synthetic.

Use `UNIQUE NULLS NOT DISTINCT` (or an equivalent expression index) for nullable room-type uniqueness, so hotel-level rows cannot duplicate.

## 6. ML and agent plans

Forecasting uses daily net rooms sold per hotel, with seasonal-naive/moving-average baselines and a gradient-boosted model with p10/p50/p90 outputs. Validation is rolling-origin backtest, never random split. A model is used only if it beats the baseline by a defined margin; otherwise report and use the baseline honestly.

Cancellation prediction uses calibrated logistic regression and XGBoost with only information available at prediction time. Forbidden features include final cancellation status, cancellation date, and post-booking outcomes. Store SHAP factors as structured JSON.

Pricing is deterministic:

```text
demand_multiplier = (candidate_price / current_price) ^ (-elasticity)
expected_rooms = min(forecast_rooms × demand_multiplier, rooms_available)
expected_revenue = candidate_price × expected_rooms
```

Elasticity is an explicit simulation assumption, not a learned causal fact. Enforce rate floors, ceilings, and maximum daily change; do not recommend beyond the forecast horizon; store full evidence; hold the current rate if no candidate improves the baseline.

Leakage prevention: split by time, use only information available at the prediction origin, fit preprocessing on training data only, and never use future ADR, inventory, or cancellation outcomes.

LangGraph is the workflow skeleton:

```text
parse_request → load_context → diagnose → propose_candidates
→ validate_guardrails → explain → await_human_approval → persist_and_audit
```

Tools are typed and allowlisted. The LLM may classify intent, choose tools, and narrate structured evidence; it never invents numbers, generates SQL, or executes arbitrary code. Persist pending recommendations before the approval interrupt. Approval is required before activation. If the LLM is unavailable, use deterministic diagnosis and template explanations. Log model, prompt version, tokens, cost, latency, and errors.

## 7. API and deployment

Business endpoints will use `/v1`; system endpoints are `/health`, `/version`, and `/ready`. Responses are JSON with structured errors:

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

Return `X-Request-ID`; use idempotency keys for imports, model runs, recommendation generation, and approvals.

Deployment: Vercel (web), Render (API, plus worker when needed), Supabase (database/auth/storage), GitHub Actions CI. Local development uses Git Bash on Windows, npm, and a Python virtual environment. Local API port is 8001; frontend ports are 3000/3001. Development CORS allows both local origins; production uses an explicit origin and rejects wildcards.

## 8. Security baseline

- Environment variables only; no credentials or secrets in source control.
- JWT verification, membership checks, RLS, and application-level tenant scoping.
- Least-privilege runtime role; privileged migration connection kept separate.
- Append-only audit logs; upload validation by size, type, and encoding.
- Rate-limit expensive endpoints; escape CSV exports against formula injection.
- No guest PII in prompts or logs.
- Validate LLM output against a strict schema and reject numerically inconsistent text.
- Dependency and secret scanning in CI.

## 9. M1 boundaries

Included: database configuration, lazy sessions, Session Pooler support, Alembic, the three tenancy tables, RLS, least-privilege roles, transaction-scoped identity, `/ready`, Supabase email/password auth with SSR sessions, JWT verification, `/me`, organization create/list, membership listing, onboarding, the protected dashboard shell, unit tests, prepared local integration tests, and documentation.

Excluded: ownership transfer, invitations, password reset, MFA, hotel data, CSV ingestion, ML, pricing, LangGraph, billing, and subscriptions.
