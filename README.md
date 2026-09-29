# CharacterForge

Standalone local **character authoring tool**: a structured design questionnaire plus a
interview pass (seed idea in, drafted answers out, you edit, then save). The
interview runs as an **Agent Manager task** (`am/`, see `Docs/AM_INTEGRATION.md`); this app never calls a model.
Produces a `Characters/*.md`-compatible note with a `## Keywords` block (read by
PromptForge) and a `## Backstory`, plus optional D&D 5e sheet fields.

```bash
./run.sh     # self-bootstraps .venv, serves 127.0.0.1:7433
```

Env: `CHARACTERFORGE_PORT` (7433), `CHARACTERFORGE_DIR` (characters dir),
`CHARACTERFORGE_JOBS_DIR` (request/result exchange with Agent Manager; default `jobs/`).

Your characters go in `characters/` (git-ignored). Shipped examples are in `samples/`.

Layout: `server/app.py` (Flask API), `server/core/{questions,store,jobs}.py`, `am/` (the AM task source), `register.js`,
`web/` (vanilla JS, no build), `ui/characterforge-tab.js` (dashboard tab),
`Docs/PRODUCT_SPEC.md` (decisions + open items).
