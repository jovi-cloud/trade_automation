<#
.SYNOPSIS
Launches the QORVEX Autonomous Trading System (PySide6 Institutional Terminal).
Ensures the independent PaperEngineService is running in a separate background process
before launching the UI, unless -InProcess is explicitly requested for development/testing.
Pass -TkFallback to launch the legacy Tkinter shell.
Does not start live trading, open Kite connections, or place broker orders.
#>
param(
    [string]$ProjectRoot = "C:\Users\jovin\Projects\ai_trading_desk",
    [switch]$TkFallback,
    [switch]$InProcess
)

$ErrorActionPreference = "Stop"
Set-Location -Path $ProjectRoot

# Desktop UI must not inherit an isolated-test offscreen Qt platform.
$QtPlatform = [string]$env:QT_QPA_PLATFORM
if ($QtPlatform -and @("offscreen", "minimal", "vnc") -contains $QtPlatform.Trim().ToLowerInvariant()) {
    Write-Host "[QORVEX] Clearing inherited QT_QPA_PLATFORM=$QtPlatform for desktop launch"
    Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
}

$ExistingUi = @(Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" |
    Where-Object { $_.CommandLine -and $_.CommandLine -like "*-m src.qorvex_ui*" })
if ($ExistingUi.Count -gt 0) {
    $Pids = ($ExistingUi | ForEach-Object { $_.ProcessId }) -join ","
    Write-Host "[QORVEX] Desktop UI already running (PID $Pids); not starting a second instance."
    exit 0
}

$PythonExe = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    Write-Host "[QORVEX] Virtual environment python not found at $PythonExe"
    exit 1
}

if ($InProcess) {
    $env:QORVEX_IN_PROCESS = "1"
} else {
    $EndpointFile = Join-Path $ProjectRoot "logs\nifty_paper_engine_endpoint.json"
    $EngineHealthy = $false

    if (Test-Path $EndpointFile) {
        try {
            $Endpoint = Get-Content -Path $EndpointFile -Raw | ConvertFrom-Json
            if ($Endpoint.url) {
                $Health = Invoke-RestMethod -Uri "$($Endpoint.url.TrimEnd('/'))/api/health" -TimeoutSec 2
                if ($Health.status -eq "OK" -and $Health.service -eq "qorvex_paper_engine" -and $Health.pid -eq $Endpoint.pid) {
                    $EngineHealthy = $true
                }
            }
        } catch {
            $EngineHealthy = $false
        }
    }

    if (-not $EngineHealthy) {
        Write-Host "[QORVEX] Starting independent PaperEngineService..."
        Start-Process -FilePath $PythonExe -ArgumentList @(
            "-m", "src.desk_ops.paper_engine_service",
            "--paths-file", "config/operator/launch_paths.json",
            "--project-root", $ProjectRoot,
            "--bind", "127.0.0.1",
            "--port", "8765"
        ) -WorkingDirectory $ProjectRoot -WindowStyle Hidden | Out-Null

        $Deadline = (Get-Date).AddSeconds(10)
        while ((Get-Date) -lt $Deadline) {
            Start-Sleep -Milliseconds 200
            if (Test-Path $EndpointFile) {
                try {
                    $Endpoint = Get-Content -Path $EndpointFile -Raw | ConvertFrom-Json
                    if ($Endpoint.url) {
                        $Health = Invoke-RestMethod -Uri "$($Endpoint.url.TrimEnd('/'))/api/health" -TimeoutSec 1
                        if ($Health.status -eq "OK" -and $Health.service -eq "qorvex_paper_engine") {
                            $EngineHealthy = $true
                            break
                        }
                    }
                } catch {
                }
            }
        }
        if (-not $EngineHealthy) {
            Write-Warning "[QORVEX] PaperEngineService did not become healthy within 10s; UI will launch in ENG: DISCONNECTED state."
        }
    }
}

$PythonUiExe = Join-Path $ProjectRoot ".venv\Scripts\pythonw.exe"
if (-not (Test-Path $PythonUiExe)) {
    $PythonUiExe = $PythonExe
}

if ($TkFallback) {
    & $PythonUiExe -m src.desktop_app --tk
} else {
    & $PythonUiExe -m src.qorvex_ui
}
