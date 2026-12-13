
# Revora AI

Revora AI is an **AI-powered hotel revenue management platform** that combines revenue analytics, demand forecasting, cancellation prediction, dynamic pricing, and agentic AI in a single workspace.

It helps hotel managers understand booking patterns, anticipate future demand, and make informed pricing decisions using machine learning and data-backed recommendations.

**[Live Application](https://revora-ai-nine.vercel.app/)** | **[Interactive Demo](https://revora-ai-nine.vercel.app/demo)** (no sign-in required)

## Why Revora AI?

- **Unified workspace.** Manage hotels, reservations, analytics, and pricing without relying on multiple disconnected tools.
- **Predictive intelligence.** Forecast room demand and identify cancellation risks before they affect revenue.
- **Explainable pricing.** Compare pricing strategies and understand their potential revenue impact.
- **Data-grounded AI.** The assistant retrieves actual application data rather than relying solely on LLM-generated answers.
- **Human control.** AI-proposed pricing actions require approval, and existing reservations are never automatically repriced.

## Features

- **Revenue analytics** - occupancy, ADR, RevPAR, room revenue, booking trends, market segments, and channel breakdowns.
- **Demand forecasting** - LightGBM with a seasonal-naive baseline, prediction intervals, and 7 to 90-day forecasts.
- **Cancellation prediction** - booking-level risk probabilities, risk categories, and model reliability checks.
- **Dynamic pricing** - capacity-constrained optimization with conservative, balanced, and aggressive strategies, revenue simulation, and sensitivity analysis.
- **Agentic AI** - LangGraph-powered assistant with tool calling, conversation history, evidence-backed responses, and human approval.
- **Reservation management** - create, update, cancel, search, and audit bookings.
- **Booking integration** - CSV imports and an event-driven PMS integration API with duplicate prevention and stale-event handling.
- **Data freshness** - detect booking changes and flag outdated forecasts, predictions, and pricing recommendations.
- **Multi-tenant security** - organization-level data isolation, role-based access, JWT authentication, and PostgreSQL row-level security.

## Machine Learning

| Component | Approach | Evaluation |
|---|---|---|
| Demand forecasting | LightGBM, seasonal-naive baseline | MAE, RMSE, WAPE |
| Cancellation prediction | Logistic Regression, LightGBM | F1, ROC-AUC, PR-AUC, Brier score |
| Dynamic pricing | Constrained revenue optimization | Revenue simulation, sensitivity analysis |

Models use chronological data splits to prevent data leakage. Predictions, evaluation metrics, and training metadata are stored with each model version.

Cancellation predictions are excluded from pricing adjustments when the model fails reliability checks.

## AI Assistant

The assistant uses LangGraph and Groq to interpret requests, execute business tools, and explain results using actual hotel data.

Example queries:

- How has my hotel performed over the last 30 days?
- What is the expected demand for the next two weeks?
- Which reservations have the highest cancellation risk?
- Compare the three pricing strategies.
- Generate a 14-day pricing recommendation and request my approval.

Financial calculations are handled by deterministic backend services. Read-only analysis executes immediately, while AI-proposed pricing runs require human approval.

## How It Works

```mermaid
flowchart TD
    A[CSV / Manual Bookings / PMS] --> B[FastAPI Backend]
    B <--> C[(Supabase PostgreSQL)]
    B --> D[Revenue Analytics]
    B --> E[Demand Forecasting]
    B --> F[Cancellation Prediction]
    E --> G[Pricing Engine]
    F -. Reliability Check .-> G
    B <--> H[LangGraph Assistant]
    H <--> I[Groq LLM]
    J[Next.js Frontend] <--> B
    J --> K[Supabase Auth]
```

The backend follows a modular monolith architecture, with separate modules for business logic, machine learning, database operations, and AI workflows.

## Tech Stack

| Layer | Technologies |
|---|---|
| Frontend | Next.js, React, TypeScript, Tailwind CSS |
| Backend | Python, FastAPI, SQLAlchemy, Pydantic |
| Database | PostgreSQL, Supabase, Alembic |
| Machine Learning | LightGBM, scikit-learn, Pandas, NumPy |
| Agentic AI | LangGraph, Groq, GPT-OSS-120B |
| Authentication | Supabase Auth, JWT, RLS |
| Deployment | Vercel, Render, GitHub Actions |

## Quick Start

Requires Python 3.11, Node.js 22, and a Supabase project.

```bash
git clone https://github.com/tanisha1259/revora-ai.git
cd revora-ai

# Install dependencies (Windows / Git Bash)
python -m venv apps/api/.venv
source apps/api/.venv/Scripts/activate
pip install -r apps/api/requirements-dev.txt
npm install

# Configure environment variables
cp apps/api/.env.example apps/api/.env
cp apps/web/.env.example apps/web/.env.local
```

Follow the [development guide](docs/development.md) to configure credentials and database migrations.

```bash
# Terminal 1 - Backend
cd apps/api
python -m uvicorn app.main:app --reload --port 8001

# Terminal 2 - Frontend (repository root)
npm run dev:web
```

Open `http://localhost:3000`. API documentation is available at `http://127.0.0.1:8001/docs`.

## Testing & Deployment

- 250 backend tests passed, 19 optional database integration tests skipped.
- Frontend linting, type checking, and production build passed.
- Production model training, pricing generation, AI approval workflows, and simulated PMS event ingestion verified.

The frontend is deployed on Vercel, the backend on Render, and the database and authentication on Supabase.

## Limitations

- Models are evaluated on synthetic hotel data, not commercial hotel datasets.
- Pricing recommendations represent simulated revenue, not guaranteed improvements.
- PMS integration provides a generic booking-event API rather than vendor-specific connectors.
- Free-tier hosting may introduce cold-start delays.

## Documentation

- [Architecture](docs/architecture.md)
- [Development & Configuration](docs/development.md)
- [Deployment](docs/deployment.md)
