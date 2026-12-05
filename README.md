# Revora AI

**Predict demand. Optimize pricing. Maximize revenue.**

Revora AI is a multi-tenant B2B SaaS platform for hotel revenue intelligence. It combines booking-data ingestion, deterministic revenue metrics, demand forecasting, cancellation risk, constrained pricing recommendations, simulations, and human-approved agentic workflows.

> Current status: **M0 — Project Foundation**. Authentication, database tables, ML, pricing, LangGraph, billing, and advanced dashboards are intentionally not implemented yet.

## What works in M0

- Professional, responsive Revora AI landing page
- Next.js App Router frontend with TypeScript, Tailwind CSS, and ESLint
- FastAPI backend with environment-based configuration
- `GET /health` and `GET /version`
- Development CORS for `http://localhost:3000` and `http://localhost:3001`
- Structured JSON errors with request IDs
- Basic request logging
- Live frontend-to-backend connectivity indicator
- Pytest tests for health, version, structured errors, and CORS
- GitHub Actions CI for frontend lint/typecheck/build and backend tests
- Git Bash setup and run instructions for Windows, with optional PowerShell helpers

## Architecture at a glance

```text
Browser
  │
  ▼
Next.js web app (Vercel)
  │  REST + JSON
  ▼
FastAPI API (Render)
  │
  ├── PostgreSQL + Auth + Storage (Supabase, future)
  ├── Optional worker + Redis (future)
  └── Optional LLM provider (future)
```

This is a **modular monolith**. One backend deployment keeps the MVP simple while preserving clear module boundaries. Microservices, Kubernetes, Kafka, and other advanced infrastructure are deliberately excluded.

See:

- [`docs/architecture.md`](docs/architecture.md) — approved architecture and data rules
- [`docs/roadmap.md`](docs/roadmap.md) — 30-day milestone plan
- [`AGENTS.md`](AGENTS.md) — coding, security, testing, and workflow rules

## Repository structure

```text
.
├─ apps/
│  ├─ web/                  Next.js frontend
│  └─ api/                  FastAPI backend
├─ docs/                    Architecture and roadmap
├─ scripts/                 Optional PowerShell developer helpers
├─ .github/workflows/       CI
├─ package.json             npm workspace and root scripts
├─ package-lock.json        Reproducible frontend dependency lock
├─ AGENTS.md
├─ .gitattributes
├─ .gitignore
└─ README.md
```

## Prerequisites

Verified local versions:

| Tool | Version |
|---|---|
| Node.js | 22.17.0 |
| npm | 10.9.2 |
| Python | 3.11.5 |
| Git | 2.52.0 |

M0 does **not** require Docker, Redis, or PostgreSQL.

## Setup on Windows with Git Bash

Git Bash is the preferred development terminal for this project. PowerShell remains available for the optional helper scripts.

From the repository root:

```bash
cd "/c/Users/USER/OneDrive/Desktop/TANISHA_PRAKASH/RevPilot-AI"

# Optional prerequisite check (PowerShell helper)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/check-prerequisites.ps1

# Create the backend virtual environment
python -m venv apps/api/.venv

# Install backend dependencies
./apps/api/.venv/Scripts/python.exe -m pip install --upgrade pip
./apps/api/.venv/Scripts/python.exe -m pip install -r apps/api/requirements-dev.txt

# Install frontend dependencies
npm install

# Create local environment files
cp apps/api/.env.example apps/api/.env
cp apps/web/.env.example apps/web/.env.local
```

The optional PowerShell setup helper remains available:

```powershell
.\scripts\setup.ps1
```

## Run the backend

Use port **8001** locally. Port 8000 may be reserved by Windows and can produce `WinError 10013`.

```bash
cd "/c/Users/USER/OneDrive/Desktop/TANISHA_PRAKASH/RevPilot-AI/apps/api"
./.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8001
```

Alternative with an activated virtual environment:

```bash
cd "/c/Users/USER/OneDrive/Desktop/TANISHA_PRAKASH/RevPilot-AI/apps/api"
source .venv/Scripts/activate
python -m uvicorn app.main:app --reload --port 8001
```

## Run the frontend

Open a second Git Bash terminal:

```bash
cd "/c/Users/USER/OneDrive/Desktop/TANISHA_PRAKASH/RevPilot-AI"
npm run dev:web
```

Or:

```bash
cd "/c/Users/USER/OneDrive/Desktop/TANISHA_PRAKASH/RevPilot-AI/apps/web"
npm run dev
```

If port 3000 is occupied, Next.js automatically uses **3001**. Both origins are allowed in development CORS.

## Local URLs

| Service | URL |
|---|---|
| Landing page | http://localhost:3000 or http://localhost:3001 |
| API health | http://127.0.0.1:8001/health |
| API version | http://127.0.0.1:8001/version |
| OpenAPI docs | http://127.0.0.1:8001/docs |

The landing page shows **API connected** when the backend is running at the configured base URL.

## Port conflict workarounds

### Backend: `WinError 10013` on port 8000

Windows may reserve port 8000. Use 8001 instead:

```bash
./.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8001
```

Keep `apps/web/.env.local` aligned:

```text
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8001
```

To inspect a port on Windows:

```powershell
netstat -ano | findstr :8000
Get-Process -Id <PID>
```

Only stop a process after confirming it is safe to terminate.

### Frontend: port 3000 already in use

Next.js will choose another port, commonly 3001. Development CORS allows both:

```text
REVORA_CORS_ORIGINS=["http://localhost:3000","http://localhost:3001"]
```

If you intentionally change the frontend port, add that exact origin to `REVORA_CORS_ORIGINS` and restart the API. Wildcards are not allowed.

## Configuration

### Frontend

`apps/web/.env.local`:

```text
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8001
```

### Backend

`apps/api/.env`:

```text
REVORA_ENVIRONMENT=development
REVORA_LOG_LEVEL=INFO
REVORA_CORS_ORIGINS=["http://localhost:3000","http://localhost:3001"]
```

CORS origins are a JSON array. Use explicit origins only; `*` is rejected. For production, set the exact deployed frontend origin:

```text
REVORA_ENVIRONMENT=production
REVORA_CORS_ORIGINS=["https://your-revora-app.vercel.app"]
```

Do not commit `.env` or `.env.local` files.

## Quality checks

### Backend

```bash
cd "/c/Users/USER/OneDrive/Desktop/TANISHA_PRAKASH/RevPilot-AI/apps/api"
./.venv/Scripts/python.exe -m ruff check app tests
./.venv/Scripts/python.exe -m ruff format --check app tests
./.venv/Scripts/python.exe -m pytest
```

### Frontend

From the repository root:

```bash
npm run lint:web
npm run typecheck:web
npm run build:web
```

## M0 verification results

| Check | Result |
|---|---|
| Backend Ruff lint | Passed |
| Backend Ruff format check | Passed |
| Backend Pytest | 7 passed |
| Frontend ESLint | Passed |
| Frontend TypeScript | Passed |
| Next.js production build | Passed |
| API health endpoint | `200` with expected JSON |
| API version endpoint | `200` with expected JSON |
| CORS from `http://localhost:3000` | Allowed |
| CORS from `http://localhost:3001` | Allowed |
| CORS from unauthorized origin | Rejected; no allow-origin header |
| CORS preflight from port 3001 | `200` |
| Wildcard CORS origin | Rejected by configuration validation |
| Structured 404 | Returned error code and request ID |
| Frontend production server | `200`; branding and tagline present |
| npm audit | 0 vulnerabilities |

Two dependency deprecation warnings appear during backend tests:

- FastAPI's OpenTelemetry logs import emits a deprecation warning.
- Starlette's TestClient emits a warning about `httpx` versus `httpx2`.

Neither warning affects M0 behavior. They are recorded for a later dependency review.

## Data and AI principles

- Historical bookings do not contain competitor rates, room inventory, or causal price elasticity.
- Occupancy requires an explicit inventory denominator.
- Realized historical occupancy, future booked occupancy, and forecast occupancy are separate measures.
- Price elasticity is a simulation assumption, not a learned fact.
- Cancellation risk is applied once to the correct base and is not double-counted.
- No-show fees are separate from occupancy-based room metrics.
- Synthetic, uploaded, public-dataset, and simulated data are labelled separately.
- Core analytics and pricing work without an LLM.
- The LLM never invents prices, forecasts, or financial metrics.
- Human approval is required before a recommendation becomes active.

## Not implemented yet

- Authentication and organizations
- Database tables and RLS
- CSV ingestion
- Analytics dashboard
- Forecasting and cancellation models
- Pricing engine and simulations
- LangGraph workflows and assistant
- Billing
- Audit log UI

These are planned in reviewed milestones. Do not start M1 without approval.

## Suggested commit message

```text
chore: initialize Revora AI M0 foundation
```
