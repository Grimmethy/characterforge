"""Saving an existing entry must merge into the file, never re-render it and drop what the store does not model.
python3 -m unittest discover -s test -p 'test_*.py'; no model, no GPU. Each test points store.USER_DIR at its own temp folder."""
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import store  # noqa: E402

FRONT = {"name": "Pippin", "answers": {"name": "Pippin", "hook": "A gnome wizard."}, "weight": 1.0, "default_outfit": None,
         "negative_add": "", "autofill": False, "mystery_key": {"keep": [1, 2]}}
PIPPIN = ("---\n" + json.dumps(FRONT, indent=2) + "\n---\n# Pippin\n\n"
          "Pippin is a small gnome wizard whose long hand-written description runs\nacross several lines.\n\n"
          "## Appearance\n\nTulip-headed mace, green robe.\n\n"
          "## Keywords\n\n1girl, gnome, (green robe:1.2)\n\n"
          "## Personality\n\nKind, stubborn.\n\n"
          "## Backstory\n\nShe keeps a library.\n\n"
          "## Canon addenda\n\n- married to Tam\n- loves tea\n")


class MergeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cf-merge-")
        self.old_dir, store.USER_DIR = store.USER_DIR, self.tmp
        self.addCleanup(lambda: (setattr(store, "USER_DIR", self.old_dir), shutil.rmtree(self.tmp, ignore_errors=True)))

    def put(self, text=PIPPIN, slug="Pippin"):
        with open(os.path.join(self.tmp, slug + ".md"), "w", encoding="utf-8") as fh:
            fh.write(text)

    def read(self, slug="Pippin"):
        with open(os.path.join(self.tmp, slug + ".md"), encoding="utf-8") as fh:
            return fh.read()

    def hist(self, slug="Pippin"):
        d = os.path.join(self.tmp, ".history")
        return sorted(f for f in os.listdir(d)) if os.path.isdir(d) else []

    def test_get_then_post_unchanged_is_byte_identical_with_no_history(self):
        self.put()
        r = store.save_detail(store.get("Pippin"))
        self.assertEqual(self.read(), PIPPIN)
        self.assertEqual((r["slug"], r["changed"]), ("Pippin", []))
        self.assertEqual(self.hist(), [])
        self.assertEqual(r["preserved"], ["frontmatter.mystery_key", "lead", "Appearance", "Personality", "Canon addenda"])

    def test_changing_only_the_backstory_changes_only_that_section(self):
        self.put()
        c = store.get("Pippin")
        c["backstory"] += "\n\nShe once met a dragon."
        r = store.save_detail(c)
        want = PIPPIN.replace("She keeps a library.\n", "She keeps a library.\n\nShe once met a dragon.\n")
        self.assertEqual(self.read(), want)
        self.assertEqual(r["changed"], ["backstory"])
        self.assertEqual(len(self.hist()), 1)
        with open(os.path.join(self.tmp, ".history", self.hist()[0]), encoding="utf-8") as fh:
            self.assertEqual(fh.read(), PIPPIN)

    def test_changing_keywords_in_place_keeps_every_other_section(self):
        self.put()
        c = store.get("Pippin")
        c["keywords"] = "1girl, gnome, tulip mace"
        r = store.save_detail(c)
        self.assertEqual(self.read(), PIPPIN.replace("1girl, gnome, (green robe:1.2)", "1girl, gnome, tulip mace"))
        self.assertEqual(r["changed"], ["keywords"])

    def test_rename_updates_name_line_and_frontmatter_only(self):
        self.put()
        c = store.get("Pippin")
        c.update(name="Pippin Tulipson", slug="Pippin")
        c["answers"] = dict(c["answers"], name="Pippin Tulipson")
        r = store.save_detail(c)
        text = self.read()
        self.assertIn("\n# Pippin Tulipson\n", text)
        self.assertIn("long hand-written description", text)
        self.assertIn("## Canon addenda", text)
        self.assertIn("mystery_key", text)
        self.assertEqual(sorted(r["changed"]), ["frontmatter", "name"])

    def test_unknown_frontmatter_keys_survive_a_frontmatter_change(self):
        self.put()
        c = store.get("Pippin")
        c["weight"] = 1.4
        store.save_detail(c)
        meta = store.yaml.safe_load(self.read().split("---")[1])
        self.assertEqual(meta["weight"], 1.4)
        self.assertEqual(meta["mystery_key"], {"keep": [1, 2]})

    def test_hook_change_follows_an_api_rendered_lead_but_not_a_hand_written_one(self):
        api = store.render({"name": "Gobs", "answers": {"hook": "A goblin."}, "keywords": "goblin", "backstory": "b"})
        self.put(api, "Gobs")
        c = store.get("Gobs")
        c["answers"] = {"hook": "A scavenger goblin."}
        r = store.save_detail(c)
        self.assertIn("# Gobs\n\nA scavenger goblin.\n\n## Keywords", self.read("Gobs"))
        self.assertIn("lead", r["changed"])
        self.put()
        c = store.get("Pippin")
        c["answers"] = dict(c["answers"], hook="Changed hook.")
        r = store.save_detail(c)
        self.assertIn("long hand-written description", self.read())
        self.assertNotIn("lead", r["changed"])
        self.assertIn("lead", r["preserved"])

    def test_missing_sections_are_appended_and_empty_backstory_is_not(self):
        self.put("---\n" + json.dumps({"name": "Bare"}) + "\n---\n# Bare\n\nJust a lead.\n\n## Notes\n\nkeep me\n", "Bare")
        r = store.save_detail({"slug": "Bare", "name": "Bare", "keywords": "1boy", "backstory": ""})
        text = self.read("Bare")
        self.assertIn("## Notes\n\nkeep me\n", text)
        self.assertTrue(text.rstrip("\n").endswith("## Keywords\n\n1boy"))
        self.assertNotIn("## Backstory", text)
        self.assertIn("keywords", r["changed"])
        r = store.save_detail({"slug": "Bare", "name": "Bare", "keywords": "1boy", "backstory": "Now there is one."})
        self.assertTrue(self.read("Bare").endswith("## Backstory\n\nNow there is one.\n"))

    def test_new_entry_renders_exactly_as_before(self):
        c = {"name": "New One", "answers": {"hook": "h"}, "keywords": "k", "backstory": "b"}
        r = store.save_detail(c)
        self.assertEqual(self.read("New_One"), store.render(dict(c, name="New One")))
        self.assertEqual((r["slug"], r["changed"], r["preserved"]), ("New_One", ["new"], []))
        self.assertEqual(store.save(dict(c, name="Another")), "Another")

    def test_history_names_and_keeps_the_newest_20_per_slug_only(self):
        self.put()
        self.put(store.render({"name": "Pippin_x", "answers": {}, "keywords": "k", "backstory": "b"}), "Pippin_x")
        for i in range(22):
            c = store.get("Pippin")
            c["backstory"] = "story %d" % i
            store.save_detail(c)
        names = self.hist()
        mine = [n for n in names if re.match(r"^Pippin\.\d{8}T\d{12}Z\.md$", n)]
        self.assertEqual(len(mine), 20)
        c = store.get("Pippin_x")
        c["backstory"] = "changed"
        store.save_detail(c)
        self.assertEqual(len([n for n in self.hist() if n.startswith("Pippin_x.")]), 1)
        self.assertEqual(len([n for n in self.hist() if re.match(r"^Pippin\.\d{8}", n)]), 20)     # the other slug did not disturb it
        with open(os.path.join(self.tmp, ".history", mine[-1]), encoding="utf-8") as fh:
            self.assertIn("story 20", fh.read())              # the newest copy is the file as it was before the last save

    def test_history_folder_is_ignored_by_list_all(self):
        self.put()
        c = store.get("Pippin")
        c["backstory"] = "x"
        store.save_detail(c)
        self.assertEqual([r["slug"] for r in store.list_all() if not r["sample"]], ["Pippin"])

    @unittest.skipUnless(importlib.util.find_spec("flask"), "Flask is not installed in this Python")
    def test_route_returns_slug_changed_and_preserved(self):
        import app as forge
        self.put()
        cl = forge.app.test_client()
        c = cl.get("/api/characters/Pippin").get_json()
        c["backstory"] += " More."
        r = cl.post("/api/characters", json=c).get_json()
        self.assertEqual((r["slug"], r["changed"]), ("Pippin", ["backstory"]))
        self.assertIn("Canon addenda", r["preserved"])
        self.assertIn("Tulip-headed mace", self.read())


class PartialSaveTest(MergeTest):
    """Row 2722: a field the request leaves out keeps its stored value; a field that is sent, even empty, changes."""

    FULL = {"slug": "Pippin", "name": "Pippin", "keywords": "1girl, gnome", "backstory": "She keeps a library.",
            "answers": {"name": "Pippin", "hook": "A gnome wizard."}, "tags": ["wizard", "gnome"], "kind": "character", "species": "gnome",
            "role": "mage", "status": "draft", "weight": 1.5}

    def test_saving_only_keywords_leaves_every_other_field(self):
        store.save_detail(dict(self.FULL))
        before = store.get("Pippin")
        store.save_detail({"slug": "Pippin", "keywords": "1girl, gnome, hat"})
        after = store.get("Pippin")
        self.assertEqual(after["keywords"], "1girl, gnome, hat")
        for k in ("answers", "tags", "kind", "species", "role", "status", "weight", "backstory", "name"):
            self.assertEqual(after[k], before[k], k)
        self.assertEqual(after["answers"], {"name": "Pippin", "hook": "A gnome wizard."})

    def test_a_field_sent_empty_is_cleared(self):
        store.save_detail(dict(self.FULL))
        store.save_detail({"slug": "Pippin", "tags": [], "backstory": ""})
        after = store.get("Pippin")
        self.assertFalse(after.get("tags"))
        self.assertEqual(after["backstory"], "")
        self.assertEqual(after["role"], "mage")

    def test_a_new_entry_is_not_filled_from_anything(self):
        store.save_detail({"name": "Fresh", "keywords": "x"})
        self.assertFalse(store.get("Fresh").get("tags"))


if __name__ == "__main__":
    unittest.main()
