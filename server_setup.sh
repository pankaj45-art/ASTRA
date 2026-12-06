#!/usr/bin/env bash
# Astra Agent — one-command setup on a cloud server (Ubuntu 22.04/24.04).
#
#   sudo bash scripts/server_setup.sh
#
# What it does:
#   1. installs python3 + pip
#   2. copies Astra to /opt/astra-agent (if run from an uploaded copy)
#   3. creates a Python venv and installs the requirements
#   4. switches config.json to cloud-brain server mode (laptop-off friendly)
#   5. asks for your Groq API key (free, from console.groq.com)
#   6. installs a systemd service so Astra auto-starts and survives reboots
#   7. starts Astra and prints the health check
#
# Test mode (no system changes):  SKIP_APT=1 SKIP_PIP=1 SKIP_SYSTEMD=1 \
#                                 ASTRA_DIR=/tmp/test bash scripts/server_setup.sh
set -euo pipefail

ASTRA_DIR="${ASTRA_DIR:-/opt/astra-agent}"
PORT="${PORT:-8000}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "============================================================"
echo "  Astra Agent - server setup"
echo "============================================================"

# ---- 1. system packages ----
if [ "${SKIP_APT:-0}" != "1" ]; then
  echo "[1/6] Installing python3 and pip ..."
  apt-get update -y -q
  apt-get install -y -q python3 python3-pip python3-venv
fi

# ---- 2. copy the app into place ----
echo "[2/6] Installing Astra into $ASTRA_DIR ..."
if [ "$SCRIPT_DIR" != "$ASTRA_DIR" ]; then
  mkdir -p "$ASTRA_DIR"
  cp -a "$SCRIPT_DIR/." "$ASTRA_DIR/"
fi
cd "$ASTRA_DIR"

# ---- 3. python venv + requirements ----
if [ "${SKIP_PIP:-0}" != "1" ]; then
  echo "[3/6] Installing Python packages (venv) ..."
  python3 -m venv venv
  ./venv/bin/pip install --quiet --upgrade pip
  ./venv/bin/pip install --quiet -r requirements.txt
fi

# ---- 4. server-mode config ----
echo "[4/6] Switching config to cloud-brain server mode ..."
if [ -f deploy/config.cloud.json ]; then
  cp deploy/config.cloud.json config.json
else
  python3 - <<'PY'
import json
cfg = json.load(open("config.json"))
cfg.setdefault("cloud", {}).update({"enabled": True, "auto_use": True, "auto_use_all": True})
cfg["models"]["fast"]["enabled"] = False
cfg["models"]["smart"]["enabled"] = False
cfg["models"]["embed"]["enabled"] = False
cfg["memory"]["enabled"] = False
cfg["knowledge"]["enabled"] = False
cfg["vision"]["enabled"] = False
cfg["voice"]["enabled"] = False
json.dump(cfg, open("config.json", "w"), indent=2)
PY
fi

# ---- 5. Groq key ----
echo "[5/6] Groq API key"
GROQ_KEY="${ASTRA_GROQ_API_KEY:-}"
if [ -z "$GROQ_KEY" ]; then
  echo "  Paste your free key from console.groq.com (starts with gsk_):"
  read -r -s -p "  Key: " GROQ_KEY
  echo
fi
if [ -z "$GROQ_KEY" ]; then
  echo "  [X] No key given - re-run this script when you have one."
  exit 1
fi
echo "  [OK] Key received (${GROQ_KEY:0:6}...)."

# ---- 6. systemd service ----
if [ "${SKIP_SYSTEMD:-0}" != "1" ]; then
  echo "[6/6] Installing the auto-start service ..."
  id -u astra >/dev/null 2>&1 || useradd --system --create-home astra
  chown -R astra:astra "$ASTRA_DIR"
  sed "s|__GROQ_KEY__|$GROQ_KEY|" deploy/astra.service > /etc/systemd/system/astra.service
  systemctl daemon-reload
  systemctl enable --now astra
  sleep 4
  echo
  echo "============================================================"
  echo "  DONE. Astra is running on port $PORT."
  echo "============================================================"
  echo
  echo "  Check it:   curl http://localhost:$PORT/api/health"
  echo "  Logs:       journalctl -u astra -f"
  echo
  echo "  FIRST STEP (important!): open http://YOUR-SERVER-IP:$PORT in your"
  echo "  browser and create the admin account BEFORE anyone else does."
  echo
  echo "  You can now turn your laptop OFF - Astra answers 24/7 from here."
else
  echo "[6/6] SKIPPED (test mode). Astra not started."
  echo "  Manual start: ./venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT"
fi
