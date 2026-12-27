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

Layout: `server/app.py` (Flask API), `server/core/{questions,store,importer,jobs,drafts,accounts}.py`, `am/` (the AM task source), `register.js`,
`web/` (vanilla JS, no build), `ui/characterforge-tab.js` (dashboard tab),
`Docs/PRODUCT_SPEC.md` (decisions + open items).

Per-account libraries (FF-1): each request's `X-Account-Id` header picks an isolated library under `libraries/<account-id>/`. The owner (no header) keeps the existing `characters/` folder. Tier caps are configured in `data/tiers.json` (shipped empty: `{}`), which maps tier name to max characters. Until the owner fills in tiers, any non-owner account gets **403 account not configured**. When a configured account hits its cap, creation returns **409** with a clear message and the library is byte-identical to before (nothing is written or deleted). The cap is checked at creation time only; edits to existing characters never trigger it. No polling or timer is involved.

## Yours stays yours
Characters, pictures, drafts and your own render profiles are ignored by git. The repo ships one made-up sample.

## Part of a family
Each tool is its own small Flask app with a browser page, and also opens as a tab in Agent Manager's dashboard.
PromptForge (stills) -> SceneForge (layered scenes) -> VideoForge (moving clips) -> CutForge (the finished film).
StageForge (3D staging) and VoiceForge (voice, music, sound) are planned pieces.

MIT licence. The models and their weights have their own licences: check those before you use the output commercially.
