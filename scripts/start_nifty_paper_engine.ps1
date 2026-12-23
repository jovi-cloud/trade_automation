param(
    [string]$HostAddress = "127.0.0.1",
    [int]$Port = 8765,
    [string]$PathsFile = "config/operator/launch_paths.json",
    [switch]$ConfirmLiveMarketDataPaper
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$PythonExe = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    throw "Virtual environment python not found at $PythonExe"
}

$ArgsList = @(
    "-m", "src.desk_ops.paper_engine_service",
    "--paths-file", $PathsFile,
    "--host", $HostAddress,
    "--port", "$Port"
)
if ($ConfirmLiveMarketDataPaper) {
    $ArgsList += "--confirm-live-market-data-paper"
}

Set-Location $RepoRoot
& $PythonExe @ArgsList
