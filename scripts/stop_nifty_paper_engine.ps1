param(
    [string]$EngineUrl = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$EndpointFile = Join-Path $RepoRoot "logs\nifty_paper_engine_endpoint.json"

if (-not $EngineUrl) {
    if (-not (Test-Path $EndpointFile)) {
        Write-Host "No running PAPER engine endpoint file found at $EndpointFile"
        exit 0
    }
    $Payload = Get-Content -Path $EndpointFile -Raw | ConvertFrom-Json
    $EngineUrl = $Payload.url
}

$ShutdownUrl = "$($EngineUrl.TrimEnd('/'))/api/shutdown"
$Response = Invoke-RestMethod -Uri $ShutdownUrl -Method Post -ContentType "application/json" -Body "{}" -TimeoutSec 5
Write-Host "Shutdown requested: $($Response | ConvertTo-Json -Compress)"
