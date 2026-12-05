# Revora AI API

FastAPI backend for Revora AI.

## Setup

Git Bash is the preferred terminal on Windows.

```bash
cd apps/api
python -m venv .venv
cp .env.example .env
./.venv/Scripts/python.exe -m pip install --upgrade pip
./.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
```

## Run

Port 8001 is used locally because port 8000 can produce `WinError 10013` on Windows.

```bash
./.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8001
```

- Health: `http://127.0.0.1:8001/health`
- Version: `http://127.0.0.1:8001/version`
- OpenAPI docs: `http://127.0.0.1:8001/docs`

## Test and lint

```bash
./.venv/Scripts/python.exe -m pytest
./.venv/Scripts/python.exe -m ruff check app tests
./.venv/Scripts/python.exe -m ruff format --check app tests
```

## Configuration

Configuration uses the `REVORA_` environment prefix. See `.env.example`.

Development CORS allows both local frontend ports:

```text
REVORA_CORS_ORIGINS=["http://localhost:3000","http://localhost:3001"]
```

Production must use the exact deployed frontend origin. Wildcards are rejected.
