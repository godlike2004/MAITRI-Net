# Start MAITRI locally (SQLite). Serves the built AURA dashboard + API on http://localhost:8000
# Use -Dev to run the Vite dev server (http://localhost:5173) alongside the backend.
# First run: create the administrator with  .venv\Scripts\python scripts\create_admin.py
param([switch]$Dev)
Set-Location (Split-Path $PSScriptRoot -Parent)
if ($Dev) {
  Start-Process powershell -ArgumentList "-NoExit","-Command","cd frontend; npm run dev"
}
elseif (-not (Test-Path "frontend\dist")) {
  Push-Location frontend; npm run build; Pop-Location
}
$py = ".\.venv\Scripts\python.exe"
& $py -c "from backend.config import settings; from backend.database.repo import Repo; r=Repo(settings.database_url); r.migrate(); import sys; sys.exit(0 if r.count_users() else 3)"
if ($LASTEXITCODE -eq 3 -and -not $env:MAITRI_ADMIN_PASSWORD) {
  Write-Host "No users exist yet - create the administrator first:" -ForegroundColor Yellow
  & $py scripts\create_admin.py
}
& $py -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
