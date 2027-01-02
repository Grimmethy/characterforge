# characterforge: test/

<!-- wiki-index:start -->
Back to the [[doc/index/characterforge|repo map]].

## character

- `test/character-autofill.test.js` -- Tests the character autofill feature that drafts missing character profile sections.
- `test/character-interview.test.js` -- Tests for the character interview task source and its apply/validate logic.

## linked

- `test/linked-panel.test.js` -- Tests for the linked picture info panel behavior and DOM structure.
- `test/linked-ranking.test.js` -- Tests the linked ranking helpers and the app.js drag-to-rank wiring.
- `test/linked-sections.test.js` -- Tests for the linked sections module's build, upload, replace, and thumbnail functions.
- `test/linked-send.test.js` -- Tests for linked image sending to PromptForge including slot tracking and handoff navigation.
- `test/linked-zoom.test.js` -- Tests for the linked image zoom overlay behavior and markup.

## test

- `test/test_accounts.py` -- Tests account-scoped storage isolation between the owner and other accounts.
- `test/test_archetypes.py` -- Tests for archetype variant generation, condition resolution, and character search functionality.
- `test/test_groups.py` -- Tests group entries, random image selection, and fallback routes.
- `test/test_handoff_client.py` -- Tests the handoff client by sending multipart payloads to a real HTTP server.
- `test/test_images.py` -- Tests for the CharacterForge image module against a fake PromptForge server.
- `test/test_jobs.py` -- Tests for job submission, status tracking, pending counts, and death account request handling.
- `test/test_linked_images.py` -- A Python unittest file testing linked image storage and Flask API routes for a character-forge project.
- `test/test_linked_order.py` -- Tests the linked images ranking and reorder logic.
- `test/test_linked_roles.py` -- It contains Python unit tests for linked image roles, including role listing, naming, caps, and primary image logic.
- `test/test_linked_trash.py` -- Tests for linked image trash, purge, and restore functionality.
- `test/test_regen.py` -- Tests the image regeneration workflow including validation, submission, and status polling.
- `test/test_render_profile_load.py` -- Tests that a render profile JSON file conforms to its expected schema.
- `test/test_render_profiles.py` -- The file defines a Python unittest test class with seven test methods for render profile functionality.
- `test/test_rulesets.py` -- Tests for D&D 2024 ruleset data completeness and the rulesets engine.
- `test/test_sample_shadow.py` -- Tests that user entries shadow shipped samples with the same slug in the store.
- `test/test_search_rank.py` -- Tests search ranking priority of name matches, multi-term queries, and sort order stability.
- `test/test_sheet.py` -- Tests character sheet API routes, validation, and derived values using Flask test client.
- `test/test_squad_validation.py` -- Tests that squad validation rejects invalid members and accepts valid ones on both save paths.
- `test/test_squads.py` -- Tests validation and rendering logic for squad creation and member constraints.
- `test/test_store_import.py` -- Tests store and importer functionality including folding in sources, carrying over render fields, idempotency, error logging, and UTF-8 handling.
- `test/test_store_merge.py` -- The file contains Python unit tests verifying that the store module merges edits into markdown files without dropping unmodeled content.
- `test/test_vault_trigger.py` -- Tests the vault import systemd trigger installation, uninstallation, and import behavior.

## other

- `test/__init__.py` -- Makes test/ a package to import repo test files instead of the standard library test package.
- `test/api.test.js` -- Tests the web API helper for correct request formatting and error handling.
- `test/common.writeJsonAtomic.test.js` -- Tests atomic JSON writing and JSON reading with missing and truncated file handling.
- `test/death-account.test.js` -- Tests for death account task selection, validation, application, and indexing.
- `test/regen-prompt.test.js` -- The file contains JavaScript tests for a regen-prompt module including registration, task flow, and validation tests.
- `test/sidebar-filters.test.js` -- Tests for sidebar filter logic including initial state, active count, and summary text.
- `test/tab.test.js` -- Tests the CharacterForge dashboard tab script's startup and iframe embedding behavior.
- `test/web-app-mutants.test.js` -- It tests that source code contains specific equality and logical operators for rank badges and star-linked guards.
<!-- wiki-index:end -->
