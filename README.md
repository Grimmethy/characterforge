# CharacterForge

Standalone local **character authoring tool**: a structured design questionnaire plus a
interview pass (seed idea in, drafted answers out, you edit, then save). The
interview runs as a low-priority **Agent Manager task** (manual, premium per request, or auto-fill from Second Brain notes) (`am/`, see `Docs/AM_INTEGRATION.md`); this app never calls a model.
Produces a `Characters/*.md`-compatible note with a `## Keywords` block (read by
PromptForge) and a `## Backstory`, plus optional D&D 5e sheet fields.

```bash
./run.sh     # self-bootstraps .venv, serves 127.0.0.1:7433
```

Env: `CHARACTERFORGE_PORT` (7433), `CHARACTERFORGE_DIR` (characters dir),
`CHARACTERFORGE_JOBS_DIR` (request/result exchange with Agent Manager; default `jobs/`),
`CHARACTERFORGE_DRAFTS_DIR` (auto-mode proposals; default `drafts/`), `SECOND_BRAIN_DIR` (auto-mode source).

Your characters go in `characters/` (git-ignored). Shipped examples are in `samples/`.
**CharacterForge is the canonical character store**: `Import existing` folds in PromptForge's
YAML presets and the Second Brain's character notes (idempotent, never modifies them), and
PromptForge then reads this directory. New vault notes are imported automatically by a systemd
user path unit: `./deploy/install-vault-trigger.sh` (`--uninstall` to remove).

Tests: `node --test test/*.test.js` and `python3 -m unittest discover -s test -p 'test_*.py'`.

Layout: `server/app.py` (Flask API), `server/core/{questions,store,importer,jobs,drafts}.py`, `am/` (the AM task source), `register.js`,
`web/` (vanilla JS, no build), `ui/characterforge-tab.js` (dashboard tab),
`Docs/PRODUCT_SPEC.md` (decisions + open items).
