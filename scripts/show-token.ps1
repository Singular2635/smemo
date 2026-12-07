# Zeigt den lokalen API-Token aus .env an (für Login und Aufnahme-Client).
#
#   .\scripts\show-token.ps1
$envPath = Join-Path (Split-Path -Parent $PSScriptRoot) ".env"
if (-not (Test-Path -LiteralPath $envPath)) {
    Write-Host ".env nicht gefunden - bitte zuerst .\scripts\start.ps1 ausfuehren." -ForegroundColor Yellow
    exit 1
}

$token = ""
foreach ($line in (Get-Content -LiteralPath $envPath)) {
    if ($line -like "SMEMO_API_TOKEN=*") {
        $token = $line.Substring(16).Trim()
    }
}

if ($token.Length -eq 0) {
    Write-Host "Kein Token gesetzt (SMEMO_API_TOKEN ist leer) - Anmeldung ist deaktiviert." -ForegroundColor Yellow
    exit 0
}

Write-Host ""
Write-Host "  API-Token: $token" -ForegroundColor Green
Write-Host ""
Write-Host "  Login:     http://127.0.0.1:8080/login"
Write-Host "  Client:    `$env:SMEMO_TOKEN = `"$token`""
Write-Host ""
