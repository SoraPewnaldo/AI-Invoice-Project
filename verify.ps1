# Runs full backend + frontend verification suite on Windows
$ErrorActionPreference = "Stop"

Write-Host "==> Running Backend Checks (mypy, ruff, pytest)..." -ForegroundColor Cyan
Push-Location "$PSScriptRoot\backend"
.\.venv\Scripts\python.exe -m mypy . --strict
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest -v --tb=short
Pop-Location

Write-Host "==> Running Frontend Checks (vitest, tsc, vite build)..." -ForegroundColor Cyan
Push-Location "$PSScriptRoot\frontend"
npm.cmd run test
npm.cmd run build
Pop-Location

Write-Host "==> All checks passed!" -ForegroundColor Green
