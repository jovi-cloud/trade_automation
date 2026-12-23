<#
.SYNOPSIS
Starts the supervised NIFTY 50 collector on Windows 11 with single-instance protection.
Requires an already-authenticated Kite session (does not bypass user login or store secrets).
#>
param(
    [string]$ProjectRoot = "C:\Users\jovin\Projects\ai_trading_desk",
    [int]$MaxRestarts = 5,
    [int]$StaleSeconds = 15,
    [double]$PollSeconds = 5.0
)

$ErrorActionPreference = "Stop"
Set-Location -Path $ProjectRoot

$PythonExe = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$LockPath = Join-Path $ProjectRoot "logs\nifty_collector_supervisor.lock"

if (Test-Path $LockPath) {
    $LockJson = Get-Content $LockPath -Raw | ConvertFrom-Json
    $ExistingProc = Get-Process -Id $LockJson.pid -ErrorAction SilentlyContinue
    if ($null -ne $ExistingProc) {
        Write-Host "[SUPERVISOR] Active supervisor already running (PID=$($LockJson.pid)). Refusing duplicate start."
        exit 1
    }
}

Write-Host "[SUPERVISOR] Verifying Kite session before startup..."
& $PythonExe -m src.integrations.kite --verify-only
if ($LASTEXITCODE -ne 0) {
    Write-Host "[SUPERVISOR] Kite session invalid or expired. Please re-authenticate interactively before starting."
    exit 1
}

Write-Host "[SUPERVISOR] Starting supervised NIFTY collector..."
& $PythonExe -m src.monitoring.supervisor_cli `
    --lock-path $LockPath `
    --max-restarts $MaxRestarts `
    --stale-seconds $StaleSeconds `
    --poll-seconds $PollSeconds
