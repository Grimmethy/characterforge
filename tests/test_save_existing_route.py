"""Route-level test for saving an existing character: covers both the protected and unprotected paths.

This test drives the Flask save route through the test client (not just store.save_detail) so it
catches the bug where the route called save_detail with the wrong argument count and/or returned
a 409 for protected entries. It must fail on the unedited server/app.py and pass after the fix.

Run from the repo root: python3 -m unittest tests.test_save_existing_route -v
Synthetic data only; every test points store.USER_DIR and store.SAMPLE_DIR at its own temp folders."""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import store  # noqa: E402
from app import app  # noqa: E402


BODY = "# Mira\n\nA test courier.\n\n## Keywords\n\n1girl, courier\n\n## Backstory\n\nSynthetic.\n"


def _text(protected=True):
    front = {
        "name": "Mira",
        "answers": {"name": "Mira", "hook": "A test courier."},
        "weight": 1.0,
        "default_outfit": None,
        "negative_add": "",
        "autofill": False,
        "protected": protected,
    }
    return "---\n" + json.dumps(front, indent=2) + "\n---\n" + BODY


class SaveExistingRouteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cf-save-existing-")
        self.samples = tempfile.mkdtemp(prefix="cf-save-existing-samples-")
        saved = (store.USER_DIR, store.SAMPLE_DIR)
        store.USER_DIR, store.SAMPLE_DIR = self.tmp, self.samples
        self.addCleanup(lambda: (
            setattr(store, "USER_DIR", saved[0]),
            setattr(store, "SAMPLE_DIR", saved[1]),
            shutil.rmtree(self.tmp, ignore_errors=True),
            shutil.rmtree(self.samples, ignore_errors=True),
        ))
        self.client = app.test_client()

    def write(self, slug, text):
        with open(os.path.join(self.tmp, slug + ".md"), "w", encoding="utf-8") as fh:
            fh.write(text)

    def path(self, slug):
        return os.path.join(self.tmp, slug + ".md")

    def read(self, slug):
        with open(self.path(slug), encoding="utf-8") as fh:
            return fh.read()

    def _save(self, slug, body):
        return self.client.post(
            "/api/characters",
            json={**body, "slug": slug},
        )

    def test_save_existing_protected_character_does_not_409(self):
        """A protected existing character can be saved; the protected flag stays server-owned."""
        self.write("Mira", _text(protected=True))
        resp = self._save("Mira", {
            "name": "Mira",
            "answers": {"name": "Mira", "hook": "A test courier.", "role": "Courier"},
            "keywords": "1girl, courier",
        })
        self.assertNotEqual(resp.status_code, 409, "protected existing character must not return 409 on save")
        self.assertNotEqual(resp.status_code, 500, f"save raised 500: {resp.data!r}")
        body = json.loads(resp.data)
        self.assertEqual(body.get("slug"), "Mira")
        text = self.read("Mira")
        parsed = json.loads(text.split("---")[1])
        self.assertIs(parsed.get("protected"), True, "protected flag must remain True after save")

    def test_save_existing_unprotected_character_does_not_raise(self):
        """An unprotected existing character can be saved without a TypeError or 409."""
        self.write("Rat", _text(protected=False))
        resp = self._save("Rat", {
            "name": "Rat",
            "answers": {"name": "Rat", "hook": "A scrappy courier."},
            "keywords": "1boy, courier",
        })
        self.assertNotEqual(resp.status_code, 500, f"save raised 500: {resp.data!r}")
        self.assertNotEqual(resp.status_code, 409, "unprotected existing character must not return 409 on save")
        body = json.loads(resp.data)
        self.assertEqual(body.get("slug"), "Rat")
        text = self.read("Rat")
        parsed = json.loads(text.split("---")[1])
        self.assertIs(parsed.get("protected"), False, "protected flag must remain False after save")


if __name__ == "__main__":
    unittest.main()
