"""A user entry with the same slug as a shipped sample shadows it in the list, as get() already does.
python3 -m unittest test.test_sample_shadow; no model, no GPU. Each test points store.USER_DIR and store.SAMPLE_DIR at temp folders."""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import store  # noqa: E402


def _entry(name, hook):
    front = {"name": name, "answers": {"name": name, "hook": hook}, "weight": 1.0, "default_outfit": None,
             "negative_add": "", "autofill": False}
    return "---\n" + json.dumps(front, indent=2) + "\n---\n# " + name + "\n\n## Keywords\n\n1other, test\n\n## Backstory\n\n\n"


class ShadowTest(unittest.TestCase):
    def setUp(self):
        self.users = tempfile.mkdtemp(prefix="cf-shadow-u-")
        self.samples = tempfile.mkdtemp(prefix="cf-shadow-s-")
        self.old = store.USER_DIR, store.SAMPLE_DIR
        store.USER_DIR, store.SAMPLE_DIR = self.users, self.samples
        self.addCleanup(lambda: (setattr(store, "USER_DIR", self.old[0]), setattr(store, "SAMPLE_DIR", self.old[1]),
                                 shutil.rmtree(self.users, ignore_errors=True), shutil.rmtree(self.samples, ignore_errors=True)))

    def put(self, d, slug, hook):
        with open(os.path.join(d, slug + ".md"), "w", encoding="utf-8") as fh:
            fh.write(_entry(slug, hook))

    def rows(self, slug):
        return [r for r in store.list_all() if r["slug"] == slug]

    def test_same_slug_in_both_dirs_lists_once_and_it_is_the_user_one(self):
        self.put(self.samples, "Goat", "sample hook")
        self.put(self.users, "Goat", "user hook")
        rows = self.rows("Goat")
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows[0]["sample"])
        self.assertEqual(store.get("Goat")["answers"]["hook"], "user hook")

    def test_a_sample_with_no_user_copy_still_lists_as_a_sample(self):
        self.put(self.samples, "Bard", "sample hook")
        rows = self.rows("Bard")
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["sample"])

    def test_user_only_entry_still_lists(self):
        self.put(self.users, "Mine", "user hook")
        rows = self.rows("Mine")
        self.assertEqual((len(rows), rows[0]["sample"]), (1, False))

    def test_deleting_the_user_copy_brings_the_sample_back(self):
        self.put(self.samples, "Goat", "sample hook")
        self.put(self.users, "Goat", "user hook")
        self.assertTrue(store.delete("Goat"))
        rows = self.rows("Goat")
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["sample"])

    def test_only_the_shadowed_sample_is_hidden(self):
        self.put(self.samples, "Goat", "s")
        self.put(self.samples, "Bard", "s")
        self.put(self.users, "Goat", "u")
        self.assertEqual(sorted((r["slug"], r["sample"]) for r in store.list_all()), [("Bard", True), ("Goat", False)])


if __name__ == "__main__":
    unittest.main()
