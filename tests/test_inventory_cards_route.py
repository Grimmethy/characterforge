"""POST /api/inventory-cards: a piece and its photos in, the draft card and its linked images out.

Run from the repo root: python3 -m unittest tests.test_inventory_cards_route -v
Synthetic data only; every test points store.USER_DIR, store.SAMPLE_DIR and images.IMAGES_DIR at its own temp folders."""
import hashlib
import io
import os
import shutil
import sys
import tempfile
import unittest

from flask import Flask

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import store  # noqa: E402
from core import images  # noqa: E402
from core import linked_images  # noqa: E402
from core import inventory_routes  # noqa: E402

PRODUCT = "Sunbeam Fox"
PNG = b"\x89PNG synthetic bytes one"
PNG2 = b"\x89PNG synthetic bytes two"


class InventoryCardsRouteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cf-inv-route-")
        self.samples = tempfile.mkdtemp(prefix="cf-inv-route-samples-")
        self.images = tempfile.mkdtemp(prefix="cf-inv-route-images-")
        saved = (store.USER_DIR, store.SAMPLE_DIR, images.IMAGES_DIR)
        store.USER_DIR, store.SAMPLE_DIR, images.IMAGES_DIR = self.tmp, self.samples, self.images

        def restore():
            store.USER_DIR, store.SAMPLE_DIR, images.IMAGES_DIR = saved
            for d in (self.tmp, self.samples, self.images):
                shutil.rmtree(d, ignore_errors=True)
        self.addCleanup(restore)

        app = Flask("inventory-route-test")
        inventory_routes.register(app)
        self.client = app.test_client()

    def post(self, code="SF-1", name=PRODUCT, mini_count="1", photos=()):
        data = {"code": code, "name": name, "mini_count": mini_count}
        files = [(io.BytesIO(body), fname) for body, fname in photos]
        data["photos"] = files
        return self.client.post("/api/inventory-cards", data=data, content_type="multipart/form-data")

    def card_files(self):
        return sorted(f for f in os.listdir(self.tmp) if f.endswith(".md"))

    def linked(self, slug):
        return [rec for _, rec in linked_images._scan(linked_images._dir(slug))]

    def test_new_piece_with_two_photos_gives_201_and_two_linked_images(self):
        r = self.post(photos=[(PNG, "front.png"), (PNG2, "side.png")])
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        body = r.get_json()
        self.assertTrue(body["created"])
        self.assertEqual(body["photos_added"], 2)
        self.assertEqual(body["photo_errors"], [])
        recs = self.linked(body["slug"])
        self.assertEqual(len(recs), 2)
        for rec in recs:
            self.assertEqual(rec["role"], "other")
            self.assertEqual(rec["tag"], "inventory photo")
            self.assertEqual(rec["note"], "Private reference, never public")
            self.assertIn("sha256", rec["provenance"])

    def test_same_request_again_adds_no_card_and_no_photo(self):
        first = self.post(photos=[(PNG, "front.png"), (PNG2, "side.png")]).get_json()
        cards_before = self.card_files()
        images_before = len(self.linked(first["slug"]))
        r = self.post(photos=[(PNG, "front.png"), (PNG2, "side.png")])
        self.assertEqual(r.status_code, 201)
        body = r.get_json()
        self.assertFalse(body["created"])
        self.assertEqual(body["photos_added"], 0)
        self.assertEqual(self.card_files(), cards_before)
        self.assertEqual(len(self.linked(first["slug"])), images_before)

    def test_missing_name_gives_400_and_writes_nothing(self):
        r = self.post(name="", photos=[(PNG, "front.png")])
        self.assertEqual(r.status_code, 400)
        self.assertIn("name", r.get_json()["error"])
        self.assertEqual(self.card_files(), [])
        self.assertFalse(os.path.isdir(os.path.join(self.images, "new-piece-sf-1")))
        self.assertEqual([d for d in os.listdir(self.images)], [])

    def test_non_numeric_mini_count_gives_400_and_writes_nothing(self):
        r = self.post(mini_count="three", photos=[(PNG, "front.png")])
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.card_files(), [])

    def test_refused_photo_is_listed_and_other_photos_still_stored(self):
        r = self.post(photos=[(PNG, "front.gif"), (PNG2, "side.png")])
        self.assertEqual(r.status_code, 201, r.get_data(as_text=True))
        body = r.get_json()
        self.assertEqual(body["photos_added"], 1)
        self.assertEqual([e["file"] for e in body["photo_errors"]], ["front.gif"])
        self.assertEqual(len(self.linked(body["slug"])), 1)


    def test_stored_bytes_and_sha256_match_the_uploaded_photos(self):
        r = self.post(photos=[(PNG, "front.png"), (PNG2, "side.png")])
        body = r.get_json()
        d = linked_images._dir(body["slug"])
        recs = self.linked(body["slug"])
        expected = {hashlib.sha256(PNG).hexdigest(): PNG, hashlib.sha256(PNG2).hexdigest(): PNG2}
        self.assertEqual(sorted(rec["provenance"]["sha256"] for rec in recs), sorted(expected))
        for rec in recs:
            with open(os.path.join(d, rec["file"]), "rb") as fh:
                stored = fh.read()
            self.assertEqual(stored, expected[rec["provenance"]["sha256"]])
            self.assertEqual(hashlib.sha256(stored).hexdigest(), rec["provenance"]["sha256"])

    def test_second_piece_with_another_code_gets_its_own_card(self):
        first = self.post(code="SF-1", photos=[(PNG, "front.png")]).get_json()
        second = self.post(code="SF-2", name="Other Fox", photos=[(PNG2, "side.png")]).get_json()
        self.assertTrue(second["created"])
        self.assertNotEqual(first["slug"], second["slug"])
        self.assertEqual(len(self.card_files()), 2)
        self.assertEqual(len(self.linked(first["slug"])), 1)
        self.assertEqual(len(self.linked(second["slug"])), 1)


if __name__ == "__main__":
    unittest.main()
