# Revora AI — Architecture

Status: approved foundation; M0 implementation in progress.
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

Current M0 modules:

- `core/config.py` — environment-based settings
- `core/logging.py` — central logging configuration
- `core/errors.py` — structured error handlers
- `core/middleware.py` — request ID and request logging
- `modules/system/` — health and version service
- `api/routes/system.py` — `GET /health` and `GET /version`

Future modules are created only when they contain working code and tests. Empty placeholders are prohibited.

## 7. Authentication and multi-tenancy

Planned for M1.

- Supabase Auth handles signup, login, refresh, and password reset.
- FastAPI verifies Supabase JWTs using JWKS, issuer, audience, expiry, and subject.
- The local `users` table mirrors Supabase users.
- Organizations are tenants. Memberships connect users to organizations with roles.
- API routes include the organization explicitly.
- Every request validates membership before accessing data.
- Roles: owner, admin, revenue_manager, analyst, viewer.
- Cross-tenant resources return `404`.
- RLS is enabled alongside the authentication milestone, not deferred to the end.
- The runtime database role does not bypass RLS.
- The service-role key is server-side only and is not used for normal requests.

## 8. Data model overview

Future core entities:

- `users`, `organizations`, `memberships`, `invitations`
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
