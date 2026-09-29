#!/usr/bin/env bash
# CharacterForge — start the local character authoring tool on 127.0.0.1:7433
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  python3 -m venv .venv
  ./.venv/bin/pip install -q --upgrade pip
  ./.venv/bin/pip install -q -r requirements.txt
fi

export CHARACTERFORGE_PORT="${CHARACTERFORGE_PORT:-7433}"
# OLLAMA_URL (default http://127.0.0.1:11434), CHARACTERFORGE_MODEL (falls back to
# LOCAL_MODEL) and CHARACTERFORGE_NUM_CTX (default 49152, matches the pipeline pin) are read from the environment.
exec ./.venv/bin/python server/app.py
