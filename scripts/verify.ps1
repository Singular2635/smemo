# Verifikation: Backend-Tests, Client-Tests, Health-Check, optional Docker-Status.
#
#   .\scripts\verify.ps1                 # Tests + Health (Backend muss laufen)
#   .\scripts\verify.ps1 -SkipHealth

param(
    [switch]$SkipHealth,
    [string]$Api = "http://127.0.0.1:8080"
)

$ErrorActionPreference = "Continue"
$repo = Split-Path -Parent $PSScriptRoot
$python = Join-Path $repo ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }

Write-Host "== Backend-Tests ==" -ForegroundColor Cyan
Push-Location $repo
& $python -m pytest backend\tests -q
$backendExit = $LASTEXITCODE

Write-Host "== Client-Tests ==" -ForegroundColor Cyan
& $python -m pytest client\tests -q
$clientExit = $LASTEXITCODE

Write-Host "== Smoke-Test (API wird temporaer gestartet) ==" -ForegroundColor Cyan
& $python (Join-Path $PSScriptRoot "smoke_test.py") --start-server
$smokeExit = $LASTEXITCODE

Write-Host "== Aufnahme-Test (Client -> Backend) ==" -ForegroundColor Cyan
& $python (Join-Path $PSScriptRoot "verify_client_flow.py")
$clientFlowExit = $LASTEXITCODE
Pop-Location

if (-not $SkipHealth) {
    Write-Host "== Health ==" -ForegroundColor Cyan
    try {
        $health = Invoke-RestMethod -Uri "$Api/api/health" -TimeoutSec 5
        $health | ConvertTo-Json -Depth 4
    } catch {
        Write-Host "Backend nicht erreichbar: $($_.Exception.Message)" -ForegroundColor Yellow
    }
}

if ($backendExit -ne 0 -or $clientExit -ne 0 -or $smokeExit -ne 0 -or $clientFlowExit -ne 0) {
    Write-Host "Tests fehlgeschlagen (Backend=$backendExit, Client=$clientExit, Smoke=$smokeExit, ClientFlow=$clientFlowExit)" -ForegroundColor Red
    exit 1
}
Write-Host "Alle Tests gruen." -ForegroundColor Green
