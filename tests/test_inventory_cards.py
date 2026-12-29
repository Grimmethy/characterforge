"""make_card: one draft card per inventory piece, or the card that already holds the product name.

Run from the repo root: python3 -m unittest tests.test_inventory_cards -v
Synthetic data only; every test points store.USER_DIR and store.SAMPLE_DIR at its own temp folders."""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import store  # noqa: E402
from core import inventory_cards  # noqa: E402

PRODUCT = "Sunbeam Fox"


class MakeCardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cf-inv-")
        self.samples = tempfile.mkdtemp(prefix="cf-inv-samples-")
        saved = (store.USER_DIR, store.SAMPLE_DIR)
        store.USER_DIR, store.SAMPLE_DIR = self.tmp, self.samples

        def restore():
            store.USER_DIR, store.SAMPLE_DIR = saved
            shutil.rmtree(self.tmp, ignore_errors=True)
            shutil.rmtree(self.samples, ignore_errors=True)
        self.addCleanup(restore)

    def piece(self, code, name=PRODUCT, mini_count=1):
        return {"code": code, "name": name, "mini_count": mini_count}

    def card_files(self):
        return sorted(f for f in os.listdir(self.tmp) if f.endswith(".md"))

    def test_new_piece_creates_one_draft_card(self):
        out = inventory_cards.make_card(self.piece("SF-1", mini_count=3))
        self.assertTrue(out["created"])
        c = store.get(out["slug"])
        self.assertEqual(c["status"], "draft")
        self.assertEqual(c["project"], "sgc-mascots")
        self.assertTrue(c["autofill"])
        self.assertEqual(c["unit"], 3)
        for tag in ("sgc", "from-inventory", "ref:" + PRODUCT, "inv:sf-1"):
            self.assertIn(tag.lower(), [t.lower() for t in c["tags"]])
        self.assertEqual(len(self.card_files()), 1)

    def test_unit_omitted_for_single_mini(self):
        out = inventory_cards.make_card(self.piece("SF-2", mini_count=1))
        self.assertNotIn("unit", store.get(out["slug"]))

    def test_same_piece_twice_makes_one_card(self):
        first = inventory_cards.make_card(self.piece("SF-1"))
        second = inventory_cards.make_card(self.piece("SF-1"))
        self.assertTrue(first["created"])
        self.assertFalse(second["created"])
        self.assertEqual(first["slug"], second["slug"])
        self.assertEqual(len(self.card_files()), 1)

    def test_second_piece_same_name_adds_code_and_keeps_text(self):
        first = inventory_cards.make_card(self.piece("SF-1"))
        before = store.get(first["slug"])
        second = inventory_cards.make_card(self.piece("SF-9", name="sunbeam fox"))
        self.assertFalse(second["created"])
        self.assertEqual(second["slug"], first["slug"])
        after = store.get(first["slug"])
        tags = [t.lower() for t in after["tags"]]
        self.assertIn("inv:sf-9", tags)
        self.assertIn("inv:sf-1", tags)
        self.assertEqual(after["backstory"], before["backstory"])
        self.assertEqual(after["name"], before["name"])
        self.assertEqual(len(self.card_files()), 1)

    def test_missing_or_empty_code_or_name_raises_naming_field(self):
        cases = [({"name": PRODUCT}, "code"), ({"code": "", "name": PRODUCT}, "code"),
                 ({"code": "SF-1"}, "name"), ({"code": "SF-1", "name": "  "}, "name")]
        for piece, field in cases:
            with self.subTest(piece=piece):
                with self.assertRaises(ValueError) as ctx:
                    inventory_cards.make_card(piece)
                self.assertIn(field, str(ctx.exception))
        self.assertEqual(self.card_files(), [])

    def test_two_entries_with_same_ref_tag_uses_smallest_slug(self):
        store.save_detail({"name": "Zed Card", "tags": ["ref:" + PRODUCT]})
        store.save_detail({"name": "Alpha Card", "tags": ["ref:" + PRODUCT]})
        out = inventory_cards.make_card(self.piece("SF-5"))
        self.assertFalse(out["created"])
        self.assertEqual(out["slug"], "Alpha_Card")

    def test_product_name_only_in_ref_tag_and_private_line(self):
        out = inventory_cards.make_card(self.piece("SF-1"))
        with open(os.path.join(self.tmp, out["slug"] + ".md"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertEqual(text.lower().count(PRODUCT.lower()), 2)
        self.assertIn("Internal reference (never public): " + PRODUCT, text)
        self.assertIn("ref:" + PRODUCT, text)
        front = json.loads(text.split("---\n", 2)[1])
        self.assertNotIn(PRODUCT, front["name"])

    def test_distinct_pieces_make_two_separate_cards(self):
        first = inventory_cards.make_card(self.piece("SF-1", name=PRODUCT))
        before = store.get(first["slug"])
        second = inventory_cards.make_card(self.piece("SB-2", name="Moon Owl"))
        self.assertTrue(first["created"])
        self.assertTrue(second["created"])
        self.assertNotEqual(first["slug"], second["slug"])
        self.assertEqual(len(self.card_files()), 2)
        after = store.get(first["slug"])
        self.assertEqual(after["name"], before["name"])
        self.assertIn(("ref:" + PRODUCT).lower(), [t.lower() for t in after["tags"]])

    def test_repeat_call_leaves_card_bytes_unchanged(self):
        first = inventory_cards.make_card(self.piece("SF-1"))
        path = os.path.join(self.tmp, first["slug"] + ".md")
        with open(path, "rb") as fh:
            before = fh.read()
        second = inventory_cards.make_card(self.piece("SF-1"))
        with open(path, "rb") as fh:
            after = fh.read()
        self.assertFalse(second["created"])
        self.assertEqual(second["slug"], first["slug"])
        self.assertEqual(after, before)
        self.assertEqual(len(self.card_files()), 1)

    def test_existing_hand_written_card_is_returned_not_duplicated(self):
        store.save_detail({"name": "Hand Card", "tags": ["ref:" + PRODUCT]})
        out = inventory_cards.make_card(self.piece("SF-7"))
        self.assertFalse(out["created"])
        self.assertEqual(out["slug"], "Hand_Card")
        self.assertEqual(self.card_files(), ["Hand_Card.md"])
        tags = [t.lower() for t in store.get(out["slug"])["tags"]]
        self.assertIn("inv:sf-7", tags)
        self.assertIn(("ref:" + PRODUCT).lower(), tags)


if __name__ == "__main__":
    unittest.main()
