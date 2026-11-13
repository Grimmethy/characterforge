"""Linked images: removal goes to a .trash folder and is purged after one day; restore; the routes.

Run: .venv/bin/python -B -m unittest test.test_linked_trash   (also as a file path or with `discover -s test -p 'test_*.py'`).
The route tests need Flask and are skipped without it.
"""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

TMP = tempfile.mkdtemp(prefix="cf-trash-")
os.environ.setdefault("CHARACTERFORGE_DIR", os.path.join(TMP, "chars"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import images, linked_images as L, store  # noqa: E402

try:
    import app as appmod  # noqa: E402
except ImportError:
    appmod = None

PNG = b"\x89PNG\r\n\x1a\ntrash"
NEUTRAL = b"NEUTRAL-SENTINEL"
SLUG = "Trash_Goat"
DAY = 86400


def png(i):
    return PNG + bytes([i])


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._saved = images.IMAGES_DIR
        cls.dir = tempfile.mkdtemp(prefix="cf-trash-img-")
        images.IMAGES_DIR = cls.dir
        store.save({"name": "Trash Goat", "keywords": "anthro, goat"})
        cls.sample = next(r["slug"] for r in store.search() if r.get("sample"))

    @classmethod
    def tearDownClass(cls):
        images.IMAGES_DIR = cls._saved
        shutil.rmtree(cls.dir, ignore_errors=True)

    def setUp(self):
        shutil.rmtree(os.path.join(self.dir, SLUG), ignore_errors=True)
        os.makedirs(os.path.join(self.dir, SLUG))
        with open(os.path.join(self.dir, SLUG, "neutral.png"), "wb") as fh:
            fh.write(NEUTRAL)
        self.linked = os.path.join(self.dir, SLUG, "linked")
        self.trash = os.path.join(self.linked, ".trash")

    def trashed(self):
        return sorted(os.listdir(self.trash)) if os.path.isdir(self.trash) else []

    def stamp_of(self, name):
        return int(name.split("-", 1)[0])


class StoreTests(Base):
    def test_remove_moves_the_pair_to_trash_and_lists_nothing(self):
        a = L.add(SLUG, png(1), ".png", "pose")
        b = L.add(SLUG, png(2), ".png", "pose")
        self.assertEqual(L.remove(SLUG, a["id"]), a["id"])
        self.assertEqual([r["id"] for r in L.list_images(SLUG)], [b["id"]])
        self.assertFalse(os.path.exists(os.path.join(self.linked, "pose-01.png")))
        names = self.trashed()
        self.assertEqual(sorted(n.split("-", 1)[1] for n in names), ["pose-01.json", "pose-01.png"])
        with open(os.path.join(self.trash, [n for n in names if n.endswith(".png")][0]), "rb") as fh:
            self.assertEqual(fh.read(), png(1))
        with open(os.path.join(self.dir, SLUG, "neutral.png"), "rb") as fh:
            self.assertEqual(fh.read(), NEUTRAL)

    def test_replace_sends_the_old_picture_to_trash(self):
        recs = [L.add(SLUG, png(i), ".png", "action") for i in range(10)]
        L.add(SLUG, png(99), ".png", "action", replace=recs[2]["id"])
        self.assertEqual(sorted(n.split("-", 1)[1] for n in self.trashed()), ["action-03.json", "action-03.png"])
        self.assertFalse(os.path.isdir(os.path.join(self.linked, ".history")))

    def test_purge_deletes_only_after_a_day_by_the_stamp_not_the_file_time(self):
        a = L.add(SLUG, png(1), ".png", "pose")
        L.remove(SLUG, a["id"])
        stamp = self.stamp_of(self.trashed()[0]) / 1000.0
        os.utime(os.path.join(self.trash, self.trashed()[0]), (0, 0))      # an old file time must not matter
        self.assertEqual(L.purge_trash(now=stamp + DAY - 1), [])
        self.assertEqual(len(self.trashed()), 2)
        gone = L.purge_trash(now=stamp + DAY + 1)
        self.assertEqual(sorted(g["file"].split("-", 1)[1] for g in gone), ["pose-01.json", "pose-01.png"])
        self.assertEqual({g["slug"] for g in gone}, {SLUG})
        self.assertGreater(sum(g["bytes"] for g in gone), len(png(1)))
        self.assertEqual(self.trashed(), [])

    def test_purge_never_touches_pictures_records_neutral_history_or_unstamped_files(self):
        keep = L.add(SLUG, png(5), ".png", "other")
        a = L.add(SLUG, png(1), ".png", "pose")
        L.remove(SLUG, a["id"])
        old = "1000000000000-old-01.png"                                      # a stamped name in .history is not ours to purge
        os.makedirs(os.path.join(self.linked, ".history"))
        with open(os.path.join(self.linked, ".history", old), "wb") as fh:
            fh.write(b"h")
        with open(os.path.join(self.trash, "notes.txt"), "wb") as fh:        # no stamp: ignored
            fh.write(b"n")
        L.purge_trash(now=10 ** 11)
        self.assertEqual(os.listdir(self.trash), ["notes.txt"])
        self.assertTrue(os.path.isfile(os.path.join(self.linked, ".history", old)))
        self.assertTrue(os.path.isfile(L.file_path(SLUG, keep["id"])))
        with open(os.path.join(self.dir, SLUG, "neutral.png"), "rb") as fh:
            self.assertEqual(fh.read(), NEUTRAL)

    def test_restore_puts_the_picture_back_with_its_record(self):
        a = L.add(SLUG, png(1), ".png", "pose", "t", "n")
        L.remove(SLUG, a["id"])
        name = [n for n in self.trashed() if n.endswith(".png")][0]
        rec = L.restore_trash(SLUG, name)
        self.assertEqual((rec["id"], rec["file"], rec["tag"], rec["note"]), (a["id"], "pose-01.png", "t", "n"))
        self.assertEqual([r["id"] for r in L.list_images(SLUG)], [a["id"]])
        self.assertEqual(self.trashed(), [])

    def test_restore_takes_a_free_number_when_the_old_one_was_reused(self):
        a = L.add(SLUG, png(1), ".png", "pose")
        L.remove(SLUG, a["id"])
        b = L.add(SLUG, png(2), ".png", "pose")                              # reuses pose-01
        self.assertEqual(b["file"], "pose-01.png")
        name = [n for n in self.trashed() if n.endswith(".png")][0]
        rec = L.restore_trash(SLUG, name)
        self.assertEqual(rec["file"], "pose-02.png")
        self.assertEqual(sorted(r["file"] for r in L.list_images(SLUG)), ["pose-01.png", "pose-02.png"])

    def test_restore_refuses_a_full_role_a_purged_picture_and_a_sample(self):
        a = L.add(SLUG, png(1), ".png", "pose")
        L.remove(SLUG, a["id"])
        name = [n for n in self.trashed() if n.endswith(".png")][0]
        for i in range(10):
            L.add(SLUG, png(10 + i), ".png", "pose")
        with self.assertRaises(L.RoleFull):
            L.restore_trash(SLUG, name)
        self.assertEqual(len(L.list_images(SLUG)), 10)                      # nothing changed
        self.assertTrue(os.path.isfile(os.path.join(self.trash, name)))
        L.purge_trash(now=10 ** 11)
        with self.assertRaises(L.NotFound):
            L.restore_trash(SLUG, name)
        with self.assertRaises(L.ReadOnlyEntry):
            L.restore_trash(self.sample, name)
        with self.assertRaises(L.ValidationError):
            L.restore_trash(SLUG, "../../etc/passwd")

    def test_list_trash_reports_role_size_and_age(self):
        a = L.add(SLUG, png(1), ".png", "outfit", "tg")
        L.remove(SLUG, a["id"])
        stamp = self.stamp_of(self.trashed()[0]) / 1000.0
        items = L.list_trash(now=stamp + 120)
        self.assertEqual(len(items), 1)
        self.assertEqual((items[0]["slug"], items[0]["role"], items[0]["tag"], items[0]["age_s"]), (SLUG, "outfit", "tg", 120))
        self.assertEqual(items[0]["size"], len(png(1)))

    def test_a_sample_entry_cannot_remove(self):
        with self.assertRaises(L.ReadOnlyEntry):
            L.remove(self.sample, "0" * 12)


@unittest.skipIf(appmod is None, "Flask not installed")
class RouteTests(Base):
    def setUp(self):
        super().setUp()
        self.c = appmod.app.test_client()

    def post(self, role, data=PNG, **form):
        form["role"] = role
        form["image"] = (io.BytesIO(data), "a.png", "image/png")
        return self.c.post("/api/characters/%s/images" % SLUG, data=form, content_type="multipart/form-data")

    def test_delete_trashes_and_the_trash_routes_list_restore_and_purge(self):
        rec = self.post("pose").get_json()
        r = self.c.delete("/api/characters/%s/images/%s" % (SLUG, rec["id"]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.c.get("/api/characters/%s/images" % SLUG).get_json()["images"], [])
        items = self.c.get("/api/trash").get_json()["items"]
        self.assertEqual([(i["slug"], i["role"]) for i in items if i["slug"] == SLUG], [(SLUG, "pose")])
        name = [i["name"] for i in items if i["slug"] == SLUG][0]
        back = self.c.post("/api/trash/%s/%s/restore" % (SLUG, name))
        self.assertEqual(back.status_code, 200)
        self.assertEqual(back.get_json()["id"], rec["id"])
        self.c.delete("/api/characters/%s/images/%s" % (SLUG, rec["id"]))
        self.assertEqual(self.c.post("/api/images/purge-trash").get_json()["removed"], [])   # fresh: kept
        self.assertEqual(len(self.trashed()), 2)

    def test_restore_errors_are_409_404_and_403(self):
        rec = self.post("pose").get_json()
        self.c.delete("/api/characters/%s/images/%s" % (SLUG, rec["id"]))
        name = [n for n in self.trashed() if n.endswith(".png")][0]
        for i in range(10):
            self.post("pose", data=png(20 + i))
        self.assertEqual(self.c.post("/api/trash/%s/%s/restore" % (SLUG, name)).status_code, 409)
        self.assertEqual(self.c.post("/api/trash/%s/1000000000000-nope-01.png/restore" % SLUG).status_code, 404)
        self.assertEqual(self.c.post("/api/trash/%s/%s/restore" % (self.sample, name)).status_code, 403)

    def test_purge_route_reports_what_it_deleted(self):
        rec = self.post("pose").get_json()
        self.c.delete("/api/characters/%s/images/%s" % (SLUG, rec["id"]))
        old = os.path.join(self.trash, "1000000000000-pose-09.png")
        with open(old, "wb") as fh:
            fh.write(b"12345")
        body = self.c.post("/api/images/purge-trash").get_json()
        self.assertEqual([g["file"] for g in body["removed"]], ["1000000000000-pose-09.png"])
        self.assertEqual(body["bytes_freed"], 5)
        self.assertFalse(os.path.exists(old))

    def test_web_confirm_text_says_one_day(self):
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "app.js"), encoding="utf-8") as fh:
            self.assertIn("It is deleted after 1 day", fh.read())


class CliTests(Base):
    def test_cli_purges_and_dry_run_deletes_nothing(self):
        a = L.add(SLUG, png(1), ".png", "pose")
        L.remove(SLUG, a["id"])
        old = os.path.join(self.trash, "1000000000000-pose-09.png")
        with open(old, "wb") as fh:
            fh.write(b"12345")
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
        import purge_trash
        self.assertEqual(purge_trash.main(["--dry-run"]), 0)
        self.assertTrue(os.path.exists(old))
        self.assertEqual(purge_trash.main([]), 0)
        self.assertFalse(os.path.exists(old))
        self.assertEqual(len(self.trashed()), 2)


if __name__ == "__main__":
    unittest.main()
