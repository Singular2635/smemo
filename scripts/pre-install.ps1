<#
.SYNOPSIS
  Smemo-Vorinstallation für Windows: Python, ffmpeg und Docker prüfen/installieren,
  danach alles Projektlokale anlegen (scripts\preinstall.py).

.DESCRIPTION
  Ohne Adminrechte laufen nur die Prüfungen und der Projekt-Teil. Systempakete
  werden über winget installiert (Python 3.12 inkl. Tkinter, ffmpeg,
  Docker Desktop). Docker Desktop braucht Adminrechte + WSL2 und ggf. einen
  Neustart – der Installer weist darauf hin.

.PARAMETER SkipSystem
  Keine winget-Installationen (nur prüfen und Projekt vorbereiten).

.PARAMETER CheckOnly
  Nur prüfen, nichts ändern (ruft preinstall.py --check).

.PARAMETER DryRun
  Nur zeigen, was passieren würde.

.PARAMETER Skip
  Schritte für preinstall.py überspringen (z. B. "models,whisper").

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\pre-install.ps1
#>
[CmdletBinding()]
param(
    [switch]$SkipSystem,
    [switch]$CheckOnly,
    [switch]$DryRun,
    [string]$Skip = ""
)

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent $here
# `-CheckOnly` darf nichts installieren.
if ($CheckOnly) { $SkipSystem = $true }

function Say([string]$text) { Write-Host $text }
function Head([string]$text) { Write-Host "`n== $text ==" }
function Warn([string]$text) { Write-Host "[!!]   $text" -ForegroundColor Yellow }
function Fail([string]$text) { Write-Host "[xx]   $text" -ForegroundColor Red; exit 1 }

function Test-Python([string]$exe, [string[]]$prefix) {
    try {
        $out = & $exe @prefix -c "import sys, venv; print('%d.%d' % sys.version_info[:2])" 2>$null
    } catch {
        return $null
    }
    if ($LASTEXITCODE -ne 0 -or -not $out) { return $null }
    $version = ($out | Select-Object -Last 1).ToString().Trim()
    if ($version -notmatch '^(\d+)\.(\d+)$') { return $null }
    if ([int]$Matches[1] -ne 3 -or [int]$Matches[2] -lt 10) { return $null }
    return $version
}

Head "Python pruefen"
$python = $null
foreach ($candidate in @(
    @{ Exe = "py"; Prefix = @("-3") },
    @{ Exe = "python"; Prefix = @() },
    @{ Exe = "python3"; Prefix = @() }
)) {
    $version = Test-Python $candidate.Exe $candidate.Prefix
    if ($version) { $python = $candidate; break }
}
if ($python) {
    Say ("Python: {0} {1} (Version {2})" -f $python.Exe, ($python.Prefix -join " "), (Test-Python $python.Exe $python.Prefix))
} elseif ($SkipSystem) {
    Fail "Kein Python 3.10+ gefunden. Bitte installieren: winget install Python.Python.3.12"
} else {
    Warn "Kein Python 3.10+ gefunden - installiere Python 3.12 (inkl. Tkinter) via winget ..."
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        & winget install --id Python.Python.3.12 --source winget --accept-source-agreements --accept-package-agreements
    }
    $python = @{ Exe = "py"; Prefix = @("-3") }
    $version = Test-Python $python.Exe $python.Prefix
    if (-not $version) { $python = @{ Exe = "python"; Prefix = @() }; $version = Test-Python $python.Exe $python.Prefix }
    if (-not $version) { Fail "Python ist nach der Installation noch nicht im PATH - Terminal neu oeffnen und erneut starten." }
    Say "Python: Version $version"
}

Head "ffmpeg und Docker pruefen"
$ffmpeg = Get-Command ffmpeg -ErrorAction SilentlyContinue
if ($ffmpeg) {
    Say "ffmpeg: $($ffmpeg.Source)"
} elseif (-not $SkipSystem -and (Get-Command winget -ErrorAction SilentlyContinue)) {
    Say "ffmpeg fehlt - installiere via winget ..."
    & winget install --id Gyan.FFmpeg --source winget --accept-source-agreements --accept-package-agreements
} else {
    Warn "ffmpeg fehlt (nur noetig, wenn das Backend lokal statt im Container laeuft)"
}

$docker = Get-Command docker -ErrorAction SilentlyContinue
if ($docker) {
    Say "Docker: $((& docker --version) -join ' ')"
    $compose = & docker compose version 2>$null
    if ($LASTEXITCODE -ne 0) { Warn "docker compose fehlt (Docker Desktop aktualisieren)" }
} elseif (-not $SkipSystem -and (Get-Command winget -ErrorAction SilentlyContinue)) {
    Warn "Docker Desktop fehlt - Installation braucht Adminrechte, WSL2 und einen Neustart."
    Say "       winget install --id Docker.DockerDesktop --source winget"
    & winget install --id Docker.DockerDesktop --source winget --accept-source-agreements --accept-package-agreements
    Warn "Nach der Installation: Docker Desktop starten (und Windows ggf. neu starten)."
} else {
    Warn "Weder docker noch podman gefunden - Backend kann nur lokal laufen"
}

Head "Projekt vorbereiten"
$arguments = @((Join-Path $root "scripts\preinstall.py"))
if ($CheckOnly) { $arguments += "--check" }
if ($DryRun) { $arguments += "--dry-run" }
if ($Skip) { $arguments += @("--skip", $Skip) }

& $python.Exe @($python.Prefix) @arguments
$code = $LASTEXITCODE
if ($code -eq 0) {
    Head "Fertig"
    Say "Backend:          http://127.0.0.1:8080 (startet beim Lauf automatisch mit, wenn Docker Desktop läuft)"
    Say "Launcher:         smemo.cmd  (startet Backend/Client, öffnet die Oberfläche)"
    Say "Aufnahme-Fenster: .venv-client\Scripts\python.exe -m smemo_client gui"
}
exit $code
