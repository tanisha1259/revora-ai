# Revora AI — Agent Instructions

Read this file before changing code. If it conflicts with a direct user instruction, ask first.

## Project identity

- Product: **Revora AI**; repository: **revora-ai**.
- Multi-tenant B2B SaaS for hotel revenue intelligence and optimization.
- Tagline: **Predict demand. Optimize pricing. Maximize revenue.**
- Users: hotel owners/GMs, revenue managers, analysts, and read-only viewers.

## Current milestone

**M1.1 — Database foundation**, **M1.2 — Authentication**, **M1.3 — Organization onboarding**, **M2 — Hotels**, **M3 — CSV booking ingestion**, the deterministic **M4 analytics slice**, **demand forecasting**, **cancellation prediction**, **constrained pricing optimization**, the **M7 agentic revenue assistant**, and **M8 live booking integration and public demo** are implemented. This covers Supabase email/password auth with SSR sessions, FastAPI JWT verification, `/me`, organization create/list, membership listing, onboarding, a protected dashboard shell, hotel CRUD, canonical CSV preview/import with duplicate protection, import history, a labelled synthetic sample, realized/booked revenue analytics, LightGBM demand forecasts with a seasonal-naive baseline, LightGBM cancellation risk with a logistic baseline, deterministic capacity-constrained pricing recommendations with versioned runs, a LangGraph assistant with allowlisted tools, evidence citation, durable conversations, and owner/admin-approved pricing generation, reservation management with audit history, versioned API-key booking events with idempotency and stale-event handling, hotel-scoped hashed credentials, freshness indicators, operational rate limits, and a public fixture-only `/demo`.

Room types, pricing policies, automatic rate pushing, billing, and advanced dashboards are not implemented. Ownership transfer, invitations, password reset, and MFA are not implemented. Subscription plans, billing, and payment processing are explicitly out of scope. Do not start the next milestone without explicit approval, and keep the repository small, deployable, and easy to review.

## Source of truth

- `docs/architecture.md` — scope, architecture, data rules
- `docs/roadmap.md` — milestones and MVP boundaries
- `README.md` — setup, run, test, deployment
- `AGENTS.md` — coding and security rules

If implementation and documentation disagree, stop and reconcile them rather than silently choosing one.

## Architecture

- Modular monolith in a monorepo.
- Frontend: Next.js App Router, TypeScript strict mode, Tailwind CSS, ESLint. Server components by default; add `"use client"` only when needed.
- Backend: FastAPI, Python 3.11, Pydantic. Keep routers thin; put business rules in services and data access in repositories as modules grow.
- Database: PostgreSQL on Supabase via SQLAlchemy 2.x and Psycopg 3.
- Migrations: Alembic. Never use `create_all()` as the production migration mechanism.
- Auth/storage: Supabase. The API verifies Supabase-issued JWTs; the web app uses `@supabase/ssr` for cookie sessions.
- ML: Pandas, NumPy, scikit-learn, XGBoost, SHAP (future).
- Agents: LangGraph with a provider-independent LLM adapter (future).
- Deployment: Vercel (web), Render (API), Supabase (managed services).
- Background jobs: inline first; Redis + RQ only when justified.
- Payments: simulated subscriptions first; Stripe test mode later.

Do not create empty placeholder modules for future features. Create a module only when it has working code and tests.

## UI design direction

Professional hospitality SaaS, close to Linear, Stripe, Vercel, and Mews: calm, dense, and precise rather than decorative. Use the light canvas `#F7F8FA`, white surfaces, deep slate `#172B36` for primary text, teal `#146B60` for primary actions and accents, `#64748B` for secondary text, and `#E2E8F0` for borders. Prefer flat surfaces, 1px borders, small radii, tabular numbers, and generous whitespace. Avoid gradients, glassmorphism, blobs, oversized cards, excessive pills, fake metrics, fake testimonials, and invented charts. Label planned features honestly, and never render placeholder numbers as real data.

## Repository layout

```text
apps/web          Next.js frontend
apps/api          FastAPI backend
apps/api/alembic  Database migrations
docs              Architecture and roadmap
scripts           Optional PowerShell developer helpers
.github           CI workflows
data              Small sample data; generated data is gitignored
```

## Coding conventions

- Prefer clarity over cleverness. Keep changes scoped to the current milestone.
- Do not add a dependency unless it solves a current problem.
- Use environment variables for configuration. Never hardcode credentials, API keys, or project URLs.
- Use LF line endings; `.gitattributes` enforces them.
- Use **Git Bash on Windows** as the preferred terminal. Write docs commands for Git Bash; keep PowerShell scripts optional.
- Create database engines lazily. Importing application modules must not open a database connection.
- Use request-scoped SQLAlchemy sessions with rollback and cleanup on error.
- Use `REVORA_DATABASE_URL` only for runtime requests and `REVORA_MIGRATION_DATABASE_URL` only for Alembic.
- Never import FastAPI into ML or agent modules; keep those layers framework-independent.

## Database and tenancy

- Runtime connections use `revora_runtime`, never `postgres` or a service role. The application verifies the login role and fails closed.
- Apply tenant identity at transaction scope with `SET LOCAL ROLE revora_app` and `set_config('app.current_user_id', ..., true)`.
- Use the Session Pooler (`5432`) or a direct connection. Do not use the transaction pooler (`6543`) for transaction-scoped role changes.
- Keep `revora_runtime` `NOINHERIT`. On PostgreSQL 16+ grant `revora_app` membership with `INHERIT FALSE, SET TRUE`.
- Create roles with `CREATE ROLE` safe defaults, never with superuser-class `ALTER ROLE` clauses. Validate existing roles via `pg_roles` and fail closed on privileged attributes.
- Reset `ROLE` and `app.current_user_id` when a pooled connection is checked out.
- Make trigger functions that write columns outside caller grants `SECURITY DEFINER` with a fixed `search_path`.
- Never log database URLs, passwords, tokens, or raw connection errors returned to clients.
- Bootstrap a new organization in one transaction: generate the UUID in Python, insert the profile and organization without `RETURNING`, insert the first owner membership, read the organization, then commit.

## Security requirements

- Tenant isolation is mandatory. Enforce it through authorization, database constraints, and PostgreSQL RLS.
- Never trust a client-provided organization ID; validate membership on every request.
- Return `404` for cross-tenant resources to avoid enumeration.
- Keep audit logs append-only. Validate uploads by size, type, and encoding.
- Never store integration API keys in plaintext; store a secure hash and a short prefix, show the key once, and scope it to one hotel's booking ingestion only.
- Make inbound booking events idempotent per hotel and event ID, serialize per-booking writes, ignore stale timestamps, and never let integration events overwrite ordinary CSV or synthetic imports.
- Keep the public `/demo` fully static and fixture-driven. It must not call private APIs, the database, training jobs, or the LLM, and must not read private data.
- Rate-limit external ingestion, the assistant, model training, and pricing generation with structured `429` responses. These are operational safeguards, not subscription entitlements.
- Do not log secrets, tokens, passwords, or guest PII.
- Keep the Supabase service-role key server-side only; do not use it for normal business requests.
- Escape CSV exports against formula injection. Rate-limit expensive endpoints.
- Never use wildcard CORS origins. Production allows only the exact deployed frontend origin.
- Enable and force RLS on application tables. Runtime table access requires both verified identity and RLS; do not grant table privileges directly to the login role.
- Avoid recursive RLS policies. Use schema-qualified `SECURITY DEFINER` helpers in the `app` schema with a fixed `search_path` and `EXECUTE` restricted to `revora_app`.
- Prevent self-elevation and admin-to-owner escalation through RLS and column-level grants.
- Revoke Supabase default grants from `anon`, `authenticated`, and `service_role` on application tables.
- Do not expose privileged database credentials to the frontend. Keep Supabase automatic API grants disabled unless a reviewed feature justifies them.
- RLS-governed operations must not leave an organization without an owner. Privileged roles or `auth.users` cascades can still do so; ownership transfer is deferred and not implemented.

## Local development

- Backend port **8001** (port 8000 can produce `WinError 10013`).
- Frontend ports **3000** or **3001**.
- Local API base URL: `http://127.0.0.1:8001`.
- Development CORS allows `http://localhost:3000` and `http://localhost:3001`. Add any other exact origin to `REVORA_CORS_ORIGINS` and restart the API.
- `apps/api/.env` and `apps/web/.env.local` are local-only and gitignored. Never read, print, commit, or request real secrets; use placeholders in `.env.example`.
- Backend Supabase variables: `REVORA_SUPABASE_URL`, `REVORA_DATABASE_URL`, `REVORA_MIGRATION_DATABASE_URL`, `REVORA_SUPABASE_JWT_AUDIENCE`, `REVORA_SUPABASE_JWT_ISSUER`.
- Frontend Supabase variables: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`.
- Do not set `REVORA_MIGRATION_DATABASE_URL` in the deployed API service.
- Do not execute cloud migrations without explicit user approval.
- Validate RLS against the development Supabase project with `apps/api/scripts/verify_tenant_isolation.py`. Never point local PostgreSQL integration tests at Supabase.

## Data and ML rules

- Distinguish `uploaded`, `synthetic`, `public_dataset`, and `simulated` data. Never mix synthetic and uploaded data silently.
- Do not fabricate ML performance or require a model to beat a baseline artificially. If it does not improve on the baseline, report that and use the baseline.
- Prevent data leakage: split by time, use only information available at the prediction origin, and fit preprocessing on training data only.
- Price elasticity is an explicit simulation assumption, not a learned causal fact.
- Do not assume historical bookings contain competitor pricing, room inventory, or causal price-response information.
- Distinguish realized historical occupancy, future booked occupancy, and forecast occupancy.
- Apply cancellation risk once to the correct base. Handle no-show fees separately from occupancy-based metrics.
- Use `UNIQUE NULLS NOT DISTINCT` or an equivalent expression index for nullable room-type uniqueness.
- Booking ingestion is append-only. Reject unknown CSV columns so PII is never silently accepted, bound upload size and rows, and make imports atomic.
- Prevent duplicate imports per hotel by file hash and duplicate bookings by external booking ID per hotel. Never overwrite an existing booking during import.
- Expand stays into room nights from arrival to departure. Realized metrics include `checked_in`/`checked_out`; booked metrics add `confirmed`; exclude cancelled and no-show stays from stay metrics.
- Copy currency from the hotel and reject mixed-currency aggregation. Lock the hotel currency after bookings exist.
- Replacing synthetic data must require explicit confirmation and delete only `synthetic_sample` imports/bookings, never uploaded rows.
- Forecast and cancellation models use only information available at the prediction origin. Never use target-day outcomes, status, or post-booking fields as features. Score only future confirmed bookings, exclude unresolved and no-show stays from training targets, and report metrics against a deterministic baseline.
- Select forecasting and cancellation models on validation metrics only; never let the held-out test window choose the model. Label evaluation methodology versions and preserve older runs rather than rewriting them.
- Pricing recommendations are deterministic and advisory. Separate existing reservations from incremental demand, apply cancellation risk only to existing reservations and only when the model passes a reliability gate, and compare baseline and recommended revenue under identical assumptions. Never claim guaranteed or empirically validated uplift.
- Store model versions with provenance, training cutoff, feature schema, metrics, and predictions. Persist artifacts under `REVORA_MODEL_ARTIFACT_DIR`; never deserialize a user upload. Serialize concurrent training per hotel and model kind.
- Core analytics, forecasting, and pricing must work when the LLM is unavailable.

## LLM and agent rules

- The LLM never invents prices, forecasts, occupancy, ADR, RevPAR, or financial metrics.
- Calculations happen in deterministic Python tools. The LLM may classify intent, choose allowlisted tools, and narrate structured evidence.
- Validate output against a strict schema. Prefer template-first explanations with numbers injected from evidence; reject numerically inconsistent text.
- No raw SQL generation, arbitrary code execution, or unapproved tool access.
- Require human approval before a recommendation becomes active. Store durable workflow state and reconstruct it on approval; do not rely on in-process LangGraph checkpoints for resume, and keep a failed resume from committing a partial pricing run.
- Log model, prompt version, token usage, cost, latency, and errors.

## Testing and workflow

- Backend: Pytest for health, version, structured errors, config, sessions, readiness, migrations, constraints, RLS, and future business logic.
- Frontend: ESLint, TypeScript check, production build.
- Add unit tests for metrics, pricing math, CSV parsing, and feature engineering as those modules appear.
- Add integration tests for tenant isolation, RLS, and authorization. Database integration tests require explicit opt-in and a local test database; never target Supabase.
- CORS tests cover each allowed local origin and at least one unauthorized origin.
- Keep `/health` independent of database availability. Test database rollback/cleanup, constraints, and RLS.
- Add ML leakage and reproducibility tests before claiming model quality. Add Playwright E2E tests for critical journeys.
- Every bug fix should include a regression test when practical.

Workflow:

1. Inspect the repository and read this file plus relevant docs.
2. Make the smallest coherent change for the current milestone.
3. Run backend tests and frontend lint, typecheck, and build.
4. Fix all errors before reporting completion.
5. Report files changed, commands run, and actual results.
6. Do not commit or push without explicit approval.
7. Do not create paid cloud resources or install external infrastructure without approval.
8. Do not execute cloud migrations or proceed to the next milestone without explicit approval.

## Definition of done for M1.1

- SQLAlchemy 2.x and Psycopg 3 configured through environment variables; lazy engines and request-scoped sessions.
- Supabase Session Pooler supported for runtime and migration connections.
- Reviewed Alembic migration for profiles, organizations, and memberships.
- `profiles` references `auth.users`; no passwords in application tables.
- Roles constrained to owner, admin, analyst, viewer.
- RLS enabled and forced; cross-tenant access, self-elevation, and admin-to-owner escalation blocked.
- Runtime access uses `revora_runtime` plus transaction-scoped `revora_app` identity.
- `/health` independent of the database; `/ready` reports connectivity without leaking details.
- Unit tests pass without PostgreSQL; integration tests opt-in and local-only.
- README, architecture, and roadmap document variables, migrations, schema, RLS, and limitations.
- No cloud migration without explicit approval.
