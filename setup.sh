#!/usr/bin/env bash
# Astra Agent — one-time setup (macOS / Linux)
set -e

echo "============================================================"
echo "   Astra Agent - one-time setup (macOS / Linux)"
echo "============================================================"

# 1. Python
if ! command -v python3 >/dev/null 2>&1; then
    echo "[X] Python 3 not found. Install it from https://www.python.org/downloads/"
    exit 1
fi
echo "[OK] $(python3 --version)"

# 2. Packages
echo "[..] Installing Python packages..."
python3 -m pip install -r requirements.txt

# 3. Ollama
if ! command -v ollama >/dev/null 2>&1; then
    echo "[..] Installing Ollama (runs the local AI models)..."
    curl -fsSL https://ollama.com/install.sh | sh
fi
echo "[OK] Ollama found."
# make sure the server is running
pgrep -x ollama >/dev/null || (ollama serve >/dev/null 2>&1 & sleep 2)

# 4. Models (fits in ~9 GB of your 20 GB budget)
echo "[..] Downloading AI models (15-45 min, one time only)..."
python3 scripts/setup_models.py

echo
echo "============================================================"
echo "   SETUP COMPLETE!  Next time just run:  ./start.sh"
echo "============================================================"
