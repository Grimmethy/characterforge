# CharacterForge

Standalone local **character authoring tool**: a structured design questionnaire plus a
local-model interview pass (seed idea in, drafted answers out, you edit, then save).
Produces a `Characters/*.md`-compatible note with a `## Keywords` block (read by
PromptForge) and a `## Backstory`, plus optional D&D 5e sheet fields.

```bash
./run.sh     # self-bootstraps .venv, serves 127.0.0.1:7433
```

Env: `CHARACTERFORGE_PORT` (7433), `OLLAMA_URL` (`http://127.0.0.1:11434`),
`CHARACTERFORGE_MODEL` (falls back to `LOCAL_MODEL`, then `qwen3.8:27b-q4_K_M`),
`CHARACTERFORGE_NUM_CTX` (49152, **must match the agent-manager pipeline pin**),
`CHARACTERFORGE_DIR` (override the characters dir).

Your characters go in `characters/` (git-ignored). Shipped examples are in `samples/`.

Layout: `server/app.py` (Flask API), `server/core/{questions,store,interview,llm}.py`,
`web/` (vanilla JS, no build), `ui/characterforge-tab.js` (dashboard tab),
`Docs/PRODUCT_SPEC.md` (decisions + open items).
