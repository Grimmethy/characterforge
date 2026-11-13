"""Linked images: a stored rank per picture (1 = best) and the reorder route.

Run: .venv/bin/python -B -m unittest test.test_linked_order   (also as a file path or with `discover -s test -p 'test_*.py'`).
The route tests need Flask and are skipped without it.
"""
import glob
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

TMP = tempfile.mkdtemp(prefix="cf-order-")
os.environ.setdefault("CHARACTERFORGE_DIR", os.path.join(TMP, "chars"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import images, linked_images as L, store  # noqa: E402

try:
    import app as appmod  # noqa: E402
except ImportError:
    appmod = None

PNG = b"\x89PNG\r\n\x1a\norder"
SLUG = "Order_Goat"


def png(i):
    return PNG + bytes([i])


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._saved = images.IMAGES_DIR
        cls.dir = tempfile.mkdtemp(prefix="cf-order-img-")
        images.IMAGES_DIR = cls.dir
        store.save({"name": "Order Goat", "keywords": "anthro, goat"})
        cls.sample = next(r["slug"] for r in store.search() if r.get("sample"))

    @classmethod
    def tearDownClass(cls):
        images.IMAGES_DIR = cls._saved
        shutil.rmtree(cls.dir, ignore_errors=True)

    def setUp(self):
        shutil.rmtree(os.path.join(self.dir, SLUG), ignore_errors=True)
        os.makedirs(os.path.join(self.dir, SLUG))
        self.linked = os.path.join(self.dir, SLUG, "linked")

    def add_n(self, role, n):
        return [L.add(SLUG, png(i), ".png", role) for i in range(n)]

    def ids(self, role):
        return [r["id"] for r in L.list_images(SLUG) if r["role"] == role]

    def snapshot(self):
        out = {}
        for f in sorted(glob.glob(os.path.join(self.linked, "**", "*"), recursive=True)):
            if os.path.isfile(f):
                with open(f, "rb") as fh:
                    out[os.path.relpath(f, self.linked)] = fh.read()
        return out


class StoreTests(Base):
    def test_unranked_records_list_exactly_as_before(self):
        a, b, c = self.add_n("pose", 3)
        o = L.add(SLUG, png(9), ".png", "outfit")
        before = [r["id"] for r in L.list_images(SLUG)]
        self.assertEqual(before, [o["id"], c["id"], b["id"], a["id"]])        # newest first, as it always was
        self.assertTrue(all("rank" not in r for r in L.list_images(SLUG)))

    def test_reorder_sets_ranks_in_the_given_order_and_leaves_other_roles_alone(self):
        a, b, c = self.add_n("pose", 3)
        o = L.add(SLUG, png(9), ".png", "outfit")
        out = L.reorder(SLUG, "pose", [c["id"], a["id"], b["id"]])
        self.assertEqual([(r["id"], r["rank"]) for r in out], [(c["id"], 1), (a["id"], 2), (b["id"], 3)])
        self.assertEqual(self.ids("pose"), [c["id"], a["id"], b["id"]])
        self.assertNotIn("rank", [r for r in L.list_images(SLUG) if r["id"] == o["id"]][0])

    def test_unranked_pictures_sort_after_ranked_ones_in_their_old_order(self):
        a, b, c = self.add_n("pose", 3)
        L.reorder(SLUG, "pose", [a["id"], b["id"], c["id"]])
        d = L.add(SLUG, png(4), ".png", "pose")                                # a new picture is ranked last
        self.assertEqual(d["rank"], 4)
        self.assertEqual(self.ids("pose"), [a["id"], b["id"], c["id"], d["id"]])
        # a legacy unranked record joins a ranked role: ranked first, then it
        legacy = os.path.join(self.linked, "pose-04.json")
        with open(legacy) as fh:
            rec = json.load(fh)
        rec.pop("rank")
        with open(legacy, "w") as fh:
            json.dump(rec, fh)
        self.assertEqual(self.ids("pose"), [a["id"], b["id"], c["id"], d["id"]])
        self.assertEqual([r["id"] for r in L.list_images(SLUG) if r["role"] == "pose"][-1], d["id"])

    def test_bad_id_lists_are_refused_and_change_nothing(self):
        a, b, c = self.add_n("pose", 3)
        o = L.add(SLUG, png(9), ".png", "outfit")
        L.reorder(SLUG, "pose", [a["id"], b["id"], c["id"]])
        snap = self.snapshot()
        for bad in ([a["id"], b["id"]], [a["id"], b["id"], c["id"], "f" * 12], [a["id"], a["id"], b["id"]], [a["id"], b["id"], o["id"]],
                    [], "nope", [1, 2, 3], [a["id"], b["id"], "XYZ"]):
            with self.assertRaises(L.ValidationError):
                L.reorder(SLUG, "pose", bad)
        with self.assertRaises(L.ValidationError):
            L.reorder(SLUG, "not-a-role", [a["id"]])
        self.assertEqual(self.snapshot(), snap)

    def test_new_pictures_replace_and_role_change_follow_the_rank_rules(self):
        recs = self.add_n("pose", 3)
        L.reorder(SLUG, "pose", [recs[2]["id"], recs[0]["id"], recs[1]["id"]])      # ranks: r2=1, r0=2, r1=3
        new = L.add(SLUG, png(50), ".png", "pose", replace=recs[0]["id"])             # takes rank 2
        self.assertEqual(new["rank"], 2)
        self.assertEqual(self.ids("pose"), [recs[2]["id"], new["id"], recs[1]["id"]])
        moved = L.update(SLUG, recs[1]["id"], role="outfit")                          # outfit has no ranks: stays unranked
        self.assertNotIn("rank", moved)
        out = L.reorder(SLUG, "outfit", [moved["id"]])
        self.assertEqual(out[0]["rank"], 1)
        again = L.update(SLUG, new["id"], role="outfit")                              # outfit is ranked now: joins the end
        self.assertEqual(again["rank"], 2)
        self.assertEqual(self.ids("outfit"), [moved["id"], new["id"]])

    def test_rank_cannot_be_set_through_update(self):
        a = self.add_n("pose", 1)[0]
        with self.assertRaises(L.ValidationError):
            L.update(SLUG, a["id"], rank=1)

    def test_sample_entries_cannot_reorder(self):
        with self.assertRaises(L.ReadOnlyEntry):
            L.reorder(self.sample, "pose", [])

    def test_reorder_never_touches_files_or_ids(self):
        a, b, c = self.add_n("pose", 3)
        before = {k: v for k, v in self.snapshot().items() if not k.endswith(".json")}
        L.reorder(SLUG, "pose", [c["id"], b["id"], a["id"]])
        after = {k: v for k, v in self.snapshot().items() if not k.endswith(".json")}
        self.assertEqual(before, after)
        self.assertEqual(sorted(self.ids("pose")), sorted([a["id"], b["id"], c["id"]]))

    def test_a_failing_write_restores_the_records_already_written(self):
        a, b, c = self.add_n("pose", 3)
        L.reorder(SLUG, "pose", [a["id"], b["id"], c["id"]])
        snap = self.snapshot()
        real = L._write
        calls = {"n": 0}

        def flaky(d, rec):
            calls["n"] += 1
            if calls["n"] == 3:
                raise OSError("disk full")
            return real(d, rec)

        with mock.patch.object(L, "_write", flaky):
            with self.assertRaises(OSError):
                L.reorder(SLUG, "pose", [c["id"], b["id"], a["id"]])
        self.assertEqual(self.snapshot(), snap)


@unittest.skipIf(appmod is None, "Flask not installed")
class RouteTests(Base):
    def setUp(self):
        super().setUp()
        self.c = appmod.app.test_client()

    def post(self, role, i):
        return self.c.post("/api/characters/%s/images" % SLUG, data={"role": role, "image": (io.BytesIO(png(i)), "a.png", "image/png")},
                           content_type="multipart/form-data").get_json()

    def put(self, slug, body):
        return self.c.put("/api/characters/%s/images/order" % slug, json=body)

    def test_link_target_reports_rankable(self):
        self.assertTrue(self.c.get("/api/link-target").get_json()["rankable"])

    def test_order_route_ranks_and_the_listing_follows(self):
        a, b, c = (self.post("pose", i) for i in range(3))
        r = self.put(SLUG, {"role": "pose", "ids": [c["id"], a["id"], b["id"]]})
        self.assertEqual(r.status_code, 200)
        self.assertEqual([x["id"] for x in r.get_json()["images"]], [c["id"], a["id"], b["id"]])
        got = self.c.get("/api/characters/%s/images" % SLUG).get_json()["images"]
        self.assertEqual([x["id"] for x in got if x["role"] == "pose"], [c["id"], a["id"], b["id"]])
        self.assertEqual([x["rank"] for x in got if x["role"] == "pose"], [1, 2, 3])

    def test_order_route_errors(self):
        a, b = self.post("pose", 1), self.post("pose", 2)
        self.assertEqual(self.put(SLUG, {"role": "pose", "ids": [a["id"]]}).status_code, 400)
        self.assertEqual(self.put(SLUG, {"role": "nope", "ids": [a["id"], b["id"]]}).status_code, 400)
        self.assertEqual(self.put(SLUG, ["not", "an", "object"]).status_code, 400)
        self.assertEqual(self.put("no_such_character", {"role": "pose", "ids": []}).status_code, 404)
        self.assertEqual(self.put(self.sample, {"role": "pose", "ids": []}).status_code, 403)
        r = self.c.patch("/api/characters/%s/images/%s" % (SLUG, a["id"]), json={"rank": 1})
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
