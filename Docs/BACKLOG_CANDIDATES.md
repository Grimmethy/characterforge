# Backlog

### AC-1 · Define character JSON frontmatter schema
Strength: Strong
Files: (none)

Problem:
The product needs a deterministic, versionable representation of a character that the rest of the system (import, interview, render) can read and write. Without a schema, every downstream step (import, interview, render) would have to guess at the JSON shape, leading to drift and silent data loss.

Solution:
Add a JSON Schema file (e.g. `schema/character.json`) that declares the top-level structure: a `frontmatter` object containing `answers` (keyed by question ID, each value typed by question type), `promptforge` (with `weight`, `default_outfit`, `negative_add`), and `bookkeeping` (with `autofill`, `imported_from`, `source_note`); a `body` object with `keywords` (array of strings for Danbooru tags) and `backstory` (string for prose); and an optional `dnd5e` section keyed by question ID. The schema must be the single source of truth for validation in import, interview, and render.

Benefits:
- Import can validate before writing.
- Interview can check which answer slots are filled vs. blank.
- Render can read `promptforge` fields without guessing.
- Samples can be validated at build time.

---

### AC-2 · Define question/section schema
Strength: Strong
Files: (none)

Problem:
The interview system needs to know what questions exist, how they group into sections, and how each question's answer maps to a slot in the character schema. Without this, the interview UI and the Agent Manager task submission have no contract.

Solution:
Add a JSON Schema file (e.g. `schema/question.json`) that declares a `section` object with `id`, `title`, `order`, and an array of `questions`; each `question` has `id`, `type` (text, boolean, enum, dnd5e), `title`, `prompt`, `default`, `required`, and an `answer_slot` reference into the character schema's `answers` map. Define a canonical question library (e.g. `questions/default.json`) that the `GET /api/questions` endpoint serves. The `answer_slot` field is the binding between question and character.

Benefits:
- The API can return the full interview structure without hard-coding it.
- New questions can be added by editing the library, not the code.
- Import and interview both reference the same `answer_slot` contract.

---

### AC-3 · Define job/task schema for interview polling
Strength: Strong
Files: (none)

Problem:
The interview system submits work asynchronously and the client must be able to poll for results. Without a schema, the polling endpoint has no contract for status codes, progress fields, or error shapes.

Solution:
Add a JSON Schema file (e.g. `schema/job.json`) that declares a `job` object with `job_id` (UUID), `status` (enum: `pending`, `running`, `completed`, `failed`), `submitted_at`, `completed_at`, `priority` (low/default or premium), and `result` (present only when `completed`, typed by the originating question type). Define the `task` object submitted to Agent Manager with `task_id`, `domain` (`character_content`), `payload` (the question/section + seed character), and `priority`. This schema is the contract between CharacterForge, Agent Manager, and the polling endpoint.

Benefits:
- Polling endpoint can return a single, well-typed response.
- Agent Manager receives a known payload shape.
- Clients can render progress without guessing.

---

### AC-4 · Implement character CRUD endpoints
Strength: Strong
Files: (none)

Problem:
The system needs a way to list, create, read, and delete characters. This is the foundational API surface everything else (interview, import, dashboard) calls into.

Solution:
Implement four HTTP endpoints under `/api/characters`: `GET /` returns a paginated list of character slugs with minimal metadata; `POST /` accepts a JSON body validated against the character schema (AC-001) and writes to `characters/<slug>.json`; `GET /<slug>` returns the full character document; `DELETE /<slug>` removes the file and returns 204. Slugs are derived from the character's `name` field, URL-safe, and must be unique. All endpoints validate against the schema from AC-001 before reading or writing.

Benefits:
- Provides the storage layer for all downstream steps.
- Schema validation at write time prevents corrupt characters.
- Dashboard and import can operate against a stable API.

---

### AC-5 · Implement questions endpoint
Strength: Strong
Files: (none)

Problem:
The interview UI and any external client need to know what questions are available and how they group into sections. Without this endpoint, the interview flow cannot be driven programmatically.

Solution:
Implement `GET /api/questions` that returns the full question library as declared in AC-002. The response is the array of sections, each with its ordered questions and their `answer_slot` bindings. Cache the result in memory at startup; reload on a configurable signal (e.g. file modification). No authentication is required.

Benefits:
- Enables the interview UI to render sections dynamically.
- Gives import and render a single source of truth for question structure.
- Decouples question authoring from API code.

---

### AC-6 · Implement config endpoint
Strength: Strong
Files: (none)

Problem:
The dashboard and interview clients need runtime configuration (model endpoints, feature flags, sample directory path) without hard-coding values.

Solution:
Implement `GET /api/config` that returns a JSON object with `model_endpoint`, `agent_manager_endpoint`, `samples_dir`, `interview_defaults` (priority, max_retries), and `features` (boolean flags for manual vs. auto interview modes). Values are read from a single config file (e.g. `config/characterforge.json`) at startup and re-read on a configurable reload signal. Sensitive values (API keys) are excluded.

Benefits:
- Clients can adapt behavior to the deployed environment.
- Feature flags allow gradual rollout of interview modes.
- Centralizes configuration so port 7433 and model endpoints are not scattered.

---

### AC-7 · Implement sample character forking
Strength: Strong
Files: (none)

Problem:
Samples in `samples/` must remain read-only, but users need to create editable copies. Without a forking mechanism, users would either modify samples (breaking the read-only guarantee) or manually copy files (error-prone).

Solution:
When `POST /api/characters` is called with a `fork_from` field pointing to a slug under `samples/`, the handler copies the source file from `samples/<slug>.json` to `characters/<new-slug>.json`, rewrites the `bookkeeping.imported_from` field to record the source, sets `bookkeeping.autofill` to `false`, and generates a new slug if the target slug already exists (append `-copy-<n>`). The `samples/` directory is never written to by the API.

Benefits:
- Users can start from a curated sample without risking corruption.
- `imported_from` provides provenance for downstream tooling.
- Read-only guarantee on samples is enforced at the API layer.

---

### AC-8 · Implement import endpoint
Strength: Strong
Files: (none)

Problem:
Characters exist in external sources (PromptForge YAML, Second Brain markdown) and need to be brought into CharacterForge without modifying the originals. The import must be idempotent and deterministic so re-runs don't create duplicates or corrupt data.

Solution:
Implement `POST /api/import` that accepts a JSON body with `source` (enum: `promptforge`, `second_brain`) and optional `slug` override. For `promptforge`, read `data/characters/*.yaml`, parse each file, map fields to the character schema (AC-001) using a documented field-mapping table, and write to `characters/<slug>.json`. For `second_brain`, read `Characters/*.md`, extract frontmatter and body, and write. Skip any slug that already exists. Set `bookkeeping.autofill: true` and `bookkeeping.imported_from` on every imported character. Never write to the source directories. Return a summary of imported/skipped/failed slugs.

Benefits:
- New characters appear in the system without manual entry.
- Idempotency means the import can be run on a timer (AC-017) safely.
- Provenance is recorded on every imported character.

---

### AC-18 · Implement interview section endpoint
Strength: Strong
Files: (none)

Problem:
The interview system needs a way to submit a section's seed character and questions for AI drafting. Without this, the interview flow cannot begin.

Solution:
Implement `POST /api/interview/section` that accepts a JSON body with `character_slug`, `section_id`, and optional `existing_answers` (partial answers the human has already provided). Validate against the question schema (AC-002) and character schema (AC-001). Create a job (per AC-003) and submit it to Agent Manager. Return the `job_id` immediately. The job payload includes the seed character, the section's questions, and the existing answers.

Benefits:
- Starts the async interview pipeline.
- Decouples the API from the model execution.
- Enables the polling flow (AC-011).

---

### AC-19 · Implement interview text endpoint
Strength: Strong
Files: (none)

Problem:
Some interview questions require free-text derivation (e.g. backstory generation) rather than section-based drafting. Without a dedicated endpoint, text derivation would be forced into the section flow, adding unnecessary complexity.

Solution:
Implement `POST /api/interview/text` that accepts a JSON body with `character_slug`, `question_id`, and optional `context` (additional text the human wants the model to consider). Validate against the question schema (AC-002). Create a job (per AC-003) and submit it to Agent Manager. Return the `job_id` immediately. The job payload includes the seed character, the question, and the context.

Benefits:
- Free-text derivation has its own clean path.
- Polling flow (AC-011) works uniformly for both section and text jobs.
- Human can provide context without re-entering the entire character.

---

### AC-20 · Implement job polling endpoint
Strength: Strong
Files: (none)

Problem:
Clients need to check the status of submitted interview jobs. Without this, the async flow has no way to surface results to the user.

Solution:
Implement `GET /api/interview/job/<job_id>` that returns the job state per the job schema (AC-003). If `status` is `completed`, include the `result` (the drafted answers or text). If `status` is `failed`, include an `error` field with a human-readable message. If the job ID is not found, return 404. The endpoint reads from an in-memory job store (backed by a file for persistence across restarts).

Benefits:
- Enables real-time interview UI updates.
- Clients can retry on failure with a known error shape.
- Decouples job storage from the API process.

---

### AC-21 · Implement Agent Manager task submission
Strength: Strong
Files: (none)

Problem:
Interview work must be delegated to Agent Manager, not executed directly in CharacterForge. Without this, CharacterForge would need to manage model connections, retries, and priority queuing itself.

Solution:
Implement a task submission helper that formats a job (per AC-003) as an Agent Manager task with `domain: character_content`, `payload` (the question/section + seed character), and `priority` (low by default, premium if the request includes a `premium: true` flag). Submit via Agent Manager's task API. Handle submission failures by returning 502 with the underlying error. Log all submissions for debugging. No majority-vote review is implemented; validation is deterministic only.

Benefits:
- CharacterForge stays focused on character data, not model execution.
- Priority queuing is handled by Agent Manager.
- Failures are surfaced to the client with context.

---

### AC-22 · Implement manual interview mode
Strength: Strong
Files: (none)

Problem:
Some users want to drive the interview themselves, editing answers between sections before saving. Without this mode, the system is either fully automatic (no human control) or fully manual (no AI assistance).

Solution:
Implement a UI-driven interview flow where the human selects a character, chooses a section, and the system makes one model call per section using the seed character and already-fixed answers. Only blank answers are filled. The human can accept, edit, or reject each drafted answer. Fixed answers are passed as `existing_answers` in subsequent section submissions (AC-009). The flow ends when all sections are complete, at which point the character is saved.

Benefits:
- Human retains control over character creation.
- AI assists without overriding human decisions.
- Each section sees the full context of previously fixed answers.

---

### AC-23 · Implement auto-fill mode
Strength: Strong
Files: (none)

Problem:
Characters imported from Second Brain or brain dumps often have many blank answers. Without auto-fill, the human would need to manually complete every blank, which defeats the purpose of import.

Solution:
Implement `character_autofill` as a background operation that iterates over a character's blank answers (identified via the question schema, AC-002) and submits each as an interview job (AC-009/AC-010). Output is a proposal: a draft character with filled answers that the human accepts or dismisses. The proposal is stored as a separate document (e.g. `characters/<slug>.autofill.json`) and does not overwrite the original until accepted.

Benefits:
- Imported characters become usable with minimal human effort.
- Human can review and adjust before the proposal is finalized.
- Autofill is non-destructive; the original is preserved.

---

### AC-24 · Wire up dashboard tab
Strength: Strong
Files: plugins.json

Problem:
The dashboard needs a way to surface CharacterForge as a navigable tab. Without this, users cannot access the system from the main UI.

Solution:
Add a `characterforge` entry to the dashboard's tab configuration, pointing to a new pipeline entry `characterforge-pipeline`. Add a `plugins.json` entry declaring CharacterForge as a CRM plugin with the PromptForge pattern. Configure the service to listen on port 7433. The tab entry includes the title "CharacterForge", an icon reference, and the URL path `/characterforge`.

Benefits:
- Users can navigate to CharacterForge from the dashboard.
- The plugin declaration enables discovery and dependency resolution.
- Port 7433 is the canonical address for the service.

---

### AC-25 · Wire up Agent Manager integration
Strength: Strong
Files: (none)

Problem:
CharacterForge must register with Agent Manager as a consumer of the `character_content` domain. Without this, interview tasks have no destination.

Solution:
Depend on Agent Manager core PR #503 for the `character_content` domain registration. Add a domain entry in Agent Manager's domain registry that maps `character_content` to CharacterForge's task submission endpoint (AC-012). Test with a real model by running a sample interview job end-to-end. The integration is verified when a submitted job (AC-009) completes and returns a result via the polling endpoint (AC-011).

Benefits:
- Interview tasks have a guaranteed destination.
- End-to-end testing confirms the full pipeline works.
- Domain registration is the contract between CharacterForge and Agent Manager.

---

### AC-26 · Implement vault trigger integration
Strength: Strong
Files: (none)

Problem:
New characters in the vault need to be imported automatically without manual intervention. Without this, the import flow (AC-008) is a one-time operation, not a continuous process.

Solution:
Create a systemd user path unit that watches the vault directory for new files. Pair it with a 30-minute timer unit that triggers the import endpoint (AC-008) with `source: second_brain`. The import is idempotent (AC-008), so re-importing an existing slug is a no-op. Append-only notes (entries appended to existing files) are detected by comparing file hashes and skipped if unchanged. Log each import run with the number of imported/skipped/failed slugs.

Benefits:
- New vault characters appear in CharacterForge automatically.
- Idempotency prevents duplicate imports.
- Append-only detection prevents re-processing unchanged files.

---

### AC-27 · Create default sample characters
Strength: Strong
Files: (none)

Problem:
The system needs curated starting points for users to fork from. Without samples, new users have no reference for the character format.

Solution:
Add sample character files to the `samples/` directory (read-only from the API). Include Barbarian Goat, Bard Goat, and Hooble (already exist). Add additional samples as needed to cover common archetypes. Each sample is a valid character JSON (per AC-001) with all answers filled. Samples are validated against the schema at build time. The `samples/` directory is shipped as part of the distribution.

Benefits:
- Users can start from a known-good character.
- Samples demonstrate the full character format.
- Read-only guarantee is enforced by the API (AC-007).

NOTE: The review concluded "NO ISSUES FOUND" — no flags were applied because none were identified as problematic.
