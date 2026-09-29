# Agent Manager integration

CharacterForge never calls a model. The interview pass is a **task source**
(`character_interview`, `am/`) that runs through Agent Manager, the same shape as
`wikiforge/content-pipeline` (pull-based source + domain apply seam) and
`agent-manager-hygiene`. AM's workers, GPU arbitration and pinned `num_ctx` run the call;
CharacterForge only files requests and reads results.

## Flow

```
UI ── POST /api/interview/section ──▶ jobs/requests/<id>.json          (server/core/jobs.py)
                                          │  AM polls source.next()
                                          ▼
              character_interview task (domain character_content) ──▶ plan ─▶ implement ─▶ review
                                          │  apply seam
                                          ▼
UI ◀── GET /api/interview/job/<id> ── jobs/results/<id>.json           (am/character-interview.js)
```

- `next()` emits the oldest request with no result and no task already in the queue.
- Section requests carry only the **blank** questions plus the answers already fixed, so a
  draft never overwrites a hand-written answer, and later drafts stay consistent.
- `apply` always writes a result, `done` or `error`, so the UI stops polling and a request
  is never re-filed as a duplicate.
- `noAutoRetry: true`: a failed draft isn't blindly redrafted; the user just clicks again.
- Priority 10 (interactive, a person is waiting). Tunable; check against the Job List.
- Latency is queue latency (minutes). "Draft all" therefore files every section at once
  instead of serializing them.

## Required core change (NOT done yet)

`apply-task.js` hardcodes each non-git domain (`research`, `wiki_content`, ...).
`character_content` needs the same interception, which today means a new
`agent-manager/src/character-content-apply-route.js` (`setCharacterContentApply`) copied
from `wiki-content-apply-route.js` plus one `if (task.domain === 'character_content')`
block in `apply-task.js`.

**Recommendation:** instead add ONE generic `domain-apply-route.js`
(`registerDomainApply(domain, fn)`), so the next plugin domain needs no core edit.
`register.js` currently requires the specific module inside a try/catch and warns if it
is absent, so the plugin loads and files tasks today but cannot apply them.

## Wiring checklist (plugin side, none of it applied to live config)

1. AM core: the apply seam above (PR via the `agent-manager-manual` worktree).
2. `plugins.json` entry, adding the tab and registerPath:
   ```json
   { "name": "characterforge",
     "registerPath": "<repos>/characterforge/register.js",
     "enabled": true,
     "description": "Character authoring tool; character_interview task source.",
     "tab": { "key": "characterforge", "label": "🧙 CharacterForge", "kind": "script",
              "script": "ui/characterforge-tab.js" },
     "url": "http://localhost:7433",
     "process": { "command": "<repos>/characterforge/.venv/bin/python",
                  "args": ["server/app.py"], "cwd": "<repos>/characterforge",
                  "healthPath": "/api/health" } }
   ```
3. `characterforge-pipeline/` (created: `task-domains.json` with `character_content`,
   empty `queue/`) registered as an AM project, like `wikiforge-pipeline`.
4. Add `character_interview` to the dashboard's `SOURCE_DESCRIPTIONS` /
   `_SOURCE_TO_DOMAIN_KEY` display catalog (documented exception in PLUGIN_API.md).
5. `AGENT_MANAGER_REGISTER_PATH` must include this repo's `register.js`, or AM won't see
   the source.

## Open questions

- Which AM project is "active" when a request arrives? Sources are generated for the
  active project (idle-pool borrowing exists); confirm `character_interview` is eligible
  regardless, or needs `scope`-style treatment like the core-scope sources.
- Whether the review stage (majority vote) is worth its cost for a draft the human edits
  anyway; a source-level review opt-out would cut latency a lot.
