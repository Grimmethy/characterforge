# Using CharacterForge from chat

No special mode: chat reads what exists and calls the HTTP API (default `127.0.0.1:7433`).

- **Question set:** `data/questions.json` (sections in order; `optional` ones are D&D and
  living-character hooks). Ask them conversationally; `core` sections are the fast sketch.
- **Existing characters:** `GET /api/characters`, `GET /api/characters/<slug>`.
- **Import existing** (PromptForge presets + vault notes): `POST /api/import` (idempotent).
- **Save:** `POST /api/characters` with `{name, answers: {<question id>: text}, keywords, backstory}`.
  `keywords` is the Danbooru-style block PromptForge reads. Samples are read-only (saving forks
  one into `characters/`).
- **Want model-drafted answers?** `POST /api/interview/section` `{seed, section, answers}` or
  `/api/interview/text` `{kind: keywords|backstory, name, answers}`, then poll
  `GET /api/interview/job/<id>`. It runs as a **low-priority** Agent Manager task; add
  `"priority": "premium"` to jump the queue. In a live chat the conversation model is usually
  faster: just write the answers yourself.
- **Auto-drafts** (blank sections of `autofill` characters) are proposals in `GET /api/drafts`; a human accepts
  or dismisses them in the UI.
