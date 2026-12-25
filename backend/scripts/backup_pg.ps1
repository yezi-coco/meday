# Daily PostgreSQL backup script for Windows Docker Desktop (PowerShell)
# Schedule via Windows Task Scheduler at 04:00 daily.

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackupDir = Join-Path (Split-Path -Parent $ScriptDir) "backups"
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null

$DateStr = Get-Date -Format "yyyy-MM-dd"
$OutFile = Join-Path $BackupDir "meday_$DateStr.dump"

docker exec meday-pg pg_dump -U meday -Fc meday | Set-Content -Path $OutFile -AsByteStream

# Keep last 30 days
Get-ChildItem -Path $BackupDir -Filter "meday_*.dump" |
    Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-30) } |
    Remove-Item -Force

Write-Host "[OK] Backup saved to $OutFile"
