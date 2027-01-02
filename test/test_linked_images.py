"""Linked images per entry: store module and HTTP routes (python3 -m unittest discover -s test -p 'test_*.py').

The route tests need Flask (the project venv has it) and are skipped without it; the store tests do not.
"""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

TMP = tempfile.mkdtemp(prefix="cf-linked-")
os.environ.setdefault("CHARACTERFORGE_DIR", os.path.join(TMP, "chars"))  # only if no other test module claimed the store first
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
from core import images, linked_images as L, store  # noqa: E402

try:
    import app as appmod  # noqa: E402
except ImportError:  # Flask is not installed
    appmod = None

PNG = b"\x89PNG\r\n\x1a\nlinked"
NEUTRAL = b"NEUTRAL-SENTINEL"
SLUG = "Linked_Goat"


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._saved_dir = images.IMAGES_DIR
        cls.dir = tempfile.mkdtemp(prefix="cf-linked-img-")
        images.IMAGES_DIR = cls.dir
        store.save({"name": "Linked Goat", "keywords": "anthro, goat"})
        cls.sample = next(r["slug"] for r in store.search() if r.get("sample"))

    @classmethod
    def tearDownClass(cls):
        images.IMAGES_DIR = cls._saved_dir
        shutil.rmtree(cls.dir, ignore_errors=True)

    def setUp(self):
        shutil.rmtree(os.path.join(self.dir, SLUG), ignore_errors=True)
        os.makedirs(os.path.join(self.dir, SLUG))
        with open(os.path.join(self.dir, SLUG, "neutral.png"), "wb") as fh:
            fh.write(NEUTRAL)

    def neutral_bytes(self):
        with open(os.path.join(self.dir, SLUG, "neutral.png"), "rb") as fh:
            return fh.read()


class StoreTests(Base):
    def test_add_then_list_newest_first_with_record_fields(self):
        a = L.add(SLUG, PNG, ".png", "outfit", "t1", "n1", "approved", {"seed": 1}, {"forge": "promptforge", "file": "a_0.png"})
        b = L.add(SLUG, PNG, ".png", "other")
        self.assertEqual(sorted(a), ["file", "id", "linkedAt", "note", "parts", "primary", "provenance", "role", "source", "tag", "verdict"])
        self.assertRegex(a["id"], r"^[0-9a-f]{12}$")
        self.assertEqual((a["role"], a["verdict"], a["provenance"], a["source"]["forge"]), ("outfit", "approved", {"seed": 1}, "promptforge"))
        self.assertEqual(b["verdict"], "needs-work")
        self.assertEqual([r["id"] for r in L.list_images(SLUG)], [b["id"], a["id"]])
        self.assertTrue(os.path.isfile(L.file_path(SLUG, a["id"])))

    def test_update_changes_only_editable_fields(self):
        a = L.add(SLUG, PNG, ".png", "outfit", "t", "n")
        r = L.update(SLUG, a["id"], verdict="rejected", note="changed")
        self.assertEqual((r["verdict"], r["note"], r["role"], r["tag"], r["file"]), ("rejected", "changed", "outfit", "t", a["file"]))
        with self.assertRaises(L.ValidationError):
            L.update(SLUG, a["id"], file="x.png")
        with self.assertRaises(L.ValidationError):
            L.update(SLUG, a["id"], role="nope")

    def test_remove_deletes_one_picture_and_keeps_neutral_and_siblings(self):
        a = L.add(SLUG, PNG, ".png", "other")
        b = L.add(SLUG, PNG, ".png", "other")
        path = L.file_path(SLUG, a["id"])
        self.assertEqual(L.remove(SLUG, a["id"]), a["id"])
        self.assertFalse(os.path.exists(path))
        self.assertEqual([r["id"] for r in L.list_images(SLUG)], [b["id"]])
        self.assertEqual(self.neutral_bytes(), NEUTRAL)

    def test_bad_input_raises_validation_error(self):
        for args in ((PNG, ".gif", "other"), (b"", ".png", "other"), (b"x" * (images.MAX_BYTES + 1), ".png", "other"), (PNG, ".png", "nope")):
            with self.assertRaises(L.ValidationError):
                L.add(SLUG, *args)
        with self.assertRaises(L.ValidationError):
            L.add(SLUG, PNG, ".png", "other", verdict="nope")
        with self.assertRaises(L.ValidationError):
            L.add(SLUG, PNG, ".png", "other", provenance=[1])

    def test_unknown_slug_and_id_raise_not_found(self):
        with self.assertRaises(L.NotFound):
            L.list_images("no_such_character")
        with self.assertRaises(L.NotFound):
            L.update(SLUG, "0" * 12, note="x")

    def test_traversal_is_refused_in_id_and_slug(self):
        for bad in ("../../etc/passwd", "..", "ABCDEF123456", "abc"):
            with self.assertRaises(L.ValidationError):
                L.file_path(SLUG, bad)
        with self.assertRaises(L.NotFound):
            L.list_images("../../etc")  # slugified to a name that is not a character
        self.assertTrue(L._dir("../../x").startswith(os.path.realpath(self.dir) + os.sep))

    def test_sample_entries_refuse_writes_but_can_be_read(self):
        with self.assertRaises(L.ReadOnlyEntry):
            L.add(self.sample, PNG, ".png", "other")
        self.assertEqual(L.list_images(self.sample), [])

    def test_star_keeps_first_picture_starred_when_second_is_starred(self):
        """After starring picture A then picture B, both remain starred (kills web/app.js:402 || -> && mutant)."""
        a = L.add(SLUG, PNG, ".png", "other")
        b = L.add(SLUG, PNG, ".png", "other")
        ra = L.update(SLUG, a["id"], star=True)
        self.assertTrue(ra["star"])
        rb = L.update(SLUG, b["id"], star=True)
        self.assertTrue(rb["star"])
        ra2 = L.update(SLUG, a["id"], star=True)
        self.assertTrue(ra2["star"])
        self.assertEqual(L.update(SLUG, a["id"], star=False)["star"], False)
        self.assertTrue(L.update(SLUG, b["id"], star=True)["star"])


@unittest.skipIf(appmod is None, "Flask not installed")
class RouteTests(Base):
    def setUp(self):
        super().setUp()
        self.c = appmod.app.test_client()

    def post(self, slug=SLUG, data=PNG, fn="a.png", ct="image/png", **form):
        form["image"] = (io.BytesIO(data), fn, ct)
        return self.c.post("/api/characters/%s/images" % slug, data=form, content_type="multipart/form-data")

    def test_add_list_patch_file_delete_round_trip(self):
        r = self.post(role="outfit", provenance=json.dumps({"seed": 3}), source=json.dumps({"forge": "promptforge", "file": "x"}))
        self.assertEqual(r.status_code, 201)
        rec = r.json
        got = self.c.get("/api/characters/%s/images" % SLUG).json
        self.assertEqual((got["slug"], [i["id"] for i in got["images"]], got["images"][0]["provenance"]), (SLUG, [rec["id"]], {"seed": 3}))
        p = self.c.patch("/api/characters/%s/images/%s" % (SLUG, rec["id"]), json={"verdict": "approved", "note": "n"})
        self.assertEqual((p.status_code, p.json["verdict"], p.json["role"]), (200, "approved", "outfit"))
        f = self.c.get("/api/characters/%s/images/%s/file" % (SLUG, rec["id"]))
        self.assertEqual((f.status_code, f.data), (200, PNG))
        d = self.c.delete("/api/characters/%s/images/%s" % (SLUG, rec["id"]))
        self.assertEqual(d.json, {"deleted": rec["id"]})
        self.assertEqual(self.c.get("/api/characters/%s/images" % SLUG).json["images"], [])
        self.assertEqual(self.neutral_bytes(), NEUTRAL)

    def test_bad_requests_answer_400(self):
        self.assertEqual(self.post(role="nope").status_code, 400)
        self.assertEqual(self.post(role="other", fn="a.gif", ct="image/gif").status_code, 400)
        self.assertEqual(self.post(role="other", provenance="{bad").status_code, 400)
        self.assertEqual(self.post(role="other", provenance="[1]").status_code, 400)
        self.assertEqual(self.post(role="other", data=b"x" * (images.MAX_BYTES + 5)).status_code, 400)
        self.assertEqual(self.c.post("/api/characters/%s/images" % SLUG, data={}).status_code, 400)
        rec = self.post(role="other").json
        url = "/api/characters/%s/images/%s" % (SLUG, rec["id"])
        self.assertEqual(self.c.patch(url, json={"file": "x"}).status_code, 400)
        self.assertEqual(self.c.patch(url, data="not json").status_code, 400)

    def test_unknown_slug_or_id_answers_404_and_sample_write_403(self):
        self.assertEqual(self.c.get("/api/characters/no_such_one/images").status_code, 404)
        self.assertEqual(self.post(slug="no_such_one", role="other").status_code, 404)
        zero = "/api/characters/%s/images/%s" % (SLUG, "0" * 12)
        self.assertEqual([self.c.patch(zero, json={"note": "a"}).status_code, self.c.delete(zero).status_code, self.c.get(zero + "/file").status_code], [404, 404, 404])
        self.assertEqual(self.post(slug=self.sample, role="other").status_code, 403)
        self.assertEqual(self.c.get("/api/characters/%s/images" % self.sample).status_code, 200)

    def test_link_target_descriptor(self):
        d = self.c.get("/api/link-target").json
        self.assertEqual((d["forge"], d["label"], d["entries_path"], d["images_path"]), ("characterforge", "CharacterForge", "/api/characters", "/api/characters/{slug}/images"))
        self.assertEqual((tuple(d["roles"]), tuple(d["verdicts"])), (L.roles(), L.VERDICTS))


class TemplateTests(unittest.TestCase):
    def test_strip_template_has_separate_star_and_face_controls(self):
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "app.js")
        with open(path, encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn('data-star="${esc(r.id)}" data-on="${r.star ? 1 : 0}"', src)  # star control keys on star
        self.assertIn('data-face="${esc(r.id)}"', src)  # separate face control
        self.assertIn("} star</button>", src)
        self.assertIn("} face</button>", src)
        self.assertIn("body: {star: on}", src)
        self.assertIn("body: {primary: true}", src)
        self.assertNotIn('data-on="${r.primary ? 1 : 0}" title="${r.primary ? \'Unstar', src)


if __name__ == "__main__":
    unittest.main()
