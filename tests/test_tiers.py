"""Tests for FF-1/1b: tier caps.

Covers:
  - Unconfigured non-owner account gets 403 'account not configured'.
  - With a test tiers file, creation at cap gets 409 and the library is unchanged (byte-identical).
  - Under-cap creation succeeds.
  - Owner is unlimited.
  - Missing tiers file behaves like empty (non-owner gets 403).
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))

from flask import Flask
from core import accounts, store


def _make_app():
    """Build a minimal Flask app with just the /api/characters route for testing."""
    from app import app
    app.config["TESTING"] = True
    return app


class TestTierCaps(unittest.TestCase):
    def setUp(self):
        self.tiers_dir = tempfile.mkdtemp()
        self.tiers_path = os.path.join(self.tiers_dir, "tiers.json")
        self.original_tiers_path = accounts.TIERS_PATH
        self.original_root = accounts.ROOT
        # Point the tiers file at our temp dir
        accounts.TIERS_PATH = self.tiers_path
        accounts.ROOT = os.path.dirname(os.path.dirname(os.path.abspath(self.tiers_dir)))
        # Create a temp libraries root
        self.libraries_root = tempfile.mkdtemp()
        os.environ["CHARACTERFORGE_LIBRARIES_DIR"] = self.libraries_root
        self.app = _make_app()
        self.client = self.app.test_client()

    def tearDown(self):
        accounts.TIERS_PATH = self.original_tiers_path
        accounts.ROOT = self.original_root
        os.environ.pop("CHARACTERFORGE_LIBRARIES_DIR", None)
        # Clean up temp dirs
        import shutil
        shutil.rmtree(self.tiers_dir, ignore_errors=True)
        shutil.rmtree(self.libraries_root, ignore_errors=True)

    def test_unconfigured_non_owner_gets_403(self):
        """An account not in data/tiers.json gets 403 'account not configured'."""
        # Ship tiers.json as empty (the default state)
        with open(self.tiers_path, "w", encoding="utf-8") as f:
            json.dump({}, f)

        resp = self.client.post(
            "/api/characters",
            json={"slug": "test-char", "name": "Test"},
            headers={"X-Account-Id": "player-1"},
        )
        self.assertEqual(resp.status_code, 403)
        self.assertIn("account not configured", resp.json["error"].lower())

    def test_at_cap_gets_409_and_library_unchanged(self):
        """When a configured account is at its cap, creation returns 409 and the library is byte-identical."""
        # Set up tiers: player-1 has cap of 1
        with open(self.tiers_path, "w", encoding="utf-8") as f:
            json.dump({"player-1": 1}, f)

        # Create the first character (under cap)
        resp = self.client.post(
            "/api/characters",
            json={"slug": "first-char", "name": "First"},
            headers={"X-Account-Id": "player-1"},
        )
        self.assertEqual(resp.status_code, 201)

        # Now the account is at its cap. Try to create another.
        # Capture the library state before.
        account_chars_dir = os.path.join(self.libraries_root, "player-1", "characters")
        before_files = {}
        for fname in os.listdir(account_chars_dir):
            fpath = os.path.join(account_chars_dir, fname)
            if os.path.isfile(fpath):
                with open(fpath, "rb") as f:
                    before_files[fname] = f.read()

        resp = self.client.post(
            "/api/characters",
            json={"slug": "second-char", "name": "Second"},
            headers={"X-Account-Id": "player-1"},
        )
        self.assertEqual(resp.status_code, 409)
        self.assertIn("cap", resp.json["error"].lower())

        # Verify the library is byte-identical.
        after_files = {}
        for fname in os.listdir(account_chars_dir):
            fpath = os.path.join(account_chars_dir, fname)
            if os.path.isfile(fpath):
                with open(fpath, "rb") as f:
                    after_files[fname] = f.read()

        self.assertEqual(before_files, after_files, "Library files must be byte-identical after 409")

    def test_under_cap_can_create(self):
        """An account under its cap can create characters."""
        with open(self.tiers_path, "w", encoding="utf-8") as f:
            json.dump({"player-1": 2}, f)

        resp = self.client.post(
            "/api/characters",
            json={"slug": "char-1", "name": "Character 1"},
            headers={"X-Account-Id": "player-1"},
        )
        self.assertEqual(resp.status_code, 201)

        resp = self.client.post(
            "/api/characters",
            json={"slug": "char-2", "name": "Character 2"},
            headers={"X-Account-Id": "player-1"},
        )
        self.assertEqual(resp.status_code, 201)

        # Now at cap.
        resp = self.client.post(
            "/api/characters",
            json={"slug": "char-3", "name": "Character 3"},
            headers={"X-Account-Id": "player-1"},
        )
        self.assertEqual(resp.status_code, 409)

    def test_owner_is_unlimited(self):
        """The owner account is unlimited, even with tiers configured."""
        with open(self.tiers_path, "w", encoding="utf-8") as f:
            json.dump({"player-1": 1}, f)

        # Owner (no X-Account-Id header) can create many characters.
        for i in range(5):
            resp = self.client.post(
                "/api/characters",
                json={"slug": f"owner-char-{i}", "name": f"Owner Char {i}"},
            )
            self.assertEqual(resp.status_code, 201, f"Owner creation {i} failed: {resp.json}")

    def test_missing_tiers_file_behaves_like_empty(self):
        """If data/tiers.json is missing, non-owner accounts get 403."""
        # Don't create the tiers file at all.
        self.assertTrue(not os.path.exists(self.tiers_path))

        resp = self.client.post(
            "/api/characters",
            json={"slug": "test-char", "name": "Test"},
            headers={"X-Account-Id": "player-1"},
        )
        self.assertEqual(resp.status_code, 403)
        self.assertIn("account not configured", resp.json["error"].lower())


if __name__ == "__main__":
    unittest.main()
