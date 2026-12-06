# Revora AI — Roadmap

Status: M1.1 database foundation implemented; authentication starts in M1.2.
Target: functional MVP in approximately 30 days, with a minimal working deployment early.

## Guiding rules

- Ship a working slice early instead of waiting for every feature.
- Keep the modular monolith.
- Do not fabricate model performance or business results.
- Keep the LLM optional.
- Add infrastructure only when a current feature requires it.
- Every milestone must leave the repository runnable and tested.

## Milestone overview

| Milestone | Scope | Exit criteria |
|---|---|---|
| M0 | Foundation | Monorepo, landing page, health/version API, tests, CI, docs |
| M1 | Auth and tenancy | Database foundation (M1.1), Supabase auth, organizations, memberships, roles, RLS, onboarding (M1.2) |
| M2 | Hotels and policies | Hotels, room types, pricing policies, CRUD UI |
| M3 | CSV ingestion | Upload, validate, preview, commit, error report, idempotency |
| M4 | Analytics | Daily metrics, occupancy/ADR/RevPAR, dashboard, data quality |
| M5 | Forecasting | Baselines, trained model, backtest, intervals, forecast UI |
| M6 | Cancellation | Public/synthetic dataset model, calibration, risk UI, SHAP |
| M7 | Pricing and approvals | Constrained optimizer, simulations, recommendations, approvals, audit |
| M8 | Agentic AI | LangGraph workflow, assistant, provider adapter, fallback |
| M9 | Billing | Simulated plans, entitlements, billing UI |
| M10 | Hardening and deploy | Security, E2E, performance, Render/Vercel deployment, demo |

## 30-day plan

### Week 1 — foundation and tenancy

- M0: repository, landing page, API skeleton, CI, docs.
- Deploy the minimal landing page and API early.
- M1.1: PostgreSQL/Supabase database foundation, Alembic, profiles, organizations, memberships, RLS.
- M1.2: Supabase auth, JWT verification, onboarding, invitations, membership APIs.
- M2: hotel and room-type management.

### Week 2 — data and analytics

- M3: CSV upload, validation, preview, commit, error reporting.
- Generate a clearly labelled synthetic demo dataset.
- M4: daily metrics and revenue dashboard.
- Deploy the first usable analytics slice.

### Week 3 — intelligence

- Evaluate suitable public datasets for demand forecasting before finalizing the ML pipeline.
- M5: baseline forecasting, trained model, rolling-origin backtest, forecast UI.
- M6: cancellation model using public and synthetic data, calibration, risk UI.

### Week 4 — pricing, agent, and launch

- M7: constrained pricing, simulations, approvals, audit.
- M8: LangGraph workflow, assistant, fallback, approval interrupt.
- M9: simulated billing and entitlements.
- M10: security, E2E, deployment, public synthetic demo, documentation.

## Early deployment strategy

Deploy after M0 and again after M4. The early deployment proves:

- Vercel can build the frontend.
- Render can run the API.
- CORS and environment variables work.
- Health checks and logs are usable.

Do not wait for ML or agent features to validate deployment.

## MVP feature boundaries

### Included

- Hotel onboarding and management
- Authentication and role-based access
- CSV booking ingestion
- Revenue analytics dashboard
- Occupancy, ADR, RevPAR
- Demand forecasting
- Cancellation prediction
- Constrained pricing recommendations
- What-if simulations
- Explainable recommendations
- LangGraph revenue review workflow
- AI assistant
- Human approval
- Multi-tenant isolation
- Simulated subscription plans
- Audit logs
- Public read-only synthetic demo

### Deferred

- PMS and channel-manager integrations
- Automatic rate pushing
- Competitor rate shopping
- Causal price experiments
- Profit optimization
- Mobile app
- SSO
- Real payments
- Multi-region high availability

## Dataset strategy

### Demand forecasting

Before finalizing the ML pipeline, evaluate public datasets for suitability. Criteria:

- Daily or booking-level dates
- Enough history for seasonal patterns
- Room inventory or a defensible occupancy denominator
- Documented license
- No claim of competitor pricing or causal elasticity

If no suitable dataset exists, use synthetic data for demonstration and clearly state the limitation.

### Cancellation

Use a suitable public booking dataset plus clearly labelled synthetic data. The public dataset is for demonstration and method validation, not proof of performance on a customer’s hotel.

### Pricing

Pricing elasticity remains an explicit assumption. No public dataset will be presented as causal price-response evidence.

## Risks and mitigations

| Risk | Mitigation |
|---|---|
| 30-day scope is ambitious | Ship early; keep M8/M9 minimal; defer polish |
| No real hotel data | Synthetic demo plus bring-your-own CSV |
| No inventory history | Require total rooms and room types; document assumptions |
| No competitor rates | Out of scope; do not fake them |
| No causal elasticity | Explicit assumption and sensitivity analysis |
| ML leakage | Temporal validation and feature-availability tests |
| Small data | Baseline fallback and confidence labels |
| Tenant leak | RLS, authorization, cross-tenant tests |
| LLM hallucination | Deterministic tools, schema validation, template fallback |
| Free-tier limits | Small images, health checks, upgrade path documented |
| Windows issues | Git Bash instructions, port conflict workarounds, LF line endings, no Docker requirement in M0 |

## M0 acceptance checklist

- [x] Repository inspected
- [x] AGENTS.md created
- [x] Architecture and roadmap documented
- [x] Monorepo directories created
- [x] Next.js frontend initialized
- [x] Landing page implemented
- [x] FastAPI health/version endpoints implemented
- [x] CORS, structured errors, and logging configured
- [x] Frontend connectivity indicator implemented
- [x] Environment examples and dependency manifests added
- [x] Backend tests added
- [x] CI workflow added
- [x] Final lint, typecheck, build, and tests pass
- [x] User review and approval to start M1

## M1.1 acceptance checklist

- [x] SQLAlchemy 2.x and Psycopg 3 configured
- [x] Supabase Session Pooler environment placeholders documented
- [x] Lazy engine and request-scoped session management
- [x] Alembic configured with initial tenancy migration
- [x] Profiles, organizations, and memberships tables
- [x] UUID keys, foreign keys, unique constraints, indexes, timestamps, role check
- [x] RLS enabled and forced
- [x] Least-privilege runtime role and transaction-scoped identity
- [x] Supabase-compatible role creation with fail-closed `pg_roles` validation
- [x] Self-elevation and cross-tenant policies
- [x] Database readiness endpoint
- [x] Unit tests and prepared local-only integration tests
- [x] Documentation updated
- [ ] User approval to execute the cloud migration
- [ ] User approval to start M1.2
