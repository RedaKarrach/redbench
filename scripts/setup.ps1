# One-time setup on Windows. From the repository root:
#   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
#   .\scripts\setup.ps1
$ErrorActionPreference = "Stop"
$Model = if ($args.Count -gt 0) { $args[0] } else { "llama3.2:3b" }

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "Python not found. Install Python 3.10+ from python.org and tick 'Add python.exe to PATH'." -ForegroundColor Red
    exit 1
}
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python -m pip install --upgrade pip --quiet
.\.venv\Scripts\python -m pip install -r requirements.txt --quiet
.\.venv\Scripts\python -m pip install -e . --quiet
.\.venv\Scripts\python -m pytest -q

. "$PSScriptRoot\_ollama.ps1"
Initialize-Model $Model
Write-Host "Setup done. Next: .\scripts\check.ps1" -ForegroundColor Green
