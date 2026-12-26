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

## Canonical character store (decision 2026-09-29)

CharacterForge is an EARLIER step in the design process than PromptForge, so it is the single
character store and PromptForge only reads it. The characters that already existed were folded in:

- **PromptForge presets** (`data/characters/*.yaml`) -> keywords, `weight`, `default_outfit`,
  `negative_add`.
- **Second Brain** character sketches (`Characters/*.md`, incl. brain-dump concepts) -> hook +
  keywords. Non-character notes are recognized and skipped.

`Import existing` (UI) / `POST /api/import` is deterministic (no model), idempotent, and never
modifies or deletes the sources; an existing slug is skipped. Imported characters get
`autofill: true`. PromptForge reads `characters/` + `samples/` (its
`server/core/cf_characters.py`, on the `feat/read-characters-from-characterforge` branch) and
keeps its `/api/presets` shape; its old preset editor now points here.

## What it produces

One Markdown note per character: JSON frontmatter (valid YAML; also parseable by the Node AM
source with no YAML dependency) with the structured `answers` (keyed by question id), the
PromptForge render fields (`weight`, `default_outfit`, `negative_add`) and bookkeeping
(`autofill`, `imported_from`, `source_note`) + body with `## Keywords` (Danbooru tags, the block
PromptForge's `secondbrain.py` reader prefers) and `## Backstory` (prose). The D&D 5e
fields are an optional question section stored in the same `answers`.

## Interview pass, two modes

Seed idea in, drafted answers out, human edits before saving. One model call **per
section** (narrow turns), each seeing the seed + answers already fixed. Only blank answers
are filled. Keywords and backstory are separate derive-from-answers calls.

**CharacterForge does not call a model.** Every draft is an Agent Manager task (decision
2026-09-29: the pipeline is never idle, so direct Ollama calls collide with its workers and
force reloads). Decisions 2026-09-29, Grimmethy:

- **Low priority by default**, with a per-request premium flag. No majority-vote review
  (deterministic validation only, since a human edits every draft).
- **Two modes:** *manual* (the UI interview) and *auto* (`character_autofill`: fills the blanks
  of characters started in the Second Brain / brain dumps; output is a proposal a human
  accepts or dismisses).
- **No separate chat mode:** chat reads the question file and uses the existing API
  (`Docs/CHAT_USAGE.md`).

See `Docs/AM_INTEGRATION.md`.

## API

`GET /api/questions`, `GET|POST /api/characters`, `GET|DELETE /api/characters/<slug>`,
`POST /api/interview/section`, `POST /api/interview/text` (both return a `job_id`),
`GET /api/interview/job/<id>` (poll), `GET /api/config`.

## Open items

1. ~~PromptForge read path~~ **Decided:** PromptForge reads CharacterForge's directory
   (see above). Second Brain notes are imported once, not read live; a *new* vault character
   note needs another `Import existing` run (idempotent) to reach CharacterForge.
2. **Living-character schema.** **Status:** settled by envelope. Each character keeps an append-only
   `<slug>.history.jsonl` of opaque sim-core events (`server/core/history.py`), and death notes are
   a special event type. CharacterForge validates only the envelope (`event_id`, `sim_date`, `type`,
   `payload`, `version`) and passes `payload` through untouched; the payload format is pending sim-core. Reconcile with the character_generator_system idea before the Story plugin starts.
   **Event types (FF-3/3d).** `converted` (payload passed through, e.g. from/to faction or form), `captured` and `released` (captivity) are history events: they are never dropped by compaction and are listed in the `life_summary` of a compacted record. `compacted` is posted only by the sim, through `POST /api/characters/<slug>/history/compact` with `{archive_link, sim_date}`; the server builds `life_summary` (every converted/captured/released and death/reversal event, in file order) and records `kept_count` and `kept_ids`. `archive_link` is the path or URI of the archived raw history log, supplied by the sim; CharacterForge never deletes the raw log and never rewrites or truncates its lines. A raw `compacted` posted to the generic history route is refused. The sim posts each event when it happens; nothing polls.

3. **D&D sheet render/export** (Markdown table vs printable PDF): not built.
4. **Wiring applied 2026-09-29** (plugins.json entry, `character_content` domain); it becomes
   active once the live agent-manager checkout has core PR #503 (see AM_INTEGRATION.md). Not yet
   exercised with a real model.
5. ~~New vault notes~~ **Done:** a systemd user path unit (plus one import at login, no timer) imports them
   automatically (`deploy/install-vault-trigger.sh`; see AM_INTEGRATION.md). Notes an entry is
   *appended* to are not re-imported (imports never overwrite).
6. More sample characters (only sample character, Bard Goat, Pippin so far).
