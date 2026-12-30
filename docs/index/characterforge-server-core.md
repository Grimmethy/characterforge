# characterforge: server/core/

<!-- wiki-index:start -->
Back to the [[doc/index/characterforge|repo map]].

## inventory

- `server/core/inventory_cards.py` -- A Python module defining a make_card function that creates or updates draft cards for inventory pieces.
- `server/core/inventory_routes.py` -- Flask route that accepts a piece and photos, creates a card, and stores photos with provenance digests.

## other

- `server/core/__init__.py` -- an empty file
- `server/core/accounts.py` -- Manages per-account storage paths and tier-based character creation limits.
- `server/core/agecharts.py` -- Loads and validates per-species JSON age charts and provides O(1) stage lookup by species and age.
- `server/core/archetypes.py` -- Generates character variants by combining archetypes with forms and conditions.
- `server/core/death.py` -- The file defines death event types, validation, recording, reversal, and account functions for a history log system.
- `server/core/drafts.py` -- Manages character autofill draft files including creation, listing, and resolution.
- `server/core/handoff_client.py` -- Posts image or slot hand-offs to PromptForge via multipart form uploads.
- `server/core/history.py` -- It defines an append-only per-character event log with envelope validation, locking, and history compaction.
- `server/core/images.py` -- Manages neutral reference images for characters via PromptForge rendering and manual upload.
- `server/core/importer.py` -- It imports characters from YAML presets and markdown notes into a store, skipping existing slugs.
- `server/core/jobs.py` -- It defines file-based job submission and status functions for an interview system.
- `server/core/linked_images.py` -- A Python module defining functions and classes for managing linked character images stored as files and JSON records.
- `server/core/questions.py` -- Loads character design questions from a JSON file into structured sections for the application.
- `server/core/regen.py` -- Files sprite regeneration requests through a two-step Agent Manager pipeline.
- `server/core/rulesets.py` -- Loads JSON rulesets and derives character sheet values from them.
- `server/core/sheet_page.py` -- Renders a printable character sheet as a single letter-size HTML page with print CSS.
- `server/core/store.py` -- The file defines character storage functions and constants for parsing Markdown notes with YAML frontmatter.
- `server/core/test_jobs_death_account.py` -- Tests for the death-account request writer and finisher in core/jobs.py.
<!-- wiki-index:end -->
