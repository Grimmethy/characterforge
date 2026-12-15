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

Fills the **blanks** of characters that already exist in CharacterForge, typically ones just
imported from a Second Brain note or a PromptForge preset (they arrive with a keyword block and
maybe a sentence of prose, but none of the questionnaire).

- **Opt-in per character:** only characters with `autofill: true`. The importer sets it; a
  hand-authored character has a checkbox ("Let auto mode fill this character's blank
  sections"). So it never fills sections a person left empty on purpose.
- **What counts as blank:** a section with *no* answered question, an empty `## Keywords`, an
  empty `## Backstory`. Recomputed before every step, so hand edits between steps are respected.
- One narrow task per step, **chained**: each blank section in order, then keywords, then
  backstory. Each step sees every earlier answer (existing and drafted) plus the author's own
  words (the linked vault note if any, else hook + keywords), told never to contradict them.
  Other characters proceed in parallel.
- The D&D and living-character sections are optional and never auto-drafted.
- Output is a **proposal**: `drafts/<slug>.json` (git-ignored) holding only the new fills. It
  never writes into `characters/` or the vault. The UI lists ready drafts under "Auto-drafts to
  review"; opening one overlays the fills on the existing character with the new fields
  highlighted, **Save** applies them and accepts the draft, **Dismiss** retires it.
  `ready`/`accepted`/`dismissed` are terminal, so it is never re-drafted. A chain that drafted
  nothing is dismissed rather than shown as "ready".
- A step that produces nothing is recorded as an error and the chain moves on. A task rejected
  by review sits in AM's blocked bucket, which stalls that one character until you act.

## New vault notes: automatic import

A brain-dump-sorted character note lands in `SecondBrain/Characters/`; a systemd **user** path
unit (`deploy/install-vault-trigger.sh`) runs the idempotent import when that directory
changes, so the character appears in CharacterForge (flagged `autofill`, hook + keywords taken
from the note) without anyone pressing a button, and auto mode then fills its blanks.

- Event-driven and deliberately **independent of Agent Manager and the CharacterForge app**: an
  AM task source's `next()` only runs when a worker is idle (the pipeline is never idle), and
  the app is lazy-started. The import is deterministic (no model, no GPU).
- 5s debounce (`ExecStartPre`), no timer: `deploy/vault-import-run.sh` imports again until the vault
  directory did not change during a run (systemd does not re-fire a service that is already running,
  so a note written mid-import would otherwise wait for the next change), and the service also runs
  once at login to catch changes made while the machine was off.
- Install / remove: `./deploy/install-vault-trigger.sh` / `--uninstall` (options `--vault`,
  `--characters-dir`, `--name` exist so it can be tested against a scratch directory). Logs:
  `journalctl --user -u characterforge-vault-import.service`.
- An existing note that gets a new entry appended is NOT re-imported (its slug exists and
  imports never overwrite), but auto mode reads the linked note live when it seeds a draft.

## Chat

There is deliberately **no separate chat mode**. Agent Manager's chat has real Read/Grep/Bash
tools, so it needs only what already exists: read `data/questions.json` (the question set),
interview the user conversationally, and save with `POST /api/characters` (or
`GET /api/characters`, `GET /api/questions`). If it wants model-drafted answers it files the
same jobs as the UI (add `"priority": "premium"` to jump the queue). See `Docs/CHAT_USAGE.md`.

## Core dependency and fail-closed behavior

Needs agent-manager's **`src/domain-apply-route.js`** (`registerDomainApply`, PR #503, merged): a
generic, reusable version of the `wiki_content` seam so a plugin's non-git domain is applied
before the git-branch-diff flow. Two guards make the plugin safe to enable at any time:

- `register.js` **registers nothing** if the running core lacks that module (it warns once per
  process load), instead of registering sources whose tasks would draft, review and then fail at apply.
- Each source's `next()` emits tasks **only while the active project's `task-domains.json` defines
  `character_content`** (`am/common.js` `domainConfigured`, cached 30s). Agent Manager's review
  looks up every task's domain and blocks it with "Unknown task domain" otherwise, and plugin
  sources are registered in every process regardless of the active project or idle-pool borrowing.

## Wiring (applied 2026-09-29)

Live config is gitignored per-deployment state, applied directly (not via `POST /api/plugins/add`,
which restarts the pipeline and cannot set `url`/`process`); plugins load per process, so no restart:

1. `agent-manager/task-domains.json`: added `"character_content": {workDirKind: repoRoot, successCheck: git-branch-diff}`
   (the same additive edit `wiki_content` has). No separate project is needed: like the wiki
   sources, tasks run in the active project's queue.
2. `agent-manager/plugins.json`: added the `characterforge` entry (`registerPath` = this repo's
   `register.js`, tab `characterforge`, `url` :7433, lazy-started `process`, healthPath `/api/health`).
3. Core PRs: #503 (domain-apply seam) merged; #504 (Job List descriptions) open.
4. **The live agent-manager checkout must reach a commit containing #503.** The dashboard
   fast-forwards it (`_sync_live_checkout`) only when a branch is merged through the dashboard, so
   merge #504 with the dashboard button (a `gh pr merge` does not sync it). Until then the plugin
   stays inert (see above).

## Open questions

- Tasks run in whichever project's queue is active. Only projects whose `task-domains.json`
  defines `character_content` get them (today: agent-manager). Add the domain to another project
  only if CharacterForge work should run while it is active.
- The review branch labels every deterministic approval `deterministic-brain-dump-sort` in
  `reviewProvider`/history (cosmetic, in core `review-task.js`).


## Sprite regeneration prompts (`character_sprite_describe`, `character_regen_prompt`)

SceneForge's Regenerate panel sends a sprite picture to `POST /api/regen`; the answer is a redraw prompt and a
"which character is this" decision. Two Agent Manager tasks, both **premium priority** (a person is waiting at a
button, so the 95 low tier would never run), both with deterministic review:

| step | source | model profile | input -> output |
|---|---|---|---|
| 1 | `character_sprite_describe` | the pipeline's resident model (set `vision_model` in `data/regen.json` for another) | the picture (`promptContext.imagePaths`, a core feature: images ride on the draft calls) -> a neutral description |
| 2 | `character_regen_prompt` | the pipeline's resident model (`writer_model` for another, e.g. an ablated one) | description + the roster of existing characters -> one JSON object: `match` (slug or null), `confidence`, `reason`, `name`, `species`, `species_phrase`, `outfit`, `prompt`, `negative` |

Models: the pipeline's resident qwen3.8 is vision-capable (it ships a CLIP projector), so by default BOTH steps run on it and nothing is swapped. A first version used a separate 8B vision model and an ablated writer; every call then evicted the resident model and reloaded from the spinning disk (70-110 s each way), so one sprite took ~25 minutes. Name another model only if the resident one cannot do the job (an ablated model has no vision, so it can only be the writer). A made-up `match` slug is turned into "no match".
Files live under `jobs/regen/` (`requests/ images/ describe/ results/`); `GET /api/regen/<id>` reports
`describing -> writing -> done|error`. Needs the agent-manager core that reads `promptContext.imagePaths` (without
it the vision model answers from the text alone and invents a description). Each step swaps the resident Ollama model
(a cold reload, tens of seconds), so a request takes minutes, not seconds.

**Guardrails on the writer's answer (2026-10-16).** The prompt tells the model what a negative may and may not contain, and
`normalizeProposal` enforces it, because the first live run produced a goat whose negative said "large horns, spiral horns", a
watercolor sprite whose negative said "watercolor", and "no snout" (which removes snouts: the generator cannot read negation).
A negative tag is dropped when it starts with no/not/without, when every one of its words is in the prompt, or when it names an
art style the prompt or the description uses; the dropped tags are returned as `dropped_negatives`. A `species` that is not on
the roster (a pig with a goat lying across him was read as "a hare") sets `species_warning`, caps `confidence` at 0.4 and adds a
"Warning: ..." sentence to `reason`, which SceneForge shows next to the suggestion.

**A sprite is one character (2026-10-16, second live check).** The writer put the goat lying across a pig into the pig's prompt
("second figure at his legs: (anthropomorphic goat:1.2) ... two characters"), so the redraw would have drawn him again. The prompt
now says to write for the main figure only, and `normalizeProposal` enforces it: tags that announce a second figure (two/second/
another/multiple characters or figures, "draped across") are removed (`removed_prompt_tags`), `solo` is always in the prompt and
`multiple characters` always in the negative. Known limit: tags that merely describe the other figure ("curved horns", "green vest")
cannot be recognised in code and still depend on the writer following the rule.
