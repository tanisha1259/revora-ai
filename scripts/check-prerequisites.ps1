$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "Revora AI prerequisite check" -ForegroundColor Cyan

node --version
npm --version
python --version
git --version

Write-Host ""
Write-Host "Expected: Node.js >= 20.9, npm >= 10, Python 3.11." -ForegroundColor Yellow
Write-Host "This project does not require Docker, Redis, or PostgreSQL for M0." -ForegroundColor Yellow
