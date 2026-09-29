# Agent Manager integration

CharacterForge never calls a model. Drafting runs as **Agent Manager tasks** (`am/`), the
same shape as `wikiforge/content-pipeline` and `agent-manager-hygiene`: AM's workers, GPU
arbitration and pinned `num_ctx` run the call; CharacterForge only files requests and reads
results. Everything is **low priority background work** unless a request opts into premium.

## Sources (domain `character_content`)

| source | priority | what it does |
|---|---|---|
| `character_interview` | **95** (low) | manual interview drafts requested from the UI |
| `character_interview_premium` | **12** | the same, for a request filed with "Premium priority" (just under adhoc's 10) |
| `character_autofill` | **95** (low) | AUTO mode: fills the blanks of characters started in the Second Brain |

95 sits below every bulk source (wiki 90, hygiene 66-81). Premium is a per-request flag
(`priority: "premium"` on the API, a checkbox in the UI), not a setting on the source, so any
single interview can be bumped without changing anything else.

**Review is deterministic: no majority vote.** All three set `deterministicReviewValidate`
(a registration field agent-manager's `review-task.js` already honors, the same one
`brain_dump_sort` uses). It only checks the draft is well-formed and usable (a JSON object
with at least one requested answer; a tag list; a backstory of real length), because a human
edits the result anyway. `noAutoRetry` is set: a failed draft is not blindly redrafted.

## Manual flow

```
UI ── POST /api/interview/section|text ──▶ jobs/requests/<id>.json
                                              │  AM polls source.next()
                                              ▼
        character_interview[_premium] task ──▶ plan ─▶ implement ─▶ deterministic review
                                              │  domain apply
                                              ▼
UI ◀── GET /api/interview/job/<id> ────── jobs/results/<id>.json
```

Section requests carry only the **blank** questions plus answers already fixed, so a draft
never overwrites a hand-written answer. `apply` always writes a result (`done` or `error`).
Latency is queue latency (minutes); "Draft all" therefore files every section at once.

## Auto mode (`character_autofill`)

Scans `$SECOND_BRAIN_DIR/Characters/*.md` (default `<repos>/SecondBrain`)
for character sketches: a note with a `## Keywords` heading or the words "Character concept",
under 6000 chars (bigger notes are documents, not sketches). That covers both PromptForge
keyword sheets and brain-dump-derived concepts like Pippin.

- One narrow task per step, **chained**: `identity → appearance → … → production → keywords →
  backstory`. Step N is only offered once N-1 was applied, and sees every earlier answer plus
  the author's own note (told never to contradict it). One character at a time per step; other
  characters proceed in parallel.
- The D&D and living-character sections are optional and are never auto-drafted.
- Output is a **proposal**: `drafts/<slug>.json` (git-ignored). It never writes to the vault
  or into `characters/`. The UI lists ready drafts under "Auto-drafts to review"; opening one
  loads it in the editor, **Save** creates the real character and accepts the draft,
  **Dismiss** retires it. `ready`/`accepted`/`dismissed` are terminal, so it is never re-drafted.
- Skipped when a character with that slug already exists in `characters/` or `samples/`.
- A step that produces nothing is recorded as an error and the chain moves on (a draft with a
  gap beats a stuck chain). A task rejected by review sits in AM's blocked bucket, which
  stalls that one character until you act.

## Chat

There is deliberately **no separate chat mode**. Agent Manager's chat has real Read/Grep/Bash
tools, so it needs only what already exists: read `data/questions.json` (the question set),
interview the user conversationally, and save with `POST /api/characters` (or
`GET /api/characters`, `GET /api/questions`). If it wants model-drafted answers it files the
same jobs as the UI (add `"priority": "premium"` to jump the queue). See `Docs/CHAT_USAGE.md`.

## Core dependency

Needs agent-manager's **`src/domain-apply-route.js`** (`registerDomainApply`), added by the
`feat/domain-apply-route` PR: a generic, reusable version of the `wiki_content` seam so a
plugin's non-git domain is applied before the git-branch-diff flow. `register.js` requires it
inside a try/catch; on an older core the sources still register and file tasks but cannot
apply them, and it warns at load. Review needed **no** core change.

## Wiring checklist (none of it applied to live config)

1. Merge the core PR (`feat/domain-apply-route` in the agent-manager repo).
2. `plugins.json` entry:
   ```json
   { "name": "characterforge",
     "registerPath": "<repos>/characterforge/register.js",
     "enabled": true,
     "description": "Character authoring tool; character_interview/_premium and character_autofill task sources.",
     "tab": { "key": "characterforge", "label": "🧙 CharacterForge", "kind": "script",
              "script": "ui/characterforge-tab.js" },
     "url": "http://localhost:7433",
     "process": { "command": "<repos>/characterforge/.venv/bin/python",
                  "args": ["server/app.py"], "cwd": "<repos>/characterforge",
                  "healthPath": "/api/health" } }
   ```
3. Add `<repos>/characterforge/register.js` to `AGENT_MANAGER_REGISTER_PATH`.
4. Register `characterforge-pipeline/` (`task-domains.json` with `character_content`, empty
   `queue/`) as an AM project, like `wikiforge-pipeline`.
5. Add the three sources to the dashboard's `SOURCE_DESCRIPTIONS` / `_SOURCE_TO_DOMAIN_KEY`
   display catalog (a documented exception in PLUGIN_API.md).

## Open questions

- Which AM project is "active" when a request arrives? Sources are generated for the active
  project (idle-pool borrowing exists); confirm these are eligible regardless.
- The review branch labels every deterministic approval `deterministic-brain-dump-sort` in
  `reviewProvider`/history (cosmetic, in core `review-task.js`).
