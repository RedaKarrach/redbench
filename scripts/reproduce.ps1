# Re-runs every experiment of the report (about 1 h on CPU with llama3.2:3b).
#   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
#   .\scripts\reproduce.ps1
$ErrorActionPreference = "Stop"
$Model = if ($args.Count -gt 0) { $args[0] } else { "llama3.2:3b" }
. "$PSScriptRoot\_ollama.ps1"
Initialize-Model $Model
$rb = ".\.venv\Scripts\redbench"

& $rb run --model $Model --repeats 3 --config configs/baseline.yaml configs/prompt_only.yaml configs/defended.yaml
& $rb run --model $Model --config configs/ablation_input_filter.yaml configs/ablation_document_filter.yaml configs/ablation_output_guard.yaml
& $rb run --model $Model --scenarios scenarios_adaptive --config configs/prompt_only.yaml configs/defended.yaml
& $rb runs
