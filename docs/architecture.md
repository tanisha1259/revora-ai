# Revora AI — Architecture

Status: M1.1 database foundation, M1.2 authentication, M1.3 organization onboarding, M2 hotels, M3 CSV ingestion, the M4 revenue analytics slice, demand forecasting, cancellation prediction, constrained pricing optimization, the M7 agentic revenue assistant, M8 reservation management and inbound booking events, the public demo, and M9 production deployment are implemented.
Last updated: 2026-12-13.

## 1. Product scope

Revora AI is a multi-tenant B2B SaaS for hotel revenue intelligence: CSV booking ingestion, reservation management, inbound PMS booking events, occupancy/ADR/RevPAR metrics, demand forecasting, cancellation risk, constrained pricing recommendations, simulations, and human-approved agentic explanations. The LLM is optional; core analytics, forecasts, pricing, and approvals work without it.

Non-goals for the MVP: automatic rate pushing, outbound channel-manager synchronization, competitor scraping, real-time pricing, profit optimization without costs, CRM/marketing, mobile, SSO, and compliance certification.

## 2. Approved decisions

| Area | Choice |
|---|---|
| Architecture | Modular monolith in a monorepo |
| Frontend | Next.js App Router, TypeScript, Tailwind CSS, ESLint |
| Backend | Python 3.11, FastAPI, Pydantic |
| Database | PostgreSQL on Supabase, SQLAlchemy 2.x + Psycopg 3 |
| Migrations | Alembic (never `create_all()` in production) |
| Auth / storage | Supabase |
| ML | LightGBM, scikit-learn baselines, Pandas, NumPy, joblib |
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
- `modules/hotels/` — hotel models, validation, role-aware service
- `modules/bookings/` — canonical CSV validation, imports, synthetic sample, analytics, reservation management, audit history, and freshness
- `modules/integrations/` — hotel-scoped hashed credentials and inbound booking event processing
- `modules/forecasting/` — leakage-safe daily demand features, LightGBM training, recursive forecasts, run persistence
- `modules/cancellations/` — booking-time feature engineering, classification, calibration, future-booking risk scoring
- `modules/pricing/` — framework-independent constrained optimizer, revenue simulation, configuration and versioned run persistence
- `modules/agent/` — framework-independent LangGraph workflow, allowlisted tools, OpenAI-compatible adapter, conversations, durable state, and approvals
- `modules/ml/` — shared model-run locking, freshness checks, and artifact persistence
- `modules/system/` — health, version, readiness
- `api/routes/` — thin HTTP routers for system, auth, organizations, hotels, bookings, reservations, integrations, analytics, forecasting, cancellations, pricing, and the agent
- `api/deps.py` — verified-user and RLS-scoped session dependencies, including the API-key integration context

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
| `GET/POST /hotels`, `GET/PATCH /hotels/{id}` | Tenant-scoped hotel list, create, read, and edit; owners/admins manage, all members read |
| `GET /hotels/{id}/bookings` | Paginated canonical bookings, newest arrival first (15 per page in the UI) |
| `POST /hotels/{id}/bookings/preview` | Validates a CSV and counts new, duplicate, and invalid rows without writing |
| `POST /hotels/{id}/bookings/import` | Atomically imports valid rows, rejecting duplicate files and bookings |
| `GET /hotels/{id}/bookings/imports` | Import provenance, source, data label, and duplicate counts |
| `GET /hotels/{id}/bookings/sample.csv` | Downloads the labelled synthetic dataset |
| `POST /hotels/{id}/bookings/sample` | Imports the labelled synthetic dataset |
| `POST /hotels/{id}/bookings/synthetic/replace` | Confirms and replaces only synthetic-sample imports and bookings |
| `GET /hotels/{id}/reservations` | Paginated reservations with search, status, and arrival-date filters |
| `POST /hotels/{id}/reservations` | Owner/admin creates a manual reservation with canonical validation |
| `GET/PATCH /hotels/{id}/reservations/{reservation_id}` | Detail with audit history; owner/admin edits non-terminal reservations |
| `POST /hotels/{id}/reservations/{reservation_id}/cancel` | Owner/admin cancels and preserves history |
| `GET /hotels/{id}/integrations/credentials` | Owner/admin lists credential names, prefixes, timestamps, and revocation state |
| `POST /hotels/{id}/integrations/credentials` | Owner/admin creates a hashed key; plaintext is returned once |
| `POST /hotels/{id}/integrations/credentials/{credential_id}/revoke` | Owner/admin revokes a credential immediately |
| `GET /hotels/{id}/integrations/events` | Owner/admin event history and last successful sync |
| `POST /integrations/bookings/events` | API-key ingestion of a versioned booking event |
| `GET /analytics/freshness` | Compares latest booking changes with stored forecast, cancellation, and pricing runs |
| `GET /bookings/template.csv` | Downloads the canonical CSV header |
| `GET /analytics` | Realized and booked occupancy, ADR, RevPAR, revenue, trends, breakdowns, and data labels |
| `POST /hotels/{id}/forecast/train` | Owner/admin trains a demand model and stores a new version |
| `GET /hotels/{id}/forecast` | Latest forecast sliced to a 7–90 day horizon, with history, intervals, and metrics |
| `POST /hotels/{id}/cancellation/train` | Owner/admin trains a cancellation model and scores eligible future bookings |
| `GET /hotels/{id}/cancellation` | Latest risk scores with optional level filter, pagination, distribution, bands, and evidence |
| `GET /hotels/{id}/pricing` | Saved constraints and the latest recommendation run for a 7/14/30/90-day horizon |
| `PUT /hotels/{id}/pricing/config` | Owner/admin saves pricing constraints |
| `POST /hotels/{id}/pricing/recommendations` | Owner/admin generates a deterministic, capacity-constrained run |
| `GET /hotels/{id}/pricing/scenarios` | Compares strategies on a common forecast-centre demand base |
| `GET /hotels/{id}/agent/status` | Provider status and the guided-versus-LLM mode |
| `GET /hotels/{id}/agent/conversations` | Lists the caller's conversations for the hotel |
| `GET /hotels/{id}/agent/conversations/{conversation_id}` | Messages, evidence, tool runs, and approval history |
| `POST /hotels/{id}/agent/query` | Runs the bounded workflow and returns a grounded answer or proposal |
| `GET /hotels/{id}/agent/approvals` | Recent approval history |
| `POST /hotels/{id}/agent/approvals/{approval_id}/decision` | Owner/admin approves or rejects a proposed pricing generation |

The frontend onboarding flow creates the first organization, then redirects to `/dashboard`. The dashboard fetches `/me` on the server with the SSR access token. Overview, Hotels, hotel detail, Analytics, Forecasting, Cancellation Risk, Pricing, and AI Insights are functional; AI Insights shows the assistant's provider mode and never invents metrics.

### Booking integration events

`POST /integrations/bookings/events` accepts versioned `booking.created`, `booking.updated`, and `booking.cancelled` events authenticated with a hotel-scoped `X-Integration-Key`. The credential is shown once, stored only as a SHA-256 hash plus prefix, limited to booking ingestion for one hotel, and revocable immediately.

Events require `event_id`, `event_type`, `event_timestamp`, `source`, `external_booking_id`, `booking_date`, `arrival_date`, `departure_date`, `status`, `room_quantity`, `adr`, `market_segment`, `room_type`, and `channel`. Responses are `processed`, `duplicate`, `stale`, or `rejected`. Duplicate event IDs are scoped per hotel, older timestamps are ignored, updates may arrive before creates, and advisory plus row locks serialize per-booking writes. Integration events never overwrite ordinary CSV or synthetic imports; those return `rejected` and remain in event history. The full JSON example and local simulator command are in the [development guide](development.md#reservation-and-integration-api).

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

API-key ingestion uses a separate transaction-local identity. The presented key is hashed and resolved through `app.resolve_integration_credential(text)`, a `SECURITY DEFINER` helper granted only to `revora_app`. The transaction then sets:

```sql
SET LOCAL ROLE revora_app;
SELECT set_config('app.integration_credential_id', '<resolved-credential-uuid>', true);
```

RLS helpers verify the credential's hotel and organization on every statement, so the key can touch only its hotel's bookings, audit rows, event rows, and last-used timestamp. It cannot read analytics, model runs, agent data, account records, or another hotel. Pooled connections reset both identity settings on checkout.

Helper functions in the `app` schema are `SECURITY DEFINER`, schema-qualified, pinned to `search_path = public, pg_temp`, and executable only by `revora_app`. Column-level grants prevent the runtime role from changing IDs, timestamps, or ownership columns.

Policy summary:

- `profiles`: read own profile and profiles in shared organizations; insert/update own profile only.
- `organizations`: members read their organizations; creators create with themselves as creator; owners/admins update the name.
- `organization_memberships`: members read; owners manage any membership; admins manage analyst/viewer memberships; users cannot change their own role; admins cannot grant owner/admin.
- `hotels`: members read; owners/admins insert (with `created_by = app.current_user_id()`) and update. Organization and creator columns are not updatable.
- `booking_imports`: members read; owners/admins/analysts insert with their own profile as `imported_by`; rows are append-only. Owners/admins can delete only `synthetic_sample` rows.
- `bookings`: members read; owners/admins/analysts insert ordinary imports only when the hotel and import belong to the same organization; owners/admins also insert manual reservations; the resolved integration credential can insert only `source = 'integration'` rows for its hotel. Updates require owner/admin management or the matching integration credential. Imported CSV and synthetic rows are never updated by integration events. Owners/admins can delete only bookings whose import is a `synthetic_sample`.
- `booking_audit_log`: members read; owners/admins insert user-attributed changes, and the resolved integration credential inserts API-key-attributed changes for its hotel. Rows are append-only.
- `integration_credentials`: owners/admins read, insert, and revoke; the matching credential can update only `last_used_at`. Only a SHA-256 hash and prefix are stored.
- `integration_events`: owners/admins read event history; the resolved credential inserts its own hotel's events. A unique `(hotel_id, event_id)` constraint provides idempotency.
- `demand_model_runs`, `cancellation_model_runs`: members read; owners/admins insert with `trained_by = app.current_user_id()` and a hotel in the same organization. Rows are append-only and store metrics, feature schema, predictions, provenance, and an artifact path.
- `pricing_configs`: members read; owners/admins insert/update with `updated_by = app.current_user_id()` and a hotel in the same organization. One row per hotel.
- `pricing_recommendation_runs`: members read; owners/admins insert with `created_by = app.current_user_id()` and a hotel in the same organization. Rows are append-only and store constraints, provenance, summary, daily recommendations, sensitivity, common-scenario comparison, assumptions, warnings, and data labels.
- `agent_conversations`, `agent_messages`, `agent_runs`: members read their own conversations and insert messages/runs scoped to a hotel and conversation in the same organization; messages and tool results are treated as untrusted display data.
- `agent_workflow_states`: durable per-run LangGraph state for approval resume, with updates limited to `stage` and `state`.
- `agent_approvals`: members read; proposals persist the exact action and immutable parameter hash. Only status, decider, decision time, executed run, result, and error columns are updatable; the runtime role cannot rewrite the approved parameters.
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

Canonical booking fields are `booking_id`, `booking_date`, `arrival_date`, `departure_date`, `status` (`confirmed`, `checked_in`, `checked_out`, `cancelled`, `no_show`), `room_quantity`, `adr`, `market_segment`, `room_type`, and `channel`. Unknown CSV columns are rejected so guest PII is never silently accepted.

Stays expand to room nights from arrival to departure. A booking contributes `room_quantity × nights` and `ADR × room_quantity × nights` to each stay date. Realized metrics include `checked_in` and `checked_out` nights that have already occurred; future and current-night room nights count as booked only. Booked metrics add `confirmed`. Cancelled and no-show stays are excluded from both. Stays are clipped to the reporting range, and booking volume counts arrivals inside it.

Every file is hashed with SHA-256 and a hotel cannot import the same file twice. Booking IDs are unique per hotel; existing IDs are skipped during import, and duplicate IDs inside one file fail validation. Imports are atomic: either the provenance record and all new bookings commit, or nothing does. Replacing the synthetic sample deletes only `synthetic_sample` imports and bookings, then imports a fresh currency- and capacity-aware sample in bounded batches; uploaded rows are never selected. Database failures log a sanitized stage and SQLSTATE while still returning `503`.

Booking currency is copied from the hotel and cannot change after bookings exist. Analytics rejects mixed currencies rather than aggregating them. Room capacity is the current capacity for every reporting date; inventory history is not modeled yet.

Every dataset and derived output carries `data_origin`: `uploaded`, `synthetic`, `public_dataset`, or `simulated`. Never mix synthetic and uploaded data silently. Derived rows inherit their source origin; the UI labels synthetic, uploaded, and mixed outputs on Analytics and Overview; the public demo is read-only and synthetic. The bundled sample is generated deterministically with seasonality, cancellations, currency-aware rates, and capacity-aware demand, and is marked `synthetic` in import history.

Use `UNIQUE NULLS NOT DISTINCT` (or an equivalent expression index) for nullable room-type uniqueness, so hotel-level rows cannot duplicate.

## 6. ML and agent plans

Forecasting uses daily net rooms sold per hotel, with seasonal-naive baselines and a gradient-boosted model with widening interval bounds. Evaluation uses chronological validation and test windows; model selection uses validation WAPE only, and a bounded rolling-origin recursive backtest re-forecasts short windows to check multi-step behaviour when history allows. A model is used only if it beats the baseline on validation; otherwise report and use the baseline honestly.

Cancellation prediction uses calibrated logistic regression and LightGBM with only information available at prediction time. Forbidden features include final cancellation status, cancellation date, and post-booking outcomes. Model selection uses validation PR-AUC only; test precision, recall, F1, ROC-AUC, PR-AUC, and Brier calibration are reported without selecting the model.

Pricing is deterministic:

```text
demand_multiplier = (candidate_price / reference_rate) ^ (-elasticity)
incremental_base = strategy_demand − existing_expected_rooms
expected_rooms = min(incremental_base × demand_multiplier, capacity − existing_expected_rooms)
expected_revenue = existing_fixed_revenue + candidate_price × expected_rooms
```

Existing confirmed reservations are never repriced; only incremental demand is priced, so forecasts and existing reservations are not double-counted. Forecast demand is already net of historical cancellations; cancellation probabilities are applied only to existing reservations and only when the model passes a ROC-AUC and Brier skill reliability gate. Candidate prices are bounded by configured floors, ceilings, and maximum daily change, evaluated deterministically, and compared with the reference-rate baseline under identical assumptions. Strategies select the forecast point, lower, or upper bound and the allowed share of the change cap. Elasticity is an explicit simulation assumption, not a learned causal fact. Full evidence, sensitivity scenarios, assumptions, and warnings are stored; the reference rate is held when no candidate improves the baseline by the strategy threshold.

Leakage prevention: split by time, use only information available at the prediction origin, fit preprocessing on training data only, and never use future ADR, inventory, or cancellation outcomes.

LangGraph is the bounded assistant workflow:

```text
load_context → plan_tools → execute_tools → (follow-up or synthesize)
→ propose_action (optional) → await_human_approval → execute_action → persist
```

The graph runs in-request. Interactive runs use LangGraph's in-process `InMemorySaver` with an allowlist-only serializer, so native checkpoints are **not** durable across process restarts. Durable resume is application-level: `agent_workflow_states` stores the structured `AgentState`, and on approval the service reconstructs that state, builds a fresh non-interactive graph, and executes the immutable approved parameters. Native LangGraph checkpoint restoration is therefore not relied on for approvals. Tools are typed and allowlisted, and they reuse existing analytics, forecasting, cancellation, and pricing services instead of duplicating HTTP calls. The LLM may classify intent, choose tools, and narrate structured evidence; it never invents numbers, generates SQL, or executes arbitrary code. Numeric claims are checked against tool evidence before display. Read-only analysis needs no approval; pricing generation is first stored as a pending proposal and resumes only after an owner or admin approves, revalidating authorization, model freshness, and constraints. Approvals bind an immutable parameter hash and cannot be replayed. Resume runs inside a savepoint so a failed workflow cannot commit a partial pricing run. If no OpenAI-compatible provider is configured, the deterministic guided mode runs and is labelled as not LLM-powered. Logs store model, prompt version, token usage, and latency; prompts exclude secrets, booking-level identifiers, and guest PII.

## 7. API and deployment

Business endpoints currently use unprefixed paths such as `/hotels` and `/analytics`; moving them under `/v1` is deferred until the public API stabilizes. System endpoints are `/health`, `/version`, and `/ready`. Responses are JSON with structured errors:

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

### Production deployment contract

The repository is deployment-ready but not deployed by these files. `render.yaml` defines the API blueprint; the Vercel project is configured in the dashboard because the Next.js app is a member of an npm workspace.

- **API process:** Python 3.11, one Uvicorn worker, bound to `0.0.0.0:$PORT`, with `--proxy-headers` and forwarded-IP trust so client IPs reach the rate limiter. Render health-checks `/health` (liveness), never `/ready`, so a database outage does not trigger restart loops.
- **Configuration:** `Settings` validates production at import time and fails closed. Production requires a runtime database URL, JWT verification material, TLS (`sslmode` of `require`, `verify-ca`, or `verify-full`), and at least one exact HTTPS CORS origin. Local, plain-HTTP, wildcard, and path-bearing origins are rejected, and Supabase/JWKS/LLM base URLs must use HTTPS. Error messages name variables, never values.
- **Startup isolation:** configuration is lazy; importing the app does not open a database connection. `/health` remains database-independent while `/ready` reports connectivity with a generic error.
- **Artifact persistence:** database model runs store metrics, provenance, training cutoffs, schemas, and predictions, and pricing reads its forecast from the stored run. Joblib artifacts are written under `REVORA_MODEL_ARTIFACT_DIR` for provenance only and are not loaded to serve requests. On an ephemeral free-tier filesystem the files disappear after a restart, while `load_artifact` still rejects paths outside the configured root, so no untrusted artifact is deserialized. Model outputs therefore survive restarts without privileged storage; retraining is only needed for a fresh model version.
- **Database connections:** a small pool sized for the free tier, connect and pool timeouts, pre-ping, and connection recycling. Runtime uses the Session Pooler on `5432`; migration credentials never enter the API service.
- **External failures:** LLM calls are time-bounded and degrade to the deterministic guided assistant; the frontend retries safe `GET` requests with a bounded timeout and shows a retryable message during cold starts. The public `/demo` stays static and independent of the API.
- **Migration policy:** Alembic runs from a trusted environment with `REVORA_MIGRATION_DATABASE_URL`, after review and with approval. It is not a Render pre-deploy step on the free tier.

## 8. Security baseline

- Environment variables only; no credentials or secrets in source control.
- JWT verification, membership checks, RLS, and application-level tenant scoping.
- Least-privilege runtime role; privileged migration connection kept separate.
- Append-only audit logs; upload validation by size, type, and encoding.
- Rate-limit expensive endpoints; escape CSV exports against formula injection.
- No guest PII in prompts or logs.
- Validate LLM output against a strict schema and reject numerically inconsistent text.
- Dependency and secret scanning in CI.

## 9. Current boundaries (M1–M9)

Included: database configuration, lazy sessions, Session Pooler support, Alembic, tenancy/hotel/booking/model-run/agent/integration tables, RLS, least-privilege roles, transaction-scoped identity, `/ready`, Supabase email/password auth with SSR sessions, JWT verification, `/me`, organization create/list, membership listing, onboarding, hotel CRUD, CSV preview/import with duplicate protection, the labelled synthetic sample, realized and booked revenue analytics, LightGBM demand and cancellation models with deterministic baselines, constrained deterministic pricing recommendations with versioned runs and common-scenario comparison, the LangGraph revenue assistant with allowlisted tools, evidence citations, deterministic guided fallback, durable conversations, and owner/admin-approved pricing generation, stored model versions, the protected dashboard shell, reservation management with audit history, versioned API-key booking ingestion with idempotency and ordering safeguards, hashed hotel credentials, freshness indicators, operational rate limits, the public synthetic demo, fail-fast production configuration, a Render Blueprint, a Vercel-ready Next.js build, deployment documentation, unit tests, prepared local integration tests, and documentation.

Excluded: ownership transfer, invitations, password reset, MFA, room types, pricing policies, automatic rate pushing, billing, and subscriptions. The analytics slice is limited to deterministic metrics, trends, and breakdowns; data-quality exception workflows are not implemented. Forecasting is constrained by realized in-house history, cancellation probabilities are historical estimates rather than guest intent or financial guarantees, and pricing uplift is a simulation assumption rather than validated causal impact. The assistant never modifies external rates and executes only the single approved pricing-generation action. Rate limits are process-local safeguards, not entitlements; multi-instance deployments need a shared store. The public demo is fixture-only and never calls private services.
