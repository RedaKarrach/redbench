#!/usr/bin/env bash
# Live demo on Linux or macOS: starts Ollama if needed, loads the model, opens the dashboard.
set -euo pipefail
MODEL="${1:-llama3.2:3b}"
API="http://127.0.0.1:11434"
curl -sf "$API/api/tags" >/dev/null || { ollama serve >/dev/null 2>&1 & sleep 4; }
curl -sf "$API/api/generate" -d "{\"model\":\"$MODEL\",\"prompt\":\"ok\",\"stream\":false,\"keep_alive\":\"2h\"}" >/dev/null
streamlit run app/streamlit_app.py
