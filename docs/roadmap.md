# Revora AI — Roadmap

Status: M1.1 database foundation is complete and live-verified. M1.2 authentication, M1.3 organization onboarding, M2 hotels, M3 CSV ingestion, the deterministic M4 analytics slice, demand forecasting, cancellation prediction, constrained pricing optimization, the M7 agentic assistant, M8 live booking integration and public demo, and M9 production readiness are implemented. Ownership transfer and approvals remain open.
Target: functional MVP in roughly 30 days, with a minimal deployment early.

## Guiding rules

- Ship a working slice early rather than waiting for every feature.
- Keep the modular monolith; add infrastructure only when a feature requires it.
- Do not fabricate model performance or business results.
- Keep the LLM optional and all calculations deterministic.
- Every milestone leaves the repository runnable and tested.

## Milestones

| Milestone | Scope | Exit criteria |
|---|---|---|
| M0 | Foundation | Monorepo, landing page, health/version API, tests, CI, docs |
| M1.1 | Database foundation | Tables, Alembic, roles, RLS, readiness, tests |
| M1.2 | Auth and tenancy | Supabase auth, JWT verification, onboarding, memberships, ownership transfer |
| M2 | Hotels | Hotel CRUD, room capacity, currency, timezone, role-based access |
| M3 | CSV ingestion | Upload, validate, preview, commit, error report, idempotency |
| M4 | Analytics | Daily metrics, occupancy/ADR/RevPAR, dashboard, data quality |
| M5 | Forecasting | Baselines, trained model, rolling-origin backtest, intervals, UI |
| M6 | Pricing | Constrained optimizer, simulations, recommendations, scenarios, audit |
| M7 | Agentic AI | LangGraph workflow, assistant, provider adapter, approvals, fallback |
| M8 | Live booking integration and public demo | Reservation management, API-key booking events, hashed credentials, freshness, rate limits, `/demo` |
| M9 | Production deployment and hardening | Security review, E2E, performance, deployment, operational verification |

M2 and M3 are complete, including the deterministic M4 metrics slice: stay expansion, realized versus booked revenue, daily/monthly trends, segment and channel breakdowns, and the Analytics UI. The forecasting and cancellation slices are implemented: leakage-safe LightGBM models, chronological baselines, validation-only model selection, stored model versions, forecasts with intervals, a bounded recursive backtest, and future-booking risk scores with pagination. The constrained pricing optimizer, simulations, common-scenario comparison, and recommendation UI are implemented as advisory output; human approval is limited to generating pricing runs, and pricing policies and room types remain open. The M7 assistant is implemented with a bounded LangGraph workflow, allowlisted tools, evidence citations, durable conversations, a deterministic guided fallback, and owner/admin approval before a pricing run is generated. Forecast, cancellation, pricing, and assistant evidence reflects synthetic or sample history and is not a live accuracy or uplift claim.

M8 is implemented: reservation management with valid status transitions and append-only audit history; versioned inbound booking events with idempotency, duplicate protection, stale-event handling, advisory and row locks, and structured outcomes; hotel-scoped hashed credentials shown once and revocable; freshness indicators; process-local operational rate limits; and a public `/demo` that uses bundled synthetic fixtures only. Subscription plans, billing, and payment processing are explicitly out of scope and deferred.

M9 is implemented as deployment readiness, not an executed deployment: fail-fast production configuration with HTTPS-only, exact-origin CORS and required TLS; a Render Blueprint using a single worker, `/health` liveness, and free-tier pool settings; documented Vercel workspace, Supabase Auth URL, migration, smoke-test, rollback, and troubleshooting steps; and frontend timeout/retry handling for cold starts. Model runs and predictions persist in PostgreSQL, so ephemeral joblib artifacts on a free-tier disk do not break serving. No cloud resource, migration, or secret was created or changed. `render.yaml` and the Vercel dashboard configuration must be applied explicitly before calling the application deployed.

## 30-day outline

- **Week 1:** M0, early deployment, M1.1 database foundation, M1.2 auth/onboarding, M2 hotels.
- **Week 2:** M3 CSV ingestion, synthetic demo data, M4 metrics/dashboard; deploy the first analytics slice.
- **Week 3:** evaluate public datasets, M5 forecasting, cancellation risk.
- **Week 4:** M6 pricing, M7 agent workflow and approvals, M8 billing, M9 hardening and public demo.

Deploy after M0 and again after M4. Do not wait for ML to validate Vercel/Render, CORS, environment variables, health checks, and logs.

## MVP boundaries

Included: authentication and roles, hotel onboarding, CSV ingestion, revenue analytics, forecasting, cancellation risk, constrained pricing, simulations, explainable recommendations, LangGraph review, AI assistant, human approval, multi-tenant isolation, simulated subscriptions, audit logs, and a public read-only synthetic demo.

Deferred: PMS/channel-manager integration, automatic rate pushing, competitor rate shopping, causal price experiments, profit optimization, mobile, SSO, real payments, and multi-region high availability.

## Dataset strategy

Evaluate public forecasting datasets for daily or booking-level dates, enough history for seasonality, a defensible occupancy denominator, a documented license, and no claim of competitor pricing or causal elasticity. If none is suitable, use clearly labelled synthetic data. Cancellation uses a suitable public booking dataset plus labelled synthetic data. Pricing elasticity remains an explicit assumption, never causal evidence.

## Risks and mitigations

| Risk | Mitigation |
|---|---|
| Ambitious 30-day scope | Ship early; keep M8/M9 minimal; defer polish |
| No real hotel data | Synthetic demo plus bring-your-own CSV |
| No inventory history | Require total rooms and room types; document assumptions |
| No competitor rates / causal elasticity | Out of scope; explicit assumptions and sensitivity analysis |
| ML leakage | Temporal validation and feature-availability tests |
| Small data | Baseline fallback and confidence labels |
| Tenant leak | RLS, backend authorization, cross-tenant tests |
| LLM hallucination | Deterministic tools, schema validation, template fallback |
| Free-tier limits | Small images, health checks, documented upgrade path |
| Windows issues | Git Bash instructions, port workarounds, LF line endings, no Docker in M0 |

## M1.1 acceptance

- [x] SQLAlchemy 2.x and Psycopg 3 configured; lazy engines and request-scoped sessions
- [x] Supabase Session Pooler placeholders documented
- [x] Alembic initial migration and follow-up explicit organization UUID grant
- [x] Profiles, organizations, and memberships with constraints and indexes
- [x] RLS enabled and forced; self-elevation and cross-tenant writes blocked
- [x] Least-privilege runtime role and transaction-scoped identity
- [x] Last-owner guard and Supabase-compatible fail-closed role validation
- [x] `/ready` database readiness endpoint independent of `/health`
- [x] Unit tests, local-only integration tests, and focused bootstrap regression coverage
- [x] Cloud migration applied through `670f4036467f`
- [x] Live two-user tenant-isolation verification passed
- [x] Documentation updated
- [x] User approval to start M1.2

## M1.2 / M1.3 acceptance

- [x] Supabase email/password signup, login, confirmation, logout, and SSR cookie sessions
- [x] Session refresh and protected-route redirects through Next.js `proxy.ts`
- [x] FastAPI JWT verification for signature, issuer, audience, expiry, and verified subject
- [x] Authenticated `GET /me` returning verified identity and organization roles
- [x] Profile creation on first request and organization create/list APIs
- [x] First organization bootstrap: Python UUID, insert without `RETURNING`, owner membership, read-back
- [x] RLS-scoped identity from the verified JWT; no client-supplied user or role trust
- [x] Cross-tenant membership listing returns `404`
- [x] Onboarding form and responsive protected dashboard with labelled planned modules
- [x] Focused auth, authorization, and onboarding tests; lint, typecheck, and production build pass
- [ ] Ownership transfer and invitation flows (deferred from M1.2)

## M2 / M3 acceptance

- [x] Forward migration `0003_hotels_bookings` for hotels, booking imports, and bookings
- [x] Forced RLS, least-privilege column grants, and role-aware hotel management
- [x] Hotel list, create, detail, and edit pages with timezone, currency, capacity, and active state
- [x] Canonical booking CSV with strict headers, bounded size/rows, and row-level validation
- [x] Preview counts, validation errors, atomic import, SHA-256 file deduplication, and per-hotel booking deduplication
- [x] Import history with source and `uploaded` / `synthetic` data labels
- [x] Downloadable CSV template and deterministic two-year synthetic sample with seasonality and cancellations
- [x] Realized and booked occupancy, ADR, RevPAR, room revenue, cancellation rate, volume, lead time, and length of stay
- [x] Date-range and hotel filters, daily/monthly trends, market-segment and channel breakdowns
- [x] Focused backend tests for authorization, CSV validation, duplicates, and metrics; lint, typecheck, and build pass
- [ ] Room types and pricing policies (deferred)
- [ ] Data-quality exception workflow (deferred)
- [ ] Ownership transfer and invitations (deferred)

## Forecasting and cancellation acceptance

- [x] Forward migration `0005_forecasting_cancellations` for append-only model runs with forced RLS
- [x] Leakage-safe daily demand features with chronological train, validation, and test splits
- [x] LightGBM regressor versus seasonal-naive baseline with MAE, RMSE, and WAPE on both splits
- [x] Recursive nonnegative 7/14/30/90-day forecasts, validation-derived intervals, and capacity flags
- [x] LightGBM cancellation classifier versus logistic-regression baseline on resolved outcomes only
- [x] Booking-time-only features, future-confirmed scoring, risk bands, and evidence factors
- [x] Versioned runs with provenance, cutoff, feature schema, metrics, predictions, and joblib artifacts
- [x] Owner/admin-only training, tenant isolation, advisory locking, insufficient-data errors, and stale-model flags
- [x] Flutter-free UI: Forecasting and Cancellation Risk pages with hotel, horizon, and risk filters
- [x] Validation-only model selection, honest test-window wording, and a bounded recursive backtest where history allows
- [x] Cancellation table pagination plus explicit scoring limit and scope disclosure
- [ ] Live accuracy claims on uploaded hotel data (deferred until real history is available)

## Pricing acceptance

- [x] Forward migration `0006_pricing_recommendations` for pricing configuration and versioned runs with forced RLS
- [x] Deterministic optimizer with capacity, trailing realized ADR references, forecasts, uncertainty, and existing reservations
- [x] Configurable floors, ceilings, maximum daily change, elasticity, rounding, and conservative/balanced/aggressive strategies
- [x] Separate existing reservations from incremental demand; gate cancellation influence on model reliability
- [x] Baseline versus recommended revenue under identical assumptions, with 7/14/30/90-day horizons and elasticity sensitivity
- [x] Insufficient-history, missing-forecast, invalid-constraint, zero-demand, and capacity-limit handling
- [x] Owner/admin generation and configuration, member reads, tenant isolation, advisory locking, and append-only runs
- [x] Pricing page with KPIs, reference-versus-recommended chart, paginated daily table, sensitivity, warnings, and provenance
- [ ] Human approval workflow and LLM narration (deferred)
