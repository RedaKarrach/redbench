# Live demo on Windows, web interface: starts Ollama if needed, loads the model, opens the dashboard.
#   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
#   .\scripts\demo.ps1 [model]
$Model = if ($args.Count -gt 0) { $args[0] } else { "llama3.2:3b" }
. "$PSScriptRoot\_ollama.ps1"
Initialize-Model $Model
.\.venv\Scripts\python -m streamlit run app/streamlit_app.py
