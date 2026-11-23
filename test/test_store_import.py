"""Store + importer tests (python3 -m unittest discover -s test -p 'test_*.py')."""
import os
import sys
import tempfile
import unittest
from unittest import mock

TMP = tempfile.mkdtemp(prefix="cf-py-")
PF = os.path.join(TMP, "pf"); SB = os.path.join(TMP, "sb", "Characters")
for d in (PF, SB, os.path.join(TMP, "chars")):
    os.makedirs(d)
os.environ.update({"CHARACTERFORGE_DIR": os.path.join(TMP, "chars"), "PROMPTFORGE_CHARACTERS_DIR": PF,
                   "SECOND_BRAIN_DIR": os.path.join(TMP, "sb")})
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
from core import importer, store  # noqa: E402


def w(path, text):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


w(os.path.join(PF, "gobs.yaml"), "name: Gobs\nweight: 1.1\nbase: >\n  1girl, goblin,\n  (green skin:1.3)\ndefault_outfit: [female, fantasy, scavenger, rags]\nnegative_add: green man\n")
w(os.path.join(PF, "_TEMPLATE.yaml"), "name: T\nbase: x\n")
w(os.path.join(SB, "Rogue_Goat.md"), "# Rogue Goat\n\nThe sneak of the party.\n\n## Keywords\n\n1other, anthro,\ngoat\n")
w(os.path.join(SB, "Pippin.md"), "# Pippin\n\n- **2026-08-25** Character concept. Gnome wizard, too cute to kill.\n")
w(os.path.join(SB, "design-note.md"), "# A design note\n\njust prose about tasks\n")
w(os.path.join(SB, "Huge.md"), "# Huge\n\n## Keywords\n\n" + "x" * 7000)


REPORT = importer.import_all()  # once, up front: tests below inspect its result and the store it filled


class ImportTests(unittest.TestCase):
    def test_import_folds_in_both_sources_and_skips_non_characters(self):
        rep = REPORT
        created = sorted(r["slug"] for r in rep if r["action"] == "created")
        self.assertEqual(created, ["Gobs", "Pippin", "Rogue_Goat"])
        skipped = {r["file"]: r["reason"] for r in rep if r["action"] == "skipped"}
        self.assertEqual(skipped["design-note.md"], "not a character sketch")
        self.assertEqual(skipped["Huge.md"], "not a character sketch")
        self.assertNotIn("_TEMPLATE.yaml", {r["file"] for r in rep})

    def test_pf_render_fields_carry_over(self):
        c = store.get("Gobs")
        self.assertEqual(c["keywords"], "1girl, goblin, (green skin:1.3)")
        self.assertEqual((c["weight"], c["negative_add"]), (1.1, "green man"))
        self.assertEqual(c["default_outfit"], ["female", "fantasy", "scavenger", "rags"])
        self.assertTrue(c["autofill"]); self.assertEqual(c["imported_from"], "promptforge")

    def test_vault_note_becomes_hook_and_keywords(self):
        c = store.get("Rogue_Goat")
        self.assertEqual(c["keywords"], "1other, anthro, goat")
        self.assertEqual(c["answers"]["hook"], "The sneak of the party.")
        h = store.get("Pippin")
        self.assertEqual(h["answers"]["hook"], "Gnome wizard, too cute to kill.")
        self.assertEqual(h["keywords"], "")

    def test_idempotent_and_never_overwrites_edits(self):
        c = store.get("Rogue_Goat"); c["negative_add"] = "HAND EDIT"; store.save(c)
        rep = importer.import_all()
        self.assertEqual([r for r in rep if r["action"] == "created"], [])
        self.assertEqual(store.get("Rogue_Goat")["negative_add"], "HAND EDIT")

    def test_sources_are_never_modified(self):
        self.assertTrue(os.path.isfile(os.path.join(PF, "gobs.yaml")))
        self.assertIn("Character concept", open(os.path.join(SB, "Pippin.md")).read())

    def test_frontmatter_is_json_and_round_trips(self):
        text = open(store._path("Gobs")).read()
        self.assertTrue(text.startswith("---\n{"))
        self.assertIn("## Keywords", text)
        self.assertEqual(store.get("Gobs")["name"], "Gobs")


class ImportErrorLoggingTests(unittest.TestCase):
    def test_parse_failure_is_logged_and_reported(self):
        bad = tempfile.mkdtemp(prefix="cf-bad-")
        w(os.path.join(bad, "broken.yaml"), "key: [unclosed\n")
        with mock.patch.object(importer, "PF_DIR", bad):
            with self.assertLogs(importer.logger, level="ERROR") as cm:
                rep = importer.import_all(("promptforge",))
        self.assertEqual([(r["file"], r["action"]) for r in rep], [("broken.yaml", "error")])
        self.assertTrue(any("broken.yaml" in line for line in cm.output))

    def test_directory_failure_is_logged_and_reported(self):
        missing = os.path.join(TMP, "does-not-exist")
        with mock.patch.object(importer, "SB_DIR", missing):
            with self.assertLogs(importer.logger, level="ERROR") as cm:
                rep = importer.import_all(("secondbrain",))
        self.assertEqual(len(rep), 1)
        self.assertEqual(rep[0]["action"], "error")
        self.assertTrue(rep[0]["reason"].startswith("cannot read directory"))
        self.assertTrue(any("cannot read directory" in line for line in cm.output))

    def test_non_utf8_note_is_reported_and_import_continues(self):
        sb = tempfile.mkdtemp(prefix="cf-nonutf8-")
        w(os.path.join(sb, "a_first.md"), "# Nonutf Alpha\n\nCharacter concept. First valid.\n")
        with open(os.path.join(sb, "b_bad.md"), "wb") as fh:
            fh.write(b"# Bad\n\n\xff\xfe\x80bad bytes\n")
        w(os.path.join(sb, "c_last.md"), "# Nonutf Gamma\n\nCharacter concept. Last valid.\n")
        with mock.patch.object(importer, "SB_DIR", sb):
            with self.assertLogs(importer.logger, level="ERROR"):
                rep = importer.import_all(("secondbrain",))
        self.assertEqual([(r["file"], r["action"]) for r in rep],
                         [("a_first.md", "created"), ("b_bad.md", "error"), ("c_last.md", "created")])


if __name__ == "__main__":
    unittest.main()
