# characterforge: tests/

<!-- wiki-index:start -->
Back to the [[doc/index/characterforge|repo map]].

## test

- `tests/test_agecharts.py` -- Tests the age chart loader and stage lookup logic.
- `tests/test_character_protected.py` -- Tests the character store protected flag behavior including missing keys, creation, and deletion.
- `tests/test_death_account.py` -- A Python unittest file testing death account recording, submission, and API routes.
- `tests/test_death_notes.py` -- It contains Python unittest cases for death recording, reversal, rendering, and HTTP routes.
- `tests/test_history.py` -- Tests the append-only history JSONL file API and its HTTP routes.
- `tests/test_history_compaction.py` -- It defines unittest cases for history compaction, conversion, and captivity events using synthetic data.
- `tests/test_images_job_error.py` -- Tests for the images job rejection message helper function.
- `tests/test_importer_logging.py` -- Tests that malformed YAML preset logging includes the file path and produces an error report entry.
- `tests/test_inventory_cards.py` -- A Python unittest file testing the inventory_cards module with synthetic data and temp folders.
- `tests/test_inventory_cards_route.py` -- A Python unittest file testing a Flask POST endpoint for inventory cards with synthetic PNG photos.
- `tests/test_inventory_routes_wired.py` -- A Python unittest verifying that the Flask app registers a POST route at /api/inventory-cards and that all other routes match a baseline dictionary.
- `tests/test_phone_layout.py` -- Tests verify a CSS media query block stacks the body and adjusts side and main layout rules.
- `tests/test_render_profile_load.py` -- Tests that a render profile JSON file conforms to its expected schema.
- `tests/test_save_existing_route.py` -- A Flask route test that verifies saving existing protected and unprotected characters does not return 409 or 500.
- `tests/test_tiers.py` -- Tests tier-based character creation limits for the Flask API.

## other

- `tests/__init__.py` -- an empty file
<!-- wiki-index:end -->
