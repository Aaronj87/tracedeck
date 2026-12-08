# Start TraceDeck locally on Windows. Creates a virtualenv on first run.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path ".venv")) {
    python -m venv .venv
    .venv\Scripts\pip install -q -r requirements.txt
}
Write-Host "TraceDeck flight recorder on http://127.0.0.1:5757"
.venv\Scripts\python app.py
