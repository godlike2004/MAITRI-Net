# Back up the PostgreSQL database of the Docker deployment to backups\maitri-<timestamp>.sql.gz
# Restore:  Get-Content backups\X.sql.gz -AsByteStream | docker compose exec -T db sh -c "gunzip | psql -U maitri maitri"
# (run on a fresh/empty database). Schedule this with Windows Task Scheduler for regular backups.
param([int]$Keep = 14)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
New-Item -ItemType Directory -Force backups | Out-Null
$file = "backups\maitri-$(Get-Date -Format 'yyyyMMdd-HHmmss').sql.gz"
docker compose exec -T db sh -c "pg_dump -U maitri --no-owner maitri | gzip" | Set-Content -AsByteStream $file
if ((Get-Item $file).Length -lt 200) { Remove-Item $file; throw "Backup looks empty - is the stack running?" }
Get-ChildItem backups\maitri-*.sql.gz | Sort-Object LastWriteTime -Descending | Select-Object -Skip $Keep | Remove-Item
Write-Host "Backup written: $file"
