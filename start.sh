#!/usr/bin/env bash
# Astra Agent — start the app (macOS / Linux)
set -e
cd "$(dirname "$0")"

# make sure Ollama is running
pgrep -x ollama >/dev/null || (ollama serve >/dev/null 2>&1 & sleep 2)

# keep ALL brains loaded in memory so answers stay fast
export OLLAMA_KEEP_ALIVE=24h

# pre-warm everything in the background while the website opens
(curl -s -o /dev/null http://127.0.0.1:11434/api/generate \
  -d '{"model":"llama3.2:3b-instruct-q4_K_M","prompt":"hi","stream":false,"keep_alive":"24h"}' &)
(curl -s -o /dev/null http://127.0.0.1:11434/api/generate \
  -d '{"model":"llama3.1:8b-instruct-q4_K_M","prompt":"hi","stream":false,"keep_alive":"24h"}' &)
(curl -s -o /dev/null http://127.0.0.1:11434/api/embeddings \
  -d '{"model":"nomic-embed-text","prompt":"warmup","keep_alive":"24h"}' &)

echo "Astra Agent → http://localhost:8000"
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000
