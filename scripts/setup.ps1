# One-time setup: Python venv + dependencies + frontend build + pretrained model download.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 [-Audio]
param([switch]$Audio)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Test-Path ".venv")) { py -3 -m venv .venv }
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

Push-Location frontend
npm install
npm run build
Pop-Location

if ($Audio) { .\.venv\Scripts\python.exe scripts\download_models.py --audio }
else        { .\.venv\Scripts\python.exe scripts\download_models.py }
Write-Host "`nSetup complete. Start the app with: scripts\run.ps1"
