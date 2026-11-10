"""Group entries: kind "group", the optional character `group` link, random group images, the fallback on request, members
(python3 -m unittest discover -s test -p 'test_*.py')."""
import io
import os
import shutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from test_linked_images import Base, PNG, appmod  # noqa: E402
from core import images, linked_images as L, store  # noqa: E402

GROUP, MEMBER, LONER = "Grp_Goblin", "Grp_Member", "Grp_Hermit"


def png(n):
    return PNG + bytes([n])


class GroupBase(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        store.save_detail({"name": GROUP, "kind": "group", "keywords": "group keywords"})
        store.save_detail({"name": MEMBER, "keywords": "gobs keywords", "group": GROUP})
        store.save_detail({"name": LONER, "keywords": "alone"})

    @classmethod
    def tearDownClass(cls):
        for s in (GROUP, MEMBER, LONER):
            store.delete(s)
        super().tearDownClass()

    def setUp(self):
        super().setUp()
        for s in (GROUP, MEMBER, LONER):
            shutil.rmtree(os.path.join(self.dir, s), ignore_errors=True)

    def fill(self, role="neutral-reference", n=4):
        return [L.add(GROUP, png(i), ".png", role) for i in range(n)]


class ValidationTests(GroupBase):
    def test_group_link_must_exist_and_be_a_group(self):
        for bad in ("No_Such_Group", LONER):
            with self.assertRaises(ValueError):
                store.save_detail({"name": "Bad", "keywords": "x", "group": bad})
        with self.assertRaises(ValueError):
            store.save_detail({"name": "Bad2", "kind": "group", "group": GROUP})
        self.assertIsNone(store.get("Bad"))
        self.assertEqual(store.get(MEMBER)["group"], GROUP)

    def test_a_link_inherits_nothing(self):
        m, g = store.get(MEMBER), store.get(GROUP)
        self.assertEqual(m["keywords"], "gobs keywords")
        self.assertNotIn("group keywords", m["keywords"])
        self.assertNotIn("group", g)

    def test_groups_are_not_renderable_and_not_queued(self):
        self.assertFalse(images.renderable(GROUP))
        self.assertTrue(images.renderable(MEMBER))
        with self.assertRaises(ValueError):
            images.generate(GROUP)

    def test_kind_filter_facets_and_list_row(self):
        self.assertEqual([r["slug"] for r in store.search(filters={"kind": ["group"]})], [GROUP])
        self.assertEqual(store.facets()["kind"].get("group"), 1)
        row = next(r for r in store.search() if r["slug"] == MEMBER)
        self.assertEqual(row["group"], GROUP)
        self.assertEqual(store.members_of(GROUP), [{"slug": MEMBER, "name": MEMBER, "image": 0}])


class RandomStoreTests(GroupBase):
    def test_seed_makes_the_pick_repeatable_and_all_come_from_the_role(self):
        recs = self.fill()
        self.fill("pose", 2)
        picks = {L.random_image(GROUP, None, s)["id"] for s in range(40)}
        self.assertTrue(len(picks) > 1 and picks <= {r["id"] for r in recs})
        self.assertEqual(L.random_image(GROUP, None, 7)["id"], L.random_image(GROUP, "neutral-reference", 7)["id"])
        self.assertEqual(L.random_image(GROUP, "pose", 1)["role"], "pose")
        self.assertTrue(L.random_image(GROUP, None, 1)["url"].endswith("/images/%s/file" % L.random_image(GROUP, None, 1)["id"]))

    def test_empty_role_non_group_and_bad_role_raise(self):
        self.fill("pose", 1)
        with self.assertRaises(L.NotFound):
            L.random_image(GROUP)  # default neutral-reference is empty
        with self.assertRaises(L.NotFound):
            L.random_image(LONER)
        with self.assertRaises(L.ValidationError):
            L.random_image(GROUP, "nope")


@unittest.skipIf(appmod is None, "Flask not installed")
class RouteTests(GroupBase):
    def setUp(self):
        super().setUp()
        self.c = appmod.app.test_client()

    def test_random_route(self):
        self.assertEqual((self.c.get("/api/groups/%s/image/random" % GROUP).status_code, self.c.get("/api/groups/%s/image/random" % GROUP).json), (404, {"error": "no images"}))
        recs = self.fill()
        a = self.c.get("/api/groups/%s/image/random?seed=3" % GROUP)
        self.assertEqual((a.status_code, a.json["id"] in {r["id"] for r in recs}), (200, True))
        self.assertEqual(a.json, self.c.get("/api/groups/%s/image/random?seed=3&role=neutral-reference" % GROUP).json)
        self.assertEqual(self.c.get("/api/groups/%s/image/random?seed=x" % GROUP).status_code, 400)
        self.assertEqual(self.c.get("/api/groups/%s/image/random?role=nope" % GROUP).status_code, 400)
        self.assertEqual(self.c.get("/api/groups/%s/image/random" % LONER).status_code, 404)

    def test_fallback_only_on_request_and_only_without_an_own_image(self):
        recs = self.fill()
        plain = self.c.get("/api/characters/%s" % MEMBER).json
        self.assertIsNone(plain["primaryImage"])
        self.assertNotIn("fromGroup", plain)
        fb = self.c.get("/api/characters/%s?fallback=group&seed=2" % MEMBER).json
        self.assertEqual(fb["fromGroup"], GROUP)
        self.assertTrue(fb["primaryImage"].startswith("/api/characters/%s/images/" % GROUP))
        self.assertIn(fb["primaryImage"].split("/")[-2], {r["id"] for r in recs})
        # list payload stays plain, and a character without a group link gets nothing
        row = next(r for r in self.c.get("/api/characters?fallback=group").json if r["slug"] == MEMBER)
        self.assertNotIn("fromGroup", row)
        self.assertIsNone(row["primaryImage"])
        lone = self.c.get("/api/characters/%s?fallback=group" % LONER).json
        self.assertEqual((lone["primaryImage"], "fromGroup" in lone), (None, False))
        # an own image wins
        mine = L.add(MEMBER, png(9), ".png", "pose")
        L.update(MEMBER, mine["id"], primary=True)
        own = self.c.get("/api/characters/%s?fallback=group" % MEMBER).json
        self.assertEqual(("fromGroup" in own, own["primaryImage"].split("/")[-2]), (False, mine["id"]))

    def test_fallback_with_an_empty_group_changes_nothing(self):
        d = self.c.get("/api/characters/%s?fallback=group" % MEMBER).json
        self.assertEqual((d["primaryImage"], "fromGroup" in d), (None, False))

    def test_image_bytes_fallback_and_header(self):
        self.fill(n=1)
        self.assertEqual(self.c.get("/api/characters/%s/image?fallback=group" % MEMBER).status_code, 200)
        r = self.c.get("/api/characters/%s/image?fallback=group" % MEMBER)
        self.assertEqual((r.data, r.headers.get("X-From-Group")), (png(0), GROUP))
        self.assertEqual(self.c.get("/api/characters/%s/image" % MEMBER).status_code, 404)

    def test_members_route_and_group_save_validation_over_http(self):
        m = self.c.get("/api/groups/%s/members" % GROUP).json
        self.assertEqual([x["slug"] for x in m["members"]], [MEMBER])
        self.assertEqual(self.c.get("/api/groups/%s/members" % LONER).status_code, 404)
        r = self.c.post("/api/characters", json={"name": "Bad3", "keywords": "x", "group": "Nope"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("does not exist", r.json["error"])


if __name__ == "__main__":
    unittest.main()
