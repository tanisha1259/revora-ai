# Revora AI — Agent Instructions

This file is the persistent source of truth for coding agents working in this repository. Read it before changing code. If it conflicts with a direct user instruction, ask the user before proceeding.

## Project identity

- Product: **Revora AI**
- Repository: **revora-ai**
- Product category: multi-tenant B2B SaaS for hotel revenue intelligence and optimization
- Tagline: **Predict demand. Optimize pricing. Maximize revenue.**
- Primary users: hotel owners/GMs, revenue managers, analysts, and read-only viewers

## Current milestone

**M1.1 — Database foundation and Supabase integration.**

The M1.1 database foundation includes `profiles`, `organizations`, `organization_memberships`, Alembic migrations, RLS, and a least-privilege runtime database role. Registration, login, JWT verification, organization onboarding APIs, hotel management, ML, pricing, LangGraph, billing, and advanced dashboards are not implemented yet.

Do not start M1.2 until the user approves it. Keep the repository small, deployable, and easy to review.

## Source of truth

- `docs/architecture.md` — approved scope, architecture, data rules, and corrections
- `docs/roadmap.md` — milestone plan and MVP boundaries
- `README.md` — setup, run, test, and deployment instructions
- `AGENTS.md` — coding rules for agents

If implementation and documentation disagree, stop and reconcile them rather than silently choosing one.

## Architecture

- Modular monolith inside a monorepo.
- Frontend: Next.js App Router, TypeScript, Tailwind CSS, ESLint.
- Backend: FastAPI, Python 3.11, Pydantic.
- Database: PostgreSQL on Supabase through SQLAlchemy 2.x and Psycopg 3.
- Migrations: Alembic. Never use `create_all()` as the production migration mechanism.
- Auth and storage: Supabase (auth implementation starts in M1.2).
- ML: Pandas, NumPy, scikit-learn, XGBoost, SHAP (future milestones).
- Agentic workflows: LangGraph with a provider-independent LLM adapter (future milestone).
- Deployment: Vercel for the web app, Render for the API, Supabase for managed services.
- Background jobs: inline first; Redis + RQ only when justified.
- Payments: simulated subscriptions first; Stripe test mode later.

## Repository layout

```text
apps/web        Next.js frontend
apps/api        FastAPI backend
apps/api/alembic  Database migrations
docs            Architecture and roadmap
scripts         Optional PowerShell developer helpers
.github         CI workflows
data            Small sample data; generated data is gitignored
```

Do not create empty placeholder modules for every future feature. Create a module only when it has working code and tests.

## Coding conventions

### General

- Prefer clarity over cleverness.
- Keep changes scoped to the current milestone.
- Do not add a dependency unless it solves a current problem.
- Use environment variables for configuration. Never hardcode credentials, API keys, or project URLs.
- Use LF line endings; `.gitattributes` enforces them.
- Use **Git Bash on Windows** as the preferred development terminal.
- Write documentation commands for Git Bash. Keep PowerShell scripts as optional helpers, not the primary workflow.

### Frontend

- TypeScript strict mode.
- Next.js App Router and server components by default.
- Add `"use client"` only when browser APIs, state, or effects are required.
- Use Tailwind utility classes and small, readable components.
- Do not introduce a state-management library until local state and server data are insufficient.
- Keep API base URLs configurable through `NEXT_PUBLIC_API_BASE_URL`.
- Avoid invented customers, testimonials, financial results, or model-performance claims.

### Backend

- Keep routers thin: HTTP concerns only.
- Put business rules in services and data access in repositories as modules grow.
- Use Pydantic models for request and response contracts.
- Use structured error responses with a stable error shape and request ID.
- Configure logging centrally.
- Do not import FastAPI into ML or agent modules; keep those layers framework-independent.
- Create database engines lazily. Importing application modules must not open a database connection.
- Use request-scoped SQLAlchemy sessions with rollback and cleanup on error.
- Use `REVORA_DATABASE_URL` only for runtime requests and `REVORA_MIGRATION_DATABASE_URL` only for Alembic.
- The runtime connection must use `revora_runtime`, not `postgres` or a service role. The application verifies the login role and fails closed.
- Apply tenant identity at transaction scope with `SET LOCAL ROLE revora_app` and `set_config('app.current_user_id', ..., true)`.
- Use the Session Pooler (`5432`) or a direct connection for runtime traffic. Do not use the transaction pooler (`6543`) for transaction-scoped role changes.
- Keep `revora_runtime` `NOINHERIT`. On PostgreSQL 16+ grant `revora_app` membership with `INHERIT FALSE, SET TRUE`.
- Create `revora_app` and `revora_runtime` with `CREATE ROLE` safe defaults, never with superuser-class `ALTER ROLE` clauses (`NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOBYPASSRLS`). Supabase's `postgres` role has `CREATEROLE` but is not a true superuser. Validate existing role attributes through `pg_roles` and fail closed on privileged attributes.
- Reset `ROLE` and `app.current_user_id` when a pooled connection is checked out.
- Make trigger functions that write columns outside the caller's column grants `SECURITY DEFINER` with a fixed `search_path`.
- Never log database URLs, passwords, tokens, or raw connection errors returned to clients.

## Security requirements

- Tenant isolation is mandatory from the authentication milestone onward.
- Enforce isolation through authorization, database constraints, and PostgreSQL RLS.
- Never trust a client-provided organization ID; validate membership on every request.
- Return `404` for cross-tenant resources to avoid enumeration.
- Keep audit logs append-only.
- Validate file uploads by size, type, and encoding.
- Do not log secrets, tokens, passwords, or guest PII.
- Keep the Supabase service-role key server-side only.
- Do not use the service role for normal business requests.
- Escape CSV exports against formula injection.
- Rate-limit expensive endpoints.
- Never use wildcard CORS origins. Configure explicit origins.
- Keep production CORS restricted to the deployed frontend origin.
- Enable and force RLS on application tables.
- Runtime table access must require both a verified identity and RLS. Do not grant table privileges to the login role directly.
- Avoid recursive RLS policies. Use security-definer helper functions in the `app` schema for membership checks.
- Security-definer functions must be schema-qualified, use a fixed `search_path`, and restrict `EXECUTE` to the application role.
- Prevent self-elevation and admin-to-owner escalation through RLS and column-level grants.
- Revoke Supabase default grants from `anon`, `authenticated`, and `service_role` on application tables.
- Do not expose privileged database credentials to the frontend.
- Keep Supabase automatic API grants disabled unless a reviewed feature explicitly justifies them.
- Treat RLS as defense in depth; still validate membership and authorization in the backend.
- Cross-tenant resources must return `404`.
- RLS-governed operations must not leave an organization without an owner. The initial migration includes a last-owner guard for `revora_app` operations, including concurrent owner removals. A privileged role or `auth.users` cascade can still leave an organization ownerless; implement an ownership-transfer flow in M1.2/M1.3.

## Local development environment

- Git Bash is the preferred terminal on Windows.
- Backend local port: **8001**. Port 8000 can produce `WinError 10013` on Windows.
- Frontend local ports: **3000** or **3001** when 3000 is occupied.
- Local frontend API base URL: `http://127.0.0.1:8001`.
- Development CORS must allow `http://localhost:3000` and `http://localhost:3001`.
- If another frontend port is used, add that exact origin to `REVORA_CORS_ORIGINS` and restart the API.
- `apps/api/.env` and `apps/web/.env.local` are local-only and gitignored.
- Production must set `REVORA_CORS_ORIGINS` to the exact deployed frontend origin.
- Supabase runtime and migration URLs use the Session Pooler host and port `5432`. Runtime username: `revora_runtime.<project-ref>`. Migration username: `postgres.<project-ref>`.
- Backend Supabase variables: `REVORA_SUPABASE_URL`, `REVORA_DATABASE_URL`, `REVORA_MIGRATION_DATABASE_URL`, `REVORA_SUPABASE_JWT_AUDIENCE`, `REVORA_SUPABASE_JWT_ISSUER`.
- Frontend Supabase variables: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`.
- Never read, print, commit, or request real secret values. Use placeholders in `.env.example`.
- Do not set `REVORA_MIGRATION_DATABASE_URL` in the deployed API service. Run migrations from a separate trusted environment.
- Do not execute migrations against the cloud database without explicit user approval.
- Validate RLS against the development Supabase project with `apps/api/scripts/verify_tenant_isolation.py`. Never point the local PostgreSQL integration tests at Supabase.

## Data and ML rules

- Distinguish clearly between `uploaded`, `synthetic`, `public_dataset`, and `simulated` data.
- Never mix synthetic and uploaded data silently.
- Do not fabricate ML performance or require a model to beat a baseline artificially. If a model does not improve on the baseline, report that honestly and use the baseline.
- Prevent data leakage: split by time, use only information available at the prediction origin, and fit preprocessing on training data only.
- Price elasticity is an explicit simulation assumption, not a learned causal fact.
- Do not assume historical bookings contain competitor pricing, room inventory, or causal price-response information.
- Distinguish realized historical occupancy, future booked occupancy, and forecast occupancy.
- Do not double-count cancellation risk. Apply it once to the correct base.
- Handle no-show fees separately from occupancy-based room metrics.
- Persist pending pricing recommendations before a human-approval interrupt.
- Use `UNIQUE NULLS NOT DISTINCT` or an equivalent expression index for nullable room-type uniqueness in PostgreSQL.
- Core analytics, forecasting, and pricing must work when the LLM is unavailable.

## LLM and agent rules

- The LLM never invents prices, forecasts, occupancy, ADR, RevPAR, or financial metrics.
- Calculations happen in deterministic Python tools.
- The LLM may classify intent, choose allowlisted tools, and narrate structured evidence.
- Validate LLM output against a strict schema.
- Prefer template-first explanations with numbers injected from evidence.
- Reject or replace LLM text that is numerically inconsistent with the evidence.
- No raw SQL generation, arbitrary code execution, or unapproved tool access.
- Human approval is required before a recommendation becomes active.
- Log model, prompt version, token usage, cost, latency, and errors.

## Testing requirements

- Backend: Pytest tests for health, version, structured errors, and future business logic.
- Frontend: ESLint, TypeScript check, and production build.
- Add unit tests for metrics, pricing math, CSV parsing, and feature engineering as those modules appear.
- Add integration tests for tenant isolation, RLS, and authorization.
- Database integration tests must require an explicit opt-in and a local test database. They must never target the Supabase cloud project.
- CORS tests must cover each allowed local origin and at least one unauthorized origin.
- Test database configuration, session rollback/cleanup, readiness behavior, constraints, and RLS policies.
- Keep `/health` independent of database availability and test that independence.
- Add ML leakage and reproducibility tests before claiming model quality.
- Add Playwright end-to-end tests for critical user journeys.
- Every bug fix should include a regression test when practical.

## Development workflow

1. Inspect the repository and read this file plus the relevant docs.
2. Make the smallest coherent change for the current milestone.
3. Run backend tests and frontend lint, typecheck, and build.
4. Fix all errors before reporting completion.
5. Report files changed, commands run, and actual results.
6. Do not commit or push without explicit user approval.
7. Do not create paid cloud resources.
8. Do not install external infrastructure such as Docker, Redis, or PostgreSQL unless the user approves it.
9. Do not execute cloud database migrations without explicit approval.
10. Do not proceed to the next milestone without explicit approval.

## Definition of done for M0

- Monorepo exists with `apps/web`, `apps/api`, `docs`, `scripts`, and `.github/workflows`.
- Landing page is responsive, professional, and contains no invented business claims.
- Backend exposes `GET /health` and `GET /version`.
- Frontend shows live backend connectivity.
- Structured backend errors and basic logging exist.
- Development CORS allows both local frontend ports and rejects unauthorized origins.
- Tests, lint, typecheck, and build pass.
- README and Git Bash instructions are accurate, including port conflict workarounds.

## Definition of done for M1.1

- SQLAlchemy 2.x and Psycopg 3 are configured through environment variables.
- Database engines and sessions are lazy and request-scoped; imports open no connections.
- Supabase Session Pooler URLs are supported for runtime and migration connections.
- Alembic has a reviewed initial migration for profiles, organizations, and memberships.
- `profiles` references Supabase `auth.users` and stores no passwords.
- Roles are constrained to owner, admin, analyst, and viewer.
- RLS is enabled and forced on all three tables.
- Runtime access uses `revora_runtime` plus transaction-scoped `revora_app` identity.
- Cross-tenant access, self-elevation, and admin-to-owner escalation are blocked by policies.
- `/health` is independent of the database; `/ready` reports database connectivity without leaking details.
- Unit tests pass without PostgreSQL; integration tests are opt-in and local-only.
- README, architecture, and this file document environment variables, migrations, schema, RLS, and limitations.
- No cloud migration is executed without explicit approval.
