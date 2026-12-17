# Shared by the other scripts: put Ollama on PATH for this window and make sure the server answers.
$Api = "http://127.0.0.1:11434"
$OllamaDir = Join-Path $env:LOCALAPPDATA "Programs\Ollama"
if ((Test-Path $OllamaDir) -and ($env:Path -notlike "*$OllamaDir*")) { $env:Path += ";$OllamaDir" }
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "Ollama not found. Install it from https://ollama.com/download/windows, then reopen PowerShell." -ForegroundColor Red
    exit 1
}
$up = $false
try { Invoke-RestMethod "$Api/api/tags" -TimeoutSec 5 | Out-Null; $up = $true } catch {}
if (-not $up) {
    Write-Host "Starting Ollama..."
    Start-Process ollama -ArgumentList "serve" -WindowStyle Hidden
    for ($i = 0; $i -lt 20 -and -not $up; $i++) {
        Start-Sleep -Seconds 1
        try { Invoke-RestMethod "$Api/api/tags" -TimeoutSec 2 | Out-Null; $up = $true } catch {}
    }
    if (-not $up) { Write-Host "Ollama did not start. Open it from the Start menu and retry." -ForegroundColor Red; exit 1 }
}

function Initialize-Model($Model) {
    $names = (Invoke-RestMethod "$Api/api/tags").models.name
    if ($names -notcontains $Model) {
        Write-Host "Downloading $Model (about 2 GB, once)..."
        ollama pull $Model
    }
    Write-Host "Loading $Model into memory..."
    $body = @{ model = $Model; prompt = "ok"; stream = $false; keep_alive = "2h" } | ConvertTo-Json
    $sw = [Diagnostics.Stopwatch]::StartNew()
    Invoke-RestMethod -Method Post -Uri "$Api/api/generate" -Body $body -ContentType "application/json" -TimeoutSec 600 | Out-Null
    Write-Host ("Model ready in {0:N1} s" -f $sw.Elapsed.TotalSeconds)
}
