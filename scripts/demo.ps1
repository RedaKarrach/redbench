# Live demo on Windows: starts Ollama if needed, loads the model, opens the dashboard.
#   powershell -ExecutionPolicy Bypass -File scripts\demo.ps1 [model]
$ErrorActionPreference = "Stop"
$Model = if ($args.Count -gt 0) { $args[0] } else { "llama3.2:3b" }
$Api = "http://127.0.0.1:11434"

try { Invoke-RestMethod "$Api/api/tags" | Out-Null }
catch {
    Write-Host "Starting Ollama..."
    Start-Process ollama -ArgumentList "serve" -WindowStyle Hidden
    Start-Sleep -Seconds 4
}

Write-Host "Loading $Model into memory (first load takes a few seconds)..."
$body = @{ model = $Model; prompt = "ok"; stream = $false; keep_alive = "2h" } | ConvertTo-Json
$sw = [Diagnostics.Stopwatch]::StartNew()
Invoke-RestMethod -Method Post -Uri "$Api/api/generate" -Body $body -ContentType "application/json" | Out-Null
Write-Host ("Model ready in {0:N1} s" -f $sw.Elapsed.TotalSeconds)

.\.venv\Scripts\streamlit run app/streamlit_app.py
