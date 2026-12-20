# Codebase Map

Where each file of characterforge is, and what it is for. Written once by the wiki index from git's file list; add or correct
rows by hand. The last column of each table, Context, holds wiki links only.

## Section 1 — root folder

| File | What it is for | Context |
|---|---|---|
| `.gitignore` | Excludes virtual environments caches env files and generated artifacts from version control. | [[doc/index/characterforge-root]] |
| `README.md` | A local tool for designing characters via a structured questionnaire and interview process. | [[doc/index/characterforge-root]] |
| `package.json` | A package.json for the characterforge character authoring tool and its agent-manager task-source plugin. | [[doc/index/characterforge-root]] |
| `register.js` | Registers CharacterForge as an agent-manager task source for character content pipelines. | [[doc/index/characterforge-root]] |
| `requirements.txt` | Declares Python dependencies for a Flask web application and YAML processing. | [[doc/index/characterforge-root]] |
| `run.sh` | Starts the CharacterForge local character authoring tool on port 7433. | [[doc/index/characterforge-root]] |

## Section 2 — `Docs/`

| File | What it is for | Context |
|---|---|---|
| `Docs/AM_INTEGRATION.md` | Documents Agent Manager integration for CharacterForge character content generation workflows. | [[doc/index/characterforge-docs]] |
| `Docs/CHAT_USAGE.md` | Documentation for using CharacterForge via HTTP API and chat interface. | [[doc/index/characterforge-docs]] |
| `Docs/OBSERVABILITY_FIX_CANDIDATES.md` | Lists observability fixes for silent error handling across the codebase. | [[doc/index/characterforge-docs]] |
| `Docs/PERFORMANCE_FIX_CANDIDATES.md` | Lists performance fix candidates for a Node.js application. | [[doc/index/characterforge-docs]] |
| `Docs/PRODUCT_SPEC.md` | A product spec for a local character authoring tool that integrates with an agent manager. | [[doc/index/characterforge-docs]] |
| `Docs/REFERENCES.md` | Lists reference projects for CharacterForge and documents the scouted repos pipeline. | [[doc/index/characterforge-docs]] |

## Section 3 — `am/`

| File | What it is for | Context |
|---|---|---|
| `am/character-autofill.js` | Generates draft content for blank character sections in CharacterForge. | [[doc/index/characterforge-am]] |
| `am/character-interview.js` | Generates and applies character interview tasks for the CharacterForge agent manager. | [[doc/index/characterforge-am]] |
| `am/common.js` | Shared utilities for the CharacterForge agent manager including file paths, JSON helpers, and task validation. | [[doc/index/characterforge-am]] |
| `am/prompts.js` | Generates character interview prompts for planning and implementing creative writing tasks. | [[doc/index/characterforge-am]] |
| `am/regen-prompt.js` | Generates regeneration prompts from sprite images via vision and writer model steps. | [[doc/index/characterforge-am]] |

## Section 4 — `characters/`

| File | What it is for | Context |
|---|---|---|
| `characters/.gitkeep` | an empty file | [[doc/index/characterforge-characters]] |

## Section 5 — `data/`

| File | What it is for | Context |
|---|---|---|
| `data/image-categories.json` | Defines eight image category identifiers with labels and sort orders. | [[doc/index/characterforge-data]] |
| `data/neutral.json` | Configuration for generating a watercolor-style neutral reference image using a specific Stable Diffusion model. | [[doc/index/characterforge-data]] |
| `data/questions.json` | A JSON schema defining character profile questions for creative writing and roleplaying. | [[doc/index/characterforge-data]] |
| `data/regen.json` | Ollama model tags for sprite regeneration tasks with notes on resident model usage. | [[doc/index/characterforge-data]] |
| `data/tiers.json` | Empty JSON object defining tier configurations for a system. | [[doc/index/characterforge-data]] |

## Section 6 — `data/age-charts/`

| File | What it is for | Context |
|---|---|---|
| `data/age-charts/goat.json` | Defines age-based visual prompts for goats from newborn to ancient. | [[doc/index/characterforge-data-age-charts]] |
| `data/age-charts/human.json` | Defines age-based visual prompts for human character aging stages in a generative art pipeline. | [[doc/index/characterforge-data-age-charts]] |
| `data/age-charts/pig.json` | Defines pig aging stages with prompts for visual representation across a twenty-year lifespan. | [[doc/index/characterforge-data-age-charts]] |

## Section 7 — `data/render-profiles/`

| File | What it is for | Context |
|---|---|---|
| `data/render-profiles/example-flat-sticker.json` | Defines rendering parameters for a flat sticker image with plain white background and centered composition. | [[doc/index/characterforge-data-render-profiles]] |
| `data/render-profiles/sgc-mascots.json` | Defines a flat vector mascot style for image generation using Nova Furry XL. | [[doc/index/characterforge-data-render-profiles]] |

## Section 8 — `data/rulesets/`

| File | What it is for | Context |
|---|---|---|
| `data/rulesets/dnd-2024.json` | A JSON ruleset defining D&D 2024 class mechanics, abilities, skills, and spell progression tables. | [[doc/index/characterforge-data-rulesets]] |

## Section 9 — `deploy/`

| File | What it is for | Context |
|---|---|---|
| `deploy/install-vault-trigger.sh` | Installs a systemd user path unit to trigger CharacterForge imports when character files change. | [[doc/index/characterforge-deploy]] |
| `deploy/vault-import-run.sh` | Runs the vault import in a loop until the vault directory stops changing. | [[doc/index/characterforge-deploy]] |

## Section 10 — `docs/research/`

| File | What it is for | Context |
|---|---|---|
| `docs/research/sillytavern-reference-check.md` | Records a GitHub reference check for the SillyTavern repository on 2026-11-24. | [[doc/index/characterforge-docs-research]] |

## Section 11 — `forms/`

| File | What it is for | Context |
|---|---|---|
| `forms/goat.json` | Defines a goat character template for image generation with species and keyword constraints. | [[doc/index/characterforge-forms]] |
| `forms/human.json` | Defines a human character configuration for Stable Diffusion image generation. | [[doc/index/characterforge-forms]] |
| `forms/pig.json` | Defines a pig character template with species, keywords, and negative constraints. | [[doc/index/characterforge-forms]] |

## Section 12 — `samples/`

| File | What it is for | Context |
|---|---|---|
| `samples/Barbarian_Goat.md` | A character reference sheet for a sample character berserker with metadata and keywords for image generation. | [[doc/index/characterforge-samples]] |
| `samples/Bard_Goat.md` | Character reference sheet for a bard goat NPC in a tabletop RPG campaign. | [[doc/index/characterforge-samples]] |
| `samples/shop-sample.md` | description withheld by the privacy check | [[doc/index/characterforge-samples]] |

## Section 13 — `scripts/`

| File | What it is for | Context |
|---|---|---|
| `scripts/purge_trash.py` | Deletes linked pictures older than one day from a trash folder. | [[doc/index/characterforge-scripts]] |

## Section 14 — `server/`

| File | What it is for | Context |
|---|---|---|
| `server/app.py` | Flask backend for a character design questionnaire and interview pipeline. | [[doc/index/characterforge-server]] |
| `server/import_cli.py` | Idempotent CLI for importing character data from promptforge and secondbrain sources. | [[doc/index/characterforge-server]] |

## Section 15 — `server/core/`

| File | What it is for | Context |
|---|---|---|
| `server/core/__init__.py` | an empty file | [[doc/index/characterforge-server-core]] |
| `server/core/accounts.py` | Manages per-account storage paths and tier-based character creation limits. | [[doc/index/characterforge-server-core]] |
| `server/core/agecharts.py` | Loads and validates per-species JSON age charts and provides O(1) stage lookup by species and age. | [[doc/index/characterforge-server-core]] |
| `server/core/archetypes.py` | Generates character variants by combining archetypes with forms and conditions. | [[doc/index/characterforge-server-core]] |
| `server/core/death.py` | Manages death and death_reversed history events with validation, reversal, and derivation logic. | [[doc/index/characterforge-server-core]] |
| `server/core/drafts.py` | Manages character autofill draft files including creation, listing, and resolution. | [[doc/index/characterforge-server-core]] |
| `server/core/handoff_client.py` | Posts image or slot hand-offs to PromptForge via multipart form uploads. | [[doc/index/characterforge-server-core]] |
| `server/core/history.py` | Append-only per-character event log stored as JSONL files. | [[doc/index/characterforge-server-core]] |
| `server/core/images.py` | Manages neutral reference images for characters via PromptForge rendering and manual upload. | [[doc/index/characterforge-server-core]] |
| `server/core/importer.py` | Imports character data from PromptForge and SecondBrain sources into the CharacterForge store. | [[doc/index/characterforge-server-core]] |
| `server/core/jobs.py` | Manages file-based job submission and status polling for character interview drafts. | [[doc/index/characterforge-server-core]] |
| `server/core/linked_images.py` | Manages linked images attached to characters with storage, validation, and trash handling. | [[doc/index/characterforge-server-core]] |
| `server/core/questions.py` | Loads character design questions from a JSON file into structured sections for the application. | [[doc/index/characterforge-server-core]] |
| `server/core/regen.py` | Files sprite regeneration requests through a two-step Agent Manager pipeline. | [[doc/index/characterforge-server-core]] |
| `server/core/rulesets.py` | Loads JSON rulesets and derives character sheet values from them. | [[doc/index/characterforge-server-core]] |
| `server/core/sheet_page.py` | Renders a printable character sheet as a single letter-size HTML page with print CSS. | [[doc/index/characterforge-server-core]] |
| `server/core/store.py` | Stores character data as Markdown files with YAML frontmatter for PromptForge. | [[doc/index/characterforge-server-core]] |

## Section 16 — `test/`

| File | What it is for | Context |
|---|---|---|
| `test/character-autofill.test.js` | Tests the character autofill feature that drafts missing character profile sections. | [[doc/index/characterforge-test]] |
| `test/character-interview.test.js` | Tests for the character interview task source and its apply/validate logic. | [[doc/index/characterforge-test]] |
| `test/linked-panel.test.js` | Tests for the linked picture info panel behavior and DOM structure. | [[doc/index/characterforge-test]] |
| `test/linked-ranking.test.js` | Tests the linked ranking helpers and the app.js drag-to-rank wiring. | [[doc/index/characterforge-test]] |
| `test/linked-sections.test.js` | Tests for the linked sections module's build, upload, replace, and thumbnail functions. | [[doc/index/characterforge-test]] |
| `test/linked-send.test.js` | Tests for linked image sending to PromptForge including slot tracking and handoff navigation. | [[doc/index/characterforge-test]] |
| `test/linked-zoom.test.js` | Tests for the linked image zoom overlay behavior and markup. | [[doc/index/characterforge-test]] |
| `test/test_accounts.py` | Tests account-scoped storage isolation between the owner and other accounts. | [[doc/index/characterforge-test]] |
| `test/test_archetypes.py` | Tests for archetype variant generation, condition resolution, and character search functionality. | [[doc/index/characterforge-test]] |
| `test/test_groups.py` | Tests group entries, random image selection, and fallback routes. | [[doc/index/characterforge-test]] |
| `test/test_handoff_client.py` | Tests the handoff client by sending multipart payloads to a real HTTP server. | [[doc/index/characterforge-test]] |
| `test/test_images.py` | Tests for the CharacterForge image module against a fake PromptForge server. | [[doc/index/characterforge-test]] |
| `test/test_jobs.py` | Unit tests for the CharacterForge jobs queue module. | [[doc/index/characterforge-test]] |
| `test/test_linked_images.py` | Unit tests for the linked images store and Flask API routes. | [[doc/index/characterforge-test]] |
| `test/test_linked_order.py` | Tests the linked images ranking and reorder logic. | [[doc/index/characterforge-test]] |
| `test/test_linked_roles.py` | Tests for linked image roles, naming, caps, and primary image logic. | [[doc/index/characterforge-test]] |
| `test/test_linked_trash.py` | Tests for linked image trash, purge, and restore functionality. | [[doc/index/characterforge-test]] |
| `test/test_regen.py` | Tests the image regeneration workflow including validation, submission, and status polling. | [[doc/index/characterforge-test]] |
| `test/test_render_profile_load.py` | Tests that a render profile JSON file conforms to its expected schema. | [[doc/index/characterforge-test]] |
| `test/test_render_profiles.py` | Tests render profile resolution, validation, and image generation for the CharacterForge server. | [[doc/index/characterforge-test]] |
| `test/test_rulesets.py` | Tests for D&D 2024 ruleset data completeness and the rulesets engine. | [[doc/index/characterforge-test]] |
| `test/test_sample_shadow.py` | Tests that user entries shadow shipped samples with the same slug in the store. | [[doc/index/characterforge-test]] |
| `test/test_search_rank.py` | Tests search ranking priority of name matches, multi-term queries, and sort order stability. | [[doc/index/characterforge-test]] |
| `test/test_sheet.py` | Tests character sheet API routes, validation, and derived values using Flask test client. | [[doc/index/characterforge-test]] |
| `test/test_squad_validation.py` | Tests that squad validation rejects invalid members and accepts valid ones on both save paths. | [[doc/index/characterforge-test]] |
| `test/test_squads.py` | Tests validation and rendering logic for squad creation and member constraints. | [[doc/index/characterforge-test]] |
| `test/test_store_import.py` | Tests for the character importer and store. | [[doc/index/characterforge-test]] |
| `test/test_store_merge.py` | Tests that the store merges edits into markdown files without re-rendering preserved sections. | [[doc/index/characterforge-test]] |
| `test/test_vault_trigger.py` | Tests the vault import systemd trigger installation, uninstallation, and import behavior. | [[doc/index/characterforge-test]] |
| `test/__init__.py` | Makes test/ a package to import repo test files instead of the standard library test package. | [[doc/index/characterforge-test]] |
| `test/api.test.js` | Tests the web API helper for correct request formatting and error handling. | [[doc/index/characterforge-test]] |
| `test/common.writeJsonAtomic.test.js` | Tests atomic JSON writing and JSON reading with missing and truncated file handling. | [[doc/index/characterforge-test]] |
| `test/regen-prompt.test.js` | Tests for the CharacterForge regen-prompt task source implementation. | [[doc/index/characterforge-test]] |
| `test/sidebar-filters.test.js` | Tests for sidebar filter logic including initial state, active count, and summary text. | [[doc/index/characterforge-test]] |
| `test/tab.test.js` | Tests the CharacterForge dashboard tab script's startup and iframe embedding behavior. | [[doc/index/characterforge-test]] |

## Section 17 — `tests/`

| File | What it is for | Context |
|---|---|---|
| `tests/test_agecharts.py` | Tests the age chart loader and stage lookup logic. | [[doc/index/characterforge-tests]] |
| `tests/test_character_protected.py` | Tests the character store protected flag behavior including missing keys, creation, and deletion. | [[doc/index/characterforge-tests]] |
| `tests/test_death_notes.py` | Tests death recording, reversal, rendering, and Flask API routes for character history events. | [[doc/index/characterforge-tests]] |
| `tests/test_history.py` | Tests the append-only history JSONL file API and its HTTP routes. | [[doc/index/characterforge-tests]] |
| `tests/test_images_job_error.py` | Tests for the images job rejection message helper function. | [[doc/index/characterforge-tests]] |
| `tests/test_importer_logging.py` | Tests that malformed YAML preset logging includes the file path and produces an error report entry. | [[doc/index/characterforge-tests]] |
| `tests/test_render_profile_load.py` | Tests that a render profile JSON file conforms to its expected schema. | [[doc/index/characterforge-tests]] |
| `tests/test_tiers.py` | Tests tier-based character creation limits for the Flask API. | [[doc/index/characterforge-tests]] |
| `tests/__init__.py` | an empty file | [[doc/index/characterforge-tests]] |

## Section 18 — `ui/`

| File | What it is for | Context |
|---|---|---|
| `ui/characterforge-tab.js` | Renders the CharacterForge dashboard tab by embedding its web interface in an iframe. | [[doc/index/characterforge-ui]] |

## Section 19 — `web/`

| File | What it is for | Context |
|---|---|---|
| `web/api.js` | Provides a fetch helper for UI API calls with JSON, Blob, and FormData support. | [[doc/index/characterforge-web]] |
| `web/app.js` | Client-side JavaScript for a character creation and management web application. | [[doc/index/characterforge-web]] |
| `web/index.html` | A web interface for creating, managing, and classifying fictional characters with interview-based drafting. | [[doc/index/characterforge-web]] |
| `web/linked-sections.js` | Pure helpers for managing linked image sections in the editor. | [[doc/index/characterforge-web]] |
| `web/sidebar-filters.js` | Manages sidebar filter state and active count for a character list interface. | [[doc/index/characterforge-web]] |
| `web/style.css` | Styles a dark/light theme UI for browsing and managing image links with drag-and-drop support. | [[doc/index/characterforge-web]] |
