"""Protected flag on the character store: a missing key reads as protected, creates take it from origin, and
the delete guard cases are expectedFailure until step 2 (the route-level DELETE guard).

Run from the repo root: python3 -m unittest tests.test_character_protected -v
Synthetic data only; every test points store.USER_DIR and store.SAMPLE_DIR at its own temp folders."""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import store  # noqa: E402

BODY = "# Mira\n\nA test courier.\n\n## Keywords\n\n1girl, courier\n\n## Backstory\n\nSynthetic.\n"


def _text(extra=None):
    front = {"name": "Mira", "answers": {"name": "Mira", "hook": "A test courier."}, "weight": 1.0,
             "default_outfit": None, "negative_add": "", "autofill": False}
    front.update(extra or {})
    return "---\n" + json.dumps(front, indent=2) + "\n---\n" + BODY


class ProtectedFlagTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cf-protected-")
        self.samples = tempfile.mkdtemp(prefix="cf-samples-")
        saved = (store.USER_DIR, store.SAMPLE_DIR)
        store.USER_DIR, store.SAMPLE_DIR = self.tmp, self.samples

        def restore():
            store.USER_DIR, store.SAMPLE_DIR = saved
            shutil.rmtree(self.tmp, ignore_errors=True)
            shutil.rmtree(self.samples, ignore_errors=True)
        self.addCleanup(restore)

    def write(self, slug, text):
        with open(os.path.join(self.tmp, slug + ".md"), "w", encoding="utf-8") as fh:
            fh.write(text)

    def path(self, slug):
        return os.path.join(self.tmp, slug + ".md")

    def read_bytes(self, slug):
        with open(self.path(slug), "rb") as fh:
            return fh.read()

    def test_missing_key_reads_as_protected_and_file_is_untouched(self):
        self.write("Mira", _text())
        before = self.read_bytes("Mira")
        c = store.get("Mira")
        self.assertIs(c["protected"], True)
        self.assertEqual(self.read_bytes("Mira"), before)

    def test_sim_origin_create_is_unprotected_and_ignores_body_value(self):
        store.save_detail({"name": "Sim Rat", "origin": "sim", "protected": True,
                           "answers": {"name": "Sim Rat"}, "keywords": "rat"})
        c = store.get("Sim_Rat")
        self.assertIs(c["protected"], False)

    def test_create_without_origin_is_protected(self):
        store.save_detail({"name": "Plain Ed", "answers": {"name": "Plain Ed"}, "keywords": "ed"})
        c = store.get("Plain_Ed")
        self.assertIs(c["protected"], True)

    def test_unprotected_character_is_still_deleted(self):
        self.write("Mira", _text({"protected": False}))
        self.assertTrue(store.delete("Mira"))
        self.assertFalse(os.path.exists(self.path("Mira")))

    def test_invalid_origin_on_create_raises_value_error(self):
        for bad in ("other", ""):
            with self.subTest(origin=bad):
                with self.assertRaises(ValueError):
                    store.save_detail({"name": "Bad Origin", "origin": bad,
                                       "answers": {"name": "Bad Origin"}, "keywords": "x"})
        self.assertFalse(os.path.exists(self.path("Bad_Origin")))

    # Step 2: the delete guard lives in the route layer, which this step does not touch.
    # Until it lands, store.delete still removes a protected character, so this expectation fails.
    @unittest.expectedFailure
    def test_protected_character_delete_leaves_file_on_disk(self):
        self.write("Mira", _text())
        store.delete("Mira")
        self.assertTrue(os.path.exists(self.path("Mira")))


if __name__ == "__main__":
    unittest.main()
