$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "Setting up Revora AI..." -ForegroundColor Cyan

if (-not (Test-Path "apps/api/.venv")) {
    python -m venv apps/api/.venv
}

& "apps/api/.venv/Scripts/python.exe" -m pip install --upgrade pip
& "apps/api/.venv/Scripts/python.exe" -m pip install -r apps/api/requirements-dev.txt

npm install

if (-not (Test-Path "apps/api/.env")) {
    Copy-Item "apps/api/.env.example" "apps/api/.env"
}

if (-not (Test-Path "apps/web/.env.local")) {
    Copy-Item "apps/web/.env.example" "apps/web/.env.local"
}

Write-Host ""
Write-Host "Setup complete." -ForegroundColor Green
Write-Host "Run the API:  cd apps/api; .\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --reload --port 8001"
Write-Host "Run the web:  npm run dev:web"
