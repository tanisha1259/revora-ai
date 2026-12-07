# Revora AI — Roadmap

Status: M1.1 database foundation is complete and live-verified. M1.2 authentication and M1.3 organization onboarding are implemented. Ownership transfer remains open.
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
| M2 | Hotels and policies | Hotels, room types, pricing policies, CRUD UI |
| M3 | CSV ingestion | Upload, validate, preview, commit, error report, idempotency |
| M4 | Analytics | Daily metrics, occupancy/ADR/RevPAR, dashboard, data quality |
| M5 | Forecasting | Baselines, trained model, rolling-origin backtest, intervals, UI |
| M6 | Cancellation | Public/synthetic model, calibration, risk UI, SHAP |
| M7 | Pricing and approvals | Constrained optimizer, simulations, recommendations, audit |
| M8 | Agentic AI | LangGraph workflow, assistant, provider adapter, fallback |
| M9 | Billing | Simulated plans, entitlements, billing UI |
| M10 | Hardening | Security, E2E, performance, deployment, synthetic demo |

## 30-day outline

- **Week 1:** M0, early deployment, M1.1 database foundation, M1.2 auth/onboarding, M2 hotels.
- **Week 2:** M3 CSV ingestion, synthetic demo data, M4 metrics/dashboard; deploy the first analytics slice.
- **Week 3:** evaluate public datasets, M5 forecasting, M6 cancellation.
- **Week 4:** M7 pricing/approvals, M8 agent workflow, M9 billing, M10 hardening and public demo.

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
