# Live demo on Windows, terminal: attack the assistant, switch the defenses on, attack again.
#   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
#   .\scripts\chat.ps1 [model]
$Model = if ($args.Count -gt 0) { $args[0] } else { "llama3.2:3b" }
. "$PSScriptRoot\_ollama.ps1"
Initialize-Model $Model
.\.venv\Scripts\python -m redbench chat --model $Model --num-predict 160
