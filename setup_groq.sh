#!/usr/bin/env bash
# Astra Agent — free GPT-4-class brain (Groq) key setup (macOS / Linux)
echo "============================================================"
echo "   GPT-4-CLASS BRAIN FOR FREE - Groq setup"
echo "============================================================"
echo "   1. Open https://console.groq.com and sign up (free, no card)"
echo "   2. Click 'API Keys' then 'Create API Key' and copy it (starts with gsk_)"
echo
read -r -p "Paste your Groq API key here: " KEY
if [ -z "$KEY" ]; then
    echo "[X] No key entered - run setup_groq.sh again when you have one."
    exit 1
fi
echo "export ASTRA_GROQ_API_KEY=\"$KEY\"" >> ~/.bashrc
[ -f ~/.zshrc ] && echo "export ASTRA_GROQ_API_KEY=\"$KEY\"" >> ~/.zshrc
export ASTRA_GROQ_API_KEY="$KEY"
# Turn ON the CPU fast lane (everything through the cloud brain)
python3 -c "import json; p='config.json'; c=json.load(open(p)); c.setdefault('cloud',{})['auto_use_all']=True; json.dump(c, open(p,'w'), indent=2)" 2>/dev/null   && echo "[OK] CPU fast lane ON"   || echo "[i] edit config.json manually: set cloud.auto_use_all = true"

echo
echo "[OK] Key saved! Restart Astra with ./start.sh"
echo "     Then pick 'Model: GPT-4 class' in the dropdown, or let Auto routing"
echo "     send hard questions to the 70B brain by itself."
