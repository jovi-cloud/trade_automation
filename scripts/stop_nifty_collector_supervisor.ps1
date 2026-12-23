<#
.SYNOPSIS
Gracefully stops the supervised NIFTY 50 collector using its single-instance lock file.
#>
param(
    [string]$ProjectRoot = "C:\Users\jovin\Projects\ai_trading_desk"
)

$ErrorActionPreference = "Stop"
$LockPath = Join-Path $ProjectRoot "logs\nifty_collector_supervisor.lock"

if (-not (Test-Path $LockPath)) {
    Write-Host "[SUPERVISOR] No lock file found at $LockPath. Nothing to stop."
    exit 0
}

$LockJson = Get-Content $LockPath -Raw | ConvertFrom-Json
$TargetPid = [int]$LockJson.pid
$Proc = Get-Process -Id $TargetPid -ErrorAction SilentlyContinue
if ($null -eq $Proc) {
    Write-Host "[SUPERVISOR] Process PID=$TargetPid is no longer running. Removing stale lock."
    Remove-Item -Path $LockPath -Force
    exit 0
}

Write-Host "[SUPERVISOR] Stopping supervisor process PID=$TargetPid..."
Stop-Process -Id $TargetPid -ErrorAction Stop
Write-Host "[SUPERVISOR] Stop signal sent."
