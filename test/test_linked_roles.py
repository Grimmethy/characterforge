"""Linked-image roles: role list from data/image-categories.json, the 10-per-role cap and replace, <role>-<NN> naming,
primary star and primaryImage, parts field (python3 -m unittest discover -s test -p 'test_*.py')."""
import io
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from test_linked_images import Base, PNG, NEUTRAL, SLUG, appmod  # noqa: E402
from core import linked_images as L  # noqa: E402


def png(n):
    return PNG + bytes([n])


class RoleTests(Base):
    def test_roles_come_from_the_category_file(self):
        self.assertEqual(L.roles(), ("neutral-reference", "pose", "action", "expression", "outfit", "cameo-variant", "storyboard-still", "other"))
        saved = L.CATEGORIES_PATH
        tmp = os.path.join(self.dir, "cats.json")
        with open(tmp, "w") as fh:
            json.dump([{"id": "zeta", "label": "Zeta", "order": 2}, {"id": "alpha", "label": "Alpha", "order": 1}], fh)
        try:
            L.CATEGORIES_PATH = tmp
            self.assertEqual(L.roles(), ("alpha", "zeta"))
            self.assertEqual(L.add(SLUG, PNG, ".png", "zeta")["file"], "zeta-01.png")
            with self.assertRaises(L.ValidationError):
                L.add(SLUG, PNG, ".png", "pose")
        finally:
            L.CATEGORIES_PATH = saved

    def test_naming_takes_the_lowest_free_number_per_role(self):
        a, b, c = (L.add(SLUG, png(i), ".png", "pose") for i in range(3))
        self.assertEqual([a["file"], b["file"], c["file"]], ["pose-01.png", "pose-02.png", "pose-03.png"])
        L.remove(SLUG, b["id"])
        self.assertEqual(L.add(SLUG, png(9), ".jpg", "pose")["file"], "pose-02.jpg")
        self.assertEqual(L.add(SLUG, png(9), ".png", "action")["file"], "action-01.png")
        self.assertTrue(os.path.isfile(os.path.join(self.dir, SLUG, "linked", "pose-02.json")))
        self.assertEqual(L.file_path(SLUG, a["id"]), os.path.join(os.path.realpath(self.dir), SLUG, "linked", "pose-01.png"))

    def test_hub_style_id_named_files_still_work(self):
        d = os.path.join(self.dir, SLUG, "linked")
        os.makedirs(d)
        old = "0123456789ab"
        with open(os.path.join(d, old + ".png"), "wb") as fh:
            fh.write(PNG)
        with open(os.path.join(d, old + ".json"), "w") as fh:
            json.dump({"id": old, "file": old + ".png", "role": "outfit", "tag": "", "note": "", "verdict": "approved",
                       "provenance": {}, "source": {"forge": "", "file": ""}, "linkedAt": 1}, fh)
        self.assertEqual([r["id"] for r in L.list_images(SLUG)], [old])
        self.assertEqual(L.list_images(SLUG)[0]["parts"], [])
        L.update(SLUG, old, note="x")
        self.assertTrue(os.path.isfile(os.path.join(d, old + ".json")))
        self.assertEqual(L.add(SLUG, PNG, ".png", "outfit")["file"], "outfit-01.png")
        L.remove(SLUG, old)
        self.assertFalse(os.path.exists(os.path.join(d, old + ".png")))

    def test_cap_of_ten_and_replace_moves_the_old_pair_to_trash(self):
        recs = [L.add(SLUG, png(i), ".png", "expression") for i in range(10)]
        with self.assertRaises(L.RoleFull) as cm:
            L.add(SLUG, png(99), ".png", "expression")
        self.assertEqual((cm.exception.role, len(cm.exception.entries)), ("expression", 10))
        self.assertEqual(len(L.list_images(SLUG)), 10)
        L.add(SLUG, png(99), ".png", "pose")  # other roles are unaffected
        target = recs[3]
        new = L.add(SLUG, png(99), ".png", "expression", replace=target["id"])
        self.assertEqual(new["file"], "expression-04.png")
        ids = [r["id"] for r in L.list_images(SLUG)]
        self.assertNotIn(target["id"], ids)
        self.assertIn(new["id"], ids)
        hist = os.listdir(os.path.join(self.dir, SLUG, "linked", ".trash"))
        self.assertEqual(sorted(x.split("-", 1)[1] for x in hist), ["expression-04.json", "expression-04.png"])
        with open(os.path.join(self.dir, SLUG, "linked", ".trash", [h for h in hist if h.endswith(".png")][0]), "rb") as fh:
            self.assertEqual(fh.read(), png(3))
        with self.assertRaises(L.NotFound):
            L.add(SLUG, png(1), ".png", "expression", replace="ffffffffffff")
        self.assertEqual(self.neutral_bytes(), NEUTRAL)

    def test_role_change_respects_the_cap(self):
        full = [L.add(SLUG, png(i), ".png", "action") for i in range(10)]
        other = L.add(SLUG, PNG, ".png", "pose")
        with self.assertRaises(L.RoleFull):
            L.update(SLUG, other["id"], role="action")
        self.assertEqual(L.update(SLUG, full[0]["id"], role="action")["role"], "action")

    def test_primary_is_exclusive_and_primary_image_falls_back(self):
        self.assertEqual(L.primary_image(SLUG), "/api/characters/%s/image" % SLUG)  # neutral.png
        a = L.add(SLUG, png(1), ".png", "pose")
        b = L.add(SLUG, png(2), ".png", "pose")
        self.assertEqual(L.primary_image(SLUG), "/api/characters/%s/image" % SLUG)  # neutral beats an unstarred linked one
        L.update(SLUG, a["id"], primary=True)
        L.update(SLUG, b["id"], primary=True)
        flags = {r["id"]: r["primary"] for r in L.list_images(SLUG)}
        self.assertEqual(flags, {a["id"]: False, b["id"]: True})
        self.assertEqual(L.primary_image(SLUG), "/api/characters/%s/images/%s/file" % (SLUG, b["id"]))
        with self.assertRaises(L.ValidationError):
            L.update(SLUG, a["id"], primary="yes")
        os.remove(os.path.join(self.dir, SLUG, "neutral.png"))
        L.update(SLUG, b["id"], primary=False)
        self.assertEqual(L.primary_image(SLUG), "/api/characters/%s/images/%s/file" % (SLUG, a["id"]))  # first (oldest) linked
        L.remove(SLUG, a["id"])
        L.remove(SLUG, b["id"])
        self.assertIsNone(L.primary_image(SLUG))

    def test_primary_image_is_fresh_after_write_even_if_key_is_constant(self):
        a = L.add(SLUG, png(1), ".png", "pose")
        b = L.add(SLUG, png(2), ".png", "pose")
        L.update(SLUG, a["id"], primary=True)
        saved = L._primary_key
        L._primary_key = lambda slug: (1, 2)  # mtime and file count never change
        try:
            self.assertEqual(L.primary_image(SLUG), "/api/characters/%s/images/%s/file" % (SLUG, a["id"]))
            L.update(SLUG, b["id"], primary=True)  # overwrites an existing .json; count unchanged
            self.assertEqual(L.primary_image(SLUG), "/api/characters/%s/images/%s/file" % (SLUG, b["id"]))
        finally:
            L._primary_key = saved

    def test_parts_default_stored_verbatim_and_must_be_a_list(self):
        a = L.add(SLUG, PNG, ".png", "other")
        self.assertEqual(a["parts"], [])
        b = L.add(SLUG, PNG, ".png", "other", parts=[{"slot": "hat", "id": 3}])
        self.assertEqual(L.update(SLUG, b["id"], parts=["x"])["parts"], ["x"])
        for bad in ("hat", {"a": 1}):
            with self.assertRaises(L.ValidationError):
                L.add(SLUG, PNG, ".png", "other", parts=bad)
            with self.assertRaises(L.ValidationError):
                L.update(SLUG, a["id"], parts=bad)


    def test_star_is_per_picture_and_separate_from_primary(self):
        a = L.add(SLUG, png(1), ".png", "pose")
        b = L.add(SLUG, png(2), ".png", "pose")

        def stars():
            return {r["id"]: r["star"] for r in L.list_images(SLUG)}

        self.assertEqual(stars(), {a["id"]: False, b["id"]: False})
        L.update(SLUG, a["id"], star=True)
        self.assertEqual(stars(), {a["id"]: True, b["id"]: False})
        self.assertEqual({r["id"]: r["primary"] for r in L.list_images(SLUG)}, {a["id"]: False, b["id"]: False})
        L.update(SLUG, b["id"], primary=True)
        self.assertEqual(stars(), {a["id"]: True, b["id"]: False})
        L.update(SLUG, b["id"], note="x")
        self.assertEqual(stars(), {a["id"]: True, b["id"]: False})

    def test_star_is_saved_in_the_json_record(self):
        a = L.add(SLUG, png(1), ".png", "pose")
        L.update(SLUG, a["id"], star=True)
        jpath = os.path.splitext(L.file_path(SLUG, a["id"]))[0] + ".json"
        with open(jpath, encoding="utf-8") as fh:
            rec = json.load(fh)
        self.assertIs(rec["star"], True)


@unittest.skipIf(appmod is None, "Flask not installed")
class RoleRouteTests(Base):
    def setUp(self):
        super().setUp()
        self.c = appmod.app.test_client()

    def post(self, n=1, **form):
        form["image"] = (io.BytesIO(png(n)), "a.png", "image/png")
        return self.c.post("/api/characters/%s/images" % SLUG, data=form, content_type="multipart/form-data")

    def test_link_target_lists_categories_and_the_cap(self):
        d = self.c.get("/api/link-target").json
        self.assertEqual((d["max_per_role"], [c["id"] for c in d["categories"]]), (10, list(d["roles"])))
        self.assertIn("pose", d["roles"])

    def test_eleventh_post_is_409_with_entries_and_replace_swaps(self):
        ids = [self.post(i, role="action").json["id"] for i in range(10)]
        r = self.post(50, role="action")
        self.assertEqual(r.status_code, 409)
        self.assertEqual((r.json["error"], r.json["role"], r.json["count"], sorted(e["id"] for e in r.json["entries"])), ("role full", "action", 10, sorted(ids)))
        ok = self.post(51, role="action", replace=ids[0])
        self.assertEqual((ok.status_code, ok.json["file"]), (201, "action-01.png"))
        self.assertEqual(self.post(52, role="action", replace="ffffffffffff").status_code, 404)
        self.assertEqual(self.post(53, role="pose", parts="[1,2]").json["parts"], [1, 2])
        self.assertEqual(self.post(54, role="pose", parts='{"a":1}').status_code, 400)

    def test_patch_primary_and_character_payloads_expose_primary_image(self):
        self.assertEqual(self.c.get("/api/characters/%s" % SLUG).json["primaryImage"], "/api/characters/%s/image" % SLUG)
        rec = self.post(1, role="pose").json
        p = self.c.patch("/api/characters/%s/images/%s" % (SLUG, rec["id"]), json={"primary": True})
        self.assertEqual((p.status_code, p.json["primary"]), (200, True))
        want = "/api/characters/%s/images/%s/file" % (SLUG, rec["id"])
        self.assertEqual(self.c.get("/api/characters/%s" % SLUG).json["primaryImage"], want)
        row = next(r for r in self.c.get("/api/characters").json if r["slug"] == SLUG)
        self.assertEqual(row["primaryImage"], want)


@unittest.skipIf(appmod is None, "Flask not installed")
class StarRoleTests(Base):
    def setUp(self):
        super().setUp()
        self.c = appmod.app.test_client()

    def url(self, rec):
        return "/api/characters/%s/images/%s" % (SLUG, rec["id"])

    def stars(self):
        return {r["id"]: r["star"] for r in self.c.get("/api/characters/%s/images" % SLUG).json["images"]}

    def test_starring_two_pictures_keeps_both_stars(self):
        a = L.add(SLUG, png(1), ".png", "pose")
        b = L.add(SLUG, png(2), ".png", "pose")
        self.assertEqual(self.c.patch(self.url(a), json={"star": True}).status_code, 200)
        self.assertEqual(self.c.patch(self.url(b), json={"star": True}).status_code, 200)
        self.assertEqual(self.stars(), {a["id"]: True, b["id"]: True})

    def test_choosing_a_face_leaves_every_star_unchanged(self):
        a, b, c = (L.add(SLUG, png(i), ".png", "pose") for i in range(3))
        self.c.patch(self.url(a), json={"star": True})
        self.c.patch(self.url(c), json={"star": True})
        before = self.stars()
        self.assertEqual(self.c.patch(self.url(b), json={"primary": True}).status_code, 200)
        self.assertEqual(self.stars(), before)
        self.assertEqual(before, {a["id"]: True, b["id"]: False, c["id"]: True})

    def test_record_without_star_key_loads_as_not_starred(self):
        a = L.add(SLUG, png(1), ".png", "pose")
        jpath = os.path.splitext(L.file_path(SLUG, a["id"]))[0] + ".json"
        with open(jpath, encoding="utf-8") as fh:
            rec = json.load(fh)
        rec["primary"] = True
        with open(jpath, "w", encoding="utf-8") as fh:
            json.dump(rec, fh)
        L._invalidate(SLUG)
        with open(jpath, encoding="utf-8") as fh:
            self.assertNotIn("star", json.load(fh))
        self.assertIs(L.list_images(SLUG)[0]["star"], False)
        self.assertEqual(L.primary_image(SLUG), "/api/characters/%s/images/%s/file" % (SLUG, a["id"]))


if __name__ == "__main__":
    unittest.main()
