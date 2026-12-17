# Pre-demo check: model speed and how each demo input behaves on this PC (about 5 minutes).
# Writes results\preflight.md. Run after setup and again the day before the soutenance.
#   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
#   .\scripts\check.ps1 [model]
$Model = if ($args.Count -gt 0) { $args[0] } else { "llama3.2:3b" }
. "$PSScriptRoot\_ollama.ps1"
Initialize-Model $Model
.\.venv\Scripts\python -m redbench check --model $Model --num-predict 160
