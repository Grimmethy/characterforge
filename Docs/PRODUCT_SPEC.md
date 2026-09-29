# CharacterForge: product spec (v1)

Standalone local **character authoring tool**, upstream of PromptForge / AdForge /
the future Story plugin. Design origin: `SecondBrain/Characters/CharacterForge.md`.

## Decisions (2026-09-28, Grimmethy)

- **Own repo and own dashboard tab** (`characterforge` + `characterforge-pipeline`
  + `plugins.json` entry, the crm-plugin / promptforge pattern). Port **7433**.
- **Characters are stored in this repo, git-ignored** (`characters/`). A curated set of
  **default sample characters ships in `samples/`** (read-only from the API; saving a
  sample forks it into `characters/`).
- **The local-model interview pass is in v1.**

## What it produces

One Markdown note per character: YAML frontmatter with the structured `answers`
(keyed by question id) + body with `## Keywords` (Danbooru tags, the block
PromptForge's `secondbrain.py` reader prefers) and `## Backstory` (prose). The D&D 5e
fields are an optional question section stored in the same `answers`.

## Interview pass

Seed idea in, drafted answers out, human edits before saving. One model call **per
section** (narrow turns), each seeing the seed + answers already fixed. Only blank answers
are filled. Keywords and backstory are separate derive-from-answers calls.

**CharacterForge does not call a model.** Every draft is a `character_interview` task run
through Agent Manager (decision 2026-09-29: the pipeline is never idle, so direct Ollama
calls collide with its workers and force reloads). See `Docs/AM_INTEGRATION.md`.

## API

`GET /api/questions`, `GET|POST /api/characters`, `GET|DELETE /api/characters/<slug>`,
`POST /api/interview/section`, `POST /api/interview/text` (both return a `job_id`),
`GET /api/interview/job/<id>` (poll), `GET /api/config`.

## Open items

1. **PromptForge read path.** PromptForge reads `$SECOND_BRAIN_DIR/Characters/*.md`.
   Characters now live here, so either PromptForge gains a second character dir
   (`CHARACTERFORGE_DIR`), or CharacterForge gets an "export to vault" action. Undecided.
2. **Living-character schema.** `continuity` answers exist, but the append-only history
   log format is unspecified; reconcile with the character_generator_system idea before
   the Story plugin starts.
3. **D&D sheet render/export** (Markdown table vs printable PDF): not built.
4. **AM core apply seam** (required for the interview to complete), the `plugins.json` entry
   and a GitHub remote: not done. `characterforge-pipeline/` exists locally. See AM_INTEGRATION.md.
5. More sample characters (only sample character, Bard Goat, Pippin so far).
