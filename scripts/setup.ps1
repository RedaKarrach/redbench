# One-time setup on Windows. Run from the repository root:
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
$ErrorActionPreference = "Stop"
$Model = if ($args.Count -gt 0) { $args[0] } else { "llama3.2:3b" }

python -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m pip install -e .
.\.venv\Scripts\python -m pytest -q

if (Get-Command ollama -ErrorAction SilentlyContinue) {
    ollama pull $Model
} else {
    Write-Host "Ollama is not installed. Get it from https://ollama.com/download, then run: ollama pull $Model"
}
