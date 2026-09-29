"""Local-model access for CharacterForge (Ollama only, no cloud calls).

One place the LLM call lives. num_ctx is pinned to a single value and keep_alive set so
this app doesn't fight the agent-manager pipeline's resident model (same lesson as
ScriptForge). Every call is deliberately small: one interview section per call.
"""

import json
import os
import urllib.error
import urllib.request

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
# Default to the model the agent-manager pipeline keeps resident so this app never evicts it.
MODEL = os.environ.get("CHARACTERFORGE_MODEL", os.environ.get("LOCAL_MODEL", "qwen3.8:27b-q4_K_M"))
# MUST equal the agent-manager pipeline's PINNED_NUM_CTX (src/gpu-capacity.js): Ollama fully reloads
# the 27B (~55-100s) on ANY num_ctx change, so a different value evicts the pipeline's model.
NUM_CTX = int(os.environ.get("CHARACTERFORGE_NUM_CTX", "49152"))


def probe(timeout=1.5):
    try:
        with urllib.request.urlopen(OLLAMA_URL + "/api/tags", timeout=timeout):
            return "up"
    except (urllib.error.URLError, OSError, ValueError):
        return "down"


def chat(system, user, *, want_json=False, timeout=300):
    """Single non-streaming /api/chat call; returns the reply text."""
    if not MODEL:
        raise RuntimeError("no model configured: set CHARACTERFORGE_MODEL or LOCAL_MODEL")
    body = {"model": MODEL, "stream": False, "keep_alive": "5m",
            "options": {"num_ctx": NUM_CTX, "temperature": 0.8},
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}]}
    if want_json:
        body["format"] = "json"
    req = urllib.request.Request(OLLAMA_URL + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())["message"]["content"]
