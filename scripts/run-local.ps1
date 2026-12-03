# Startet Smemo lokal ohne Docker (Entwicklung / Debugging).
# Voraussetzungen: Python 3.10+, ffmpeg im PATH (fuer MP3/M4A), Modelle optional.
#
#   .\scripts\run-local.ps1              # Mock-Pipeline (keine Modelle noetig)
#   .\scripts\run-local.ps1 -Real        # echte Engines (Whisper + sherpa-onnx)

param(
    [switch]$Real,
    [int]$Port = 8080
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$venv = Join-Path $repo ".venv"
$python = Join-Path $venv "Scripts\python.exe"

if (-not (Test-Path $python)) {
    Write-Host "Erstelle venv unter $venv ..."
    python -m venv $venv
    & $python -m pip install --disable-pip-version-check -r (Join-Path $repo "backend\requirements-dev.txt")
}

if ($Real) {
    $env:SMEMO_MOCK_PIPELINE = "false"
    $env:SMEMO_STT_ENGINE = "faster_whisper"
    $env:SMEMO_DIARIZATION_ENGINE = "sherpa_onnx"
} else {
    $env:SMEMO_MOCK_PIPELINE = "true"
}

if (-not $env:SMEMO_DATA_DIR) { $env:SMEMO_DATA_DIR = Join-Path $repo "data" }
if (-not $env:SMEMO_MODELS_DIR) { $env:SMEMO_MODELS_DIR = Join-Path $repo "models" }
if (-not $env:SMEMO_DIARIZATION_MODEL_DIR) { $env:SMEMO_DIARIZATION_MODEL_DIR = Join-Path $repo "models\sherpa" }
if (-not $env:SMEMO_OLLAMA_URL) { $env:SMEMO_OLLAMA_URL = "http://127.0.0.1:11434" }

Write-Host "Smemo startet auf http://127.0.0.1:$Port (Mock=$(-not $Real))"
Push-Location (Join-Path $repo "backend")
try {
    & $python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port $Port
} finally {
    Pop-Location
}
