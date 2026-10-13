"""Archetype / form / variant + search tests (python3 -m unittest discover -s test -p 'test_*.py')."""
import os
import sys
import tempfile
import unittest

TMP = tempfile.mkdtemp(prefix="cf-arch-")
for d in ("chars", "forms"):
    os.makedirs(os.path.join(TMP, d))
os.environ.update({"CHARACTERFORGE_DIR": os.path.join(TMP, "chars"), "CHARACTERFORGE_FORMS_DIR": os.path.join(TMP, "forms")})
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
from core import archetypes, store  # noqa: E402

archetypes.save_form("goat", {"name": "Goat", "keywords": "anthro, goat, horns", "negative_add": "human face"})
archetypes.save_form("human", {"name": "Human", "keywords": "human", "negative_add": "fur"})
store.save({"name": "Pig Baron", "keywords": "anthro, pig, monocle", "faction": "Bourgeois", "tags": ["rich", "Villain"], "role": "owner"})
store.save({"name": "Lone Gnome", "keywords": "1girl, gnome, hat"})
PEASANT = {"name": "Peasant A", "kind": "archetype", "keywords": "1boy, ragged tunic, sunburnt", "negative_add": "armour",
           "faction": "peasants", "role": "labourer", "project": "enough", "forms": ["human", "goat"],
           "answers": {"hook": "Quarry hand."},
           "conditions": [{"id": "tired", "name": "Tired", "keywords": "dark circles", "negative": "smiling"},
                          {"id": "gaunt", "name": "Gaunt", "keywords": "hollow cheeks"}]}
store.save(PEASANT)
archetypes.sync("Peasant_A")


class Archetypes(unittest.TestCase):
    def test_variants_generated_per_form(self):
        g = store.get("Peasant_A_goat")
        self.assertEqual(g["kind"], "variant")
        self.assertEqual(g["keywords"], "anthro, goat, horns, 1boy, ragged tunic, sunburnt")
        self.assertEqual(g["negative_add"], "human face, armour")
        self.assertEqual(g["archetype"], "Peasant_A")
        self.assertIn("human", store.get("Peasant_A_human")["keywords"])

    def test_variants_carry_the_ladder_for_promptforge(self):
        self.assertEqual([c["id"] for c in store.get("Peasant_A_goat")["conditions"]], ["tired", "gaunt"])

    def test_resolve_applies_condition_in_order(self):
        r = archetypes.resolve("Peasant_A", "goat", "Tired")
        self.assertTrue(r["keywords"].endswith("sunburnt, dark circles"))
        self.assertEqual(r["negative_add"], "human face, armour, smiling")
        self.assertEqual(archetypes.resolve("Peasant_A", "goat", "gaunt")["condition"], "gaunt")
        with self.assertRaises(ValueError):
            archetypes.resolve("Peasant_A", "goat", "nope")
        self.assertIsNone(archetypes.resolve("Peasant_A", "lizard"))
        self.assertIsNone(archetypes.resolve("Pig_Baron", "goat"))  # not an archetype

    def test_form_edit_regenerates_variants(self):
        archetypes.save_form("goat", {"name": "Goat", "keywords": "anthro, goat, curly horns"})
        self.assertIn("curly horns", store.get("Peasant_A_goat")["keywords"])
        archetypes.save_form("goat", {"name": "Goat", "keywords": "anthro, goat, horns", "negative_add": "human face"})

    def test_dropping_a_form_removes_its_variant(self):
        store.save(dict(PEASANT, forms=["human"]))
        archetypes.sync("Peasant_A")
        self.assertIsNone(store.get("Peasant_A_goat"))
        store.save(PEASANT)
        archetypes.sync("Peasant_A")
        self.assertIsNotNone(store.get("Peasant_A_goat"))

    def test_variants_hidden_by_default(self):
        names = [r["name"] for r in store.search()]
        self.assertNotIn("Peasant A (Goat)", names)
        self.assertIn("Peasant A (Goat)", [r["name"] for r in store.search(variants=True)])


class Search(unittest.TestCase):
    def test_species_inferred_and_explicit_wins(self):
        by = {r["name"]: r for r in store.search(variants=True)}
        self.assertEqual(by["Pig Baron"]["species"], "pig")
        self.assertEqual(by["Lone Gnome"]["species"], "gnome")
        self.assertEqual(by["Peasant A (Goat)"]["species"], "goat")

    def test_text_query_and_filters(self):
        self.assertEqual([r["name"] for r in store.search("monocle")], ["Pig Baron"])
        self.assertEqual([r["name"] for r in store.search("pig baron owner")], ["Pig Baron"])
        self.assertEqual([r["name"] for r in store.search(filters={"faction": ["bourgeois"]})], ["Pig Baron"])
        self.assertEqual([r["name"] for r in store.search(filters={"project": ["enough"]})], ["Peasant A"])
        self.assertEqual([r["name"] for r in store.search(tags=["rich", "villain"])], ["Pig Baron"])
        self.assertEqual(store.search("zzz"), [])

    def test_sort_puts_blanks_last_both_ways(self):
        mine = {"Pig Baron", "Peasant A", "Lone Gnome"}  # other tests / shipped samples share the store
        asc = [r["name"] for r in store.search(sort="faction") if r["name"] in mine]
        desc = [r["name"] for r in store.search(sort="faction", order="desc") if r["name"] in mine]
        self.assertEqual(asc, ["Pig Baron", "Peasant A", "Lone Gnome"])
        self.assertEqual(desc, ["Peasant A", "Pig Baron", "Lone Gnome"])
        self.assertEqual([r["name"] for r in store.search(order="desc") if r["name"] in mine][0], "Pig Baron")

    def test_facets_count(self):
        f = store.facets()
        self.assertEqual(f["faction"].get("bourgeois"), 1)
        self.assertEqual(f["faction"].get("peasants"), 1)
        self.assertEqual(f["tags"]["rich"], 1)
        self.assertEqual(f["kind"]["archetype"], 1)


if __name__ == "__main__":
    unittest.main()
