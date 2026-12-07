"""Account-scoped storage (FF-1/1a): the owner keeps characters/ and images/; every other account gets libraries/<id>/ and cannot reach the owner's files.

Run: .venv/bin/python -B -m unittest test.test_accounts   (or `discover -s test -p 'test_*.py'`). Route tests need Flask and are skipped without it.
"""
import io
import os
import shutil
import sys
import tempfile
import unittest

TMP = tempfile.mkdtemp(prefix="cf-accounts-env-")
# Like the other test modules: point the store at temp folders BEFORE importing it, so whichever module is imported first never binds the real folders.
os.environ.setdefault("CHARACTERFORGE_DIR", os.path.join(TMP, "chars"))
os.environ.setdefault("CHARACTERFORGE_IMAGES_DIR", os.path.join(TMP, "images"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import accounts, images, linked_images, store  # noqa: E402

try:
    import app as appmod  # noqa: E402
except ImportError:
    appmod = None

PNG = b"\x89PNG\r\n\x1a\naccounts"


class Folders(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cf-accounts-")
        saved = (store.USER_DIR, images.IMAGES_DIR, os.environ.get("CHARACTERFORGE_LIBRARIES_DIR"))
        store.USER_DIR = os.path.join(self.tmp, "characters")
        images.IMAGES_DIR = os.path.join(self.tmp, "images")
        os.environ["CHARACTERFORGE_LIBRARIES_DIR"] = os.path.join(self.tmp, "libraries")

        def restore():
            store.USER_DIR, images.IMAGES_DIR = saved[0], saved[1]
            if saved[2] is None:
                os.environ.pop("CHARACTERFORGE_LIBRARIES_DIR", None)
            else:
                os.environ["CHARACTERFORGE_LIBRARIES_DIR"] = saved[2]
            shutil.rmtree(self.tmp, ignore_errors=True)
        self.addCleanup(restore)

    def as_account(self, account):
        token = accounts.set_current(account)
        self.addCleanup(accounts.reset, token)


class ResolveTest(unittest.TestCase):
    def test_missing_or_blank_header_is_the_owner(self):
        self.assertIsNone(accounts.resolve(None))
        self.assertIsNone(accounts.resolve("  "))

    def test_valid_ids(self):
        for ok in ("player-1", "a", "x_y", "a" * 64):
            self.assertEqual(accounts.resolve(ok), ok)

    def test_traversal_and_bad_ids_are_rejected(self):
        for bad in ("../owner", "..", "a/b", "A", "a.b", "a" * 65, "x y", "/etc"):
            with self.assertRaises(accounts.InvalidAccount, msg=bad):
                accounts.resolve(bad)
        with self.assertRaises(accounts.InvalidAccount):
            accounts.set_current("../x")


class OwnerDefaultTest(Folders):
    def test_owner_default_is_unchanged(self):
        self.assertEqual(store.user_dir(), store.USER_DIR)
        self.assertEqual(images.images_root(), images.IMAGES_DIR)
        store.save({"name": "Owner Goat", "keywords": "goat"})
        self.assertTrue(os.path.isfile(os.path.join(store.USER_DIR, "owner_goat.md")) or
                        any(f.endswith(".md") for f in os.listdir(store.USER_DIR)))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "libraries")))


class IsolationTest(Folders):
    def test_second_account_is_isolated_from_the_owner(self):
        store.save({"name": "Owner Goat", "keywords": "goat"})
        owner_slugs = {r["slug"] for r in store.list_all() if not r.get("sample")}
        self.assertTrue(owner_slugs)
        self.as_account("player-1")
        self.assertEqual(store.user_dir(), os.path.join(os.path.realpath(self.tmp), "libraries", "player-1", "characters"))
        self.assertEqual({r["slug"] for r in store.list_all() if not r.get("sample")}, set(), "the player sees none of the owner's characters")
        for slug in owner_slugs:
            got = store.get(slug)
            self.assertTrue(got is None or got.get("sample"), "the owner's character is not readable from the player's library")
        store.save({"name": "Player Hero", "keywords": "hero"})
        self.assertTrue(os.path.isdir(os.path.join(self.tmp, "libraries", "player-1", "characters")))
        player_slugs = {r["slug"] for r in store.list_all() if not r.get("sample")}
        owner = accounts.set_current(None)
        self.addCleanup(accounts.reset, owner)
        self.assertFalse(player_slugs & {r["slug"] for r in store.list_all() if not r.get("sample")}, "the owner does not see the player's character")

    def test_images_go_to_the_account_library(self):
        self.as_account("player-2")
        store.save({"name": "Player Hero", "keywords": "hero"})
        slug = next(r["slug"] for r in store.list_all() if not r.get("sample"))
        linked_images.add(slug, PNG, ".png", "pose")
        self.assertTrue(os.path.isdir(os.path.join(self.tmp, "libraries", "player-2", "images")))
        self.assertFalse(os.path.exists(images.IMAGES_DIR) and os.listdir(images.IMAGES_DIR), "nothing lands in the owner's images folder")


@unittest.skipIf(appmod is None, "Flask is not installed")
class RouteTest(Folders):
    def setUp(self):
        super().setUp()
        self.client = appmod.app.test_client()

    def test_owner_without_header_and_player_with_header_see_different_libraries(self):
        self.assertEqual(self.client.post("/api/characters", json={"name": "Owner Goat", "keywords": "goat"}).status_code, 200)
        own = {r["slug"] for r in self.client.get("/api/characters").get_json() if not r.get("sample")}
        mine = {r["slug"] for r in self.client.get("/api/characters", headers={"X-Account-Id": "player-1"}).get_json() if not r.get("sample")}
        self.assertTrue(own)
        self.assertFalse(own & mine)

    def test_invalid_account_is_400(self):
        r = self.client.get("/api/characters", headers={"X-Account-Id": "../owner"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("invalid account id", r.get_json()["error"])

    def test_owner_only_actions_are_403_for_a_player(self):
        h = {"X-Account-Id": "player-1"}
        self.assertEqual(self.client.post("/api/characters/x/image/generate", json={}, headers=h).status_code, 403)
        self.assertEqual(self.client.post("/api/import", json={}, headers=h).status_code, 403)
        self.assertEqual(self.client.post("/api/characters/x/images/abc/send-to-promptforge", headers=h).status_code, 403)

    def test_image_upload_is_account_scoped(self):
        h = {"X-Account-Id": "player-3"}
        self.assertEqual(self.client.post("/api/characters", json={"name": "Player Hero", "keywords": "hero"}, headers=h).status_code, 200)
        slug = next(r["slug"] for r in self.client.get("/api/characters", headers=h).get_json() if not r.get("sample"))
        r = self.client.post(f"/api/characters/{slug}/images", headers=h,
                             data={"image": (io.BytesIO(PNG), "a.png", "image/png"), "role": "pose"}, content_type="multipart/form-data")
        self.assertIn(r.status_code, (200, 201), r.get_data(as_text=True))
        self.assertTrue(os.path.isdir(os.path.join(self.tmp, "libraries", "player-3", "images")))
        listed = self.client.get(f"/api/characters/{slug}/images").get_json()
        self.assertFalse(listed and (listed.get("images") if isinstance(listed, dict) else listed), "the owner does not see the player's images")


if __name__ == "__main__":
    unittest.main()
