"""Character sheets on an entry: the `sheet` key, the sheet routes, and the print page (python3 -m unittest test.test_sheet).
Temp folders only (CHARACTERFORGE_DIR), no model, no GPU; the fixtures are made-up test characters, not real entries."""
import json
import os
import shutil
import sys
import tempfile
import unittest

TMP = tempfile.mkdtemp(prefix="cf-sheet-")
os.environ.setdefault("CHARACTERFORGE_DIR", os.path.join(TMP, "chars"))  # only if no other test module claimed the store first
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import store  # noqa: E402

try:
    import app as appmod  # noqa: E402
except ImportError:  # Flask is not installed
    appmod = None

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def spell(name, source="learned"):
    return {"name": name, "source": source}


def wizard3(**extra):
    data = {"name": "Testa Wizard", "class": "wizard", "level": 3, "species": "Gnome",
            "abilities": {"str": 8, "dex": 14, "con": 12, "int": 16, "wis": 10, "cha": 10}, "skill_proficiencies": ["arcana"],
            "cantrips": [spell("Light"), spell("Mage Hand"), spell("Prestidigitation")],
            "spells": {"1": [spell("Shield"), spell("Magic Missile"), spell("Detect Magic", "item")], "2": [spell("Misty Step")]},
            "equipment": ["Quarterstaff"], "notes": "A made-up fixture."}
    data.update(extra)
    return {"ruleset": "dnd-2024", "data": data}


@unittest.skipIf(appmod is None, "Flask is not installed")
class SheetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert os.path.realpath(store.USER_DIR).startswith(os.path.realpath(tempfile.gettempdir())), "the store must be a temp folder"

    def setUp(self):
        self.c = appmod.app.test_client()
        self.slug = "Sheet_Fixture"
        store.delete(self.slug)
        self.base = {"name": "Sheet Fixture", "keywords": "gnome, wizard", "answers": {"hook": "A test hook."}, "tags": ["x"]}

    def tearDown(self):
        store.delete(self.slug)

    def path(self):
        return os.path.join(store.USER_DIR, self.slug + ".md")

    def post(self, **extra):
        return self.c.post("/api/characters", json=dict(self.base, **extra))

    def test_round_trip_keeps_other_keys_and_a_later_save_keeps_the_sheet(self):
        self.assertEqual(self.post(sheet=wizard3(), species="gnome", faction="adventurers").status_code, 200)
        got = store.get(self.slug)
        self.assertEqual((got["sheet"], got["species"], got["faction"], got["tags"]), (wizard3(), "gnome", "adventurers", ["x"]))
        self.assertEqual(self.post(sheet=wizard3(), species="gnome", faction="adventurers", role="scholar").status_code, 200)
        self.assertEqual(store.get(self.slug)["sheet"], wizard3())
        self.assertEqual(store.get(self.slug)["role"], "scholar")

    def test_unknown_ruleset_and_malformed_sheet_are_400(self):
        for bad in ({"ruleset": "nope", "data": {}}, {"ruleset": "dnd-2024"}, {"ruleset": "dnd-2024", "data": "x"}, "text", {}, {"data": {}}):
            r = self.post(sheet=bad)
            self.assertEqual(r.status_code, 400, bad)
        self.assertFalse(os.path.exists(self.path()))

    def test_an_entry_without_a_sheet_is_unchanged_byte_for_byte(self):
        self.post()
        with open(self.path(), "rb") as fh:
            before = fh.read()
        self.assertNotIn(b"sheet", before)
        self.post()                                              # an identical save changes nothing
        with open(self.path(), "rb") as fh:
            self.assertEqual(fh.read(), before)
        self.assertEqual(self.c.get("/api/characters/%s/sheet" % self.slug).get_json()["sheet"], None)

    def test_get_sheet_returns_derived_values(self):
        self.post(sheet=wizard3())
        j = self.c.get("/api/characters/%s/sheet" % self.slug).get_json()
        self.assertEqual(j["slug"], self.slug)
        self.assertEqual(j["unknown_fields"], [])
        self.assertIsNone(j["derived_error"])
        d = j["derived"]
        self.assertEqual((d["level"], d["proficiency_bonus"], d["skills"]["arcana"]["bonus"]), (3, 2, 5))
        self.assertEqual((d["spellcasting"]["save_dc"], d["spellcasting"]["attack_bonus"]), (13, 5))
        self.assertEqual(d["spellcasting"]["prepared"], {"allowed": 6, "count": 3, "status": "under"})
        self.assertEqual(self.c.get("/api/characters/Nobody_Here/sheet").status_code, 404)

    def test_put_saves_validates_and_keeps_the_entry(self):
        self.post(species="gnome")
        r = self.c.put("/api/characters/%s/sheet" % self.slug, json=wizard3())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["derived"]["spellcasting"]["ability"], "int")
        got = store.get(self.slug)
        self.assertEqual((got["sheet"], got["species"], got["keywords"]), (wizard3(), "gnome", "gnome, wizard"))
        self.assertEqual(self.c.put("/api/characters/%s/sheet" % self.slug, json={"ruleset": "nope", "data": {}}).status_code, 400)
        self.assertEqual(self.c.put("/api/characters/%s/sheet" % self.slug, data="[1]", content_type="application/json").status_code, 400)
        self.assertEqual(store.get(self.slug)["sheet"], wizard3())     # the refused saves changed nothing

    def test_put_on_a_sample_is_403(self):
        sample = next(r["slug"] for r in store.search() if r.get("sample"))
        self.assertEqual(self.c.put("/api/characters/%s/sheet" % sample, json=wizard3()).status_code, 403)

    def test_unknown_fields_are_flagged_not_dropped(self):
        self.c.put("/api/characters/%s/sheet" % self.post().get_json()["slug"], json=wizard3(mood="smug"))
        j = self.c.get("/api/characters/%s/sheet" % self.slug).get_json()
        self.assertEqual(j["unknown_fields"], ["mood"])
        self.assertEqual(j["sheet"]["data"]["mood"], "smug")

    def test_a_bad_level_is_reported_not_a_crash(self):
        self.post(sheet=wizard3(level=99))
        j = self.c.get("/api/characters/%s/sheet" % self.slug).get_json()
        self.assertIsNone(j["derived"])
        self.assertIn("level", j["derived_error"])
        self.assertEqual(self.c.get("/sheet/" + self.slug).status_code, 400)

    def test_rulesets_routes(self):
        self.assertIn("dnd-2024", [r["id"] for r in self.c.get("/api/rulesets").get_json()])
        self.assertEqual(self.c.get("/api/rulesets/dnd-2024").get_json()["id"], "dnd-2024")
        self.assertEqual(self.c.get("/api/rulesets/nope").status_code, 404)

    def test_print_page_has_the_name_the_level_and_every_spell(self):
        self.post(sheet=wizard3())
        r = self.c.get("/sheet/" + self.slug)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "text/html")
        html = r.get_data(as_text=True)
        self.assertIn("Testa Wizard", html)
        self.assertIn("Level: 3", html)
        for name in ("Light", "Mage Hand", "Prestidigitation", "Shield", "Magic Missile", "Detect Magic", "Misty Step", "Quarterstaff"):
            self.assertIn(name, html)
        self.assertIn("@page { size: letter", html)
        self.assertIn("Spell save DC", html)
        self.assertIn("(item)", html)                    # a non-learned spell carries its source
        self.assertNotIn("(learned)", html)

    def test_print_page_escapes_entry_values(self):
        self.post(sheet=wizard3(name="<script>alert(1)</script>", notes="<img src=x onerror=1>"))
        html = self.c.get("/sheet/" + self.slug).get_data(as_text=True)
        self.assertNotIn("<script>alert", html)
        self.assertNotIn("<img src=x", html)
        self.assertIn("&lt;script&gt;", html)

    def test_print_page_404_without_a_sheet_or_entry(self):
        self.post()
        self.assertEqual(self.c.get("/sheet/" + self.slug).status_code, 404)
        self.assertEqual(self.c.get("/sheet/Nobody_Here").status_code, 404)


class WebTests(unittest.TestCase):
    def test_the_editor_carries_the_sheet_and_shows_the_print_link(self):
        with open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8") as fh:
            js = fh.read()
        with open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8") as fh:
            html = fh.read()
        self.assertIn("sheet: c.sheet", js)
        self.assertIn("/sheet/", js)
        self.assertIn('id="printSheet"', html)
        self.assertIn("hidden", html[html.index('id="printSheet"'):html.index('id="printSheet"') + 120])


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
