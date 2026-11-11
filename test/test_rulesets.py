"""Rulesets: data/rulesets/dnd-2024.json is complete and monotone, and rulesets.derive() computes the numbers a sheet shows from it.
python3 -m unittest test.test_rulesets; no model, no GPU, no network. The fixtures are made-up test characters, not real entries."""
import ast
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import rulesets  # noqa: E402

RS = rulesets.load("dnd-2024")


def spell(name, source="learned"):
    return {"name": name, "source": source}


def wizard3():
    return {"name": "Test Wizard", "class": "wizard", "level": 3, "abilities": {"str": 8, "dex": 14, "con": 12, "int": 16, "wis": 10, "cha": 10},
            "skill_proficiencies": ["arcana", "history"], "cantrips": [spell("Light"), spell("Mage Hand"), spell("Prestidigitation")],
            "spells": {"1": [spell("Shield"), spell("Magic Missile"), spell("Sleep"), spell("Detect Magic", "item")], "2": [spell("Misty Step"), spell("Web")]}}


def sorcerer5():
    return {"name": "Test Sorcerer", "class": "sorcerer", "level": 5, "abilities": {"str": 8, "dex": 14, "con": 14, "int": 10, "wis": 12, "cha": 18},
            "skill_proficiencies": ["persuasion"], "skill_expertise": ["persuasion"], "metamagic": ["Quickened Spell", "Heightened Spell"],
            "cantrips": [spell("Fire Bolt")] * 5, "spells": {"1": [spell("Shield")] * 4, "2": [spell("Hold Person")] * 2, "3": [spell("Fireball")] * 3}}


class FileTest(unittest.TestCase):
    def test_the_file_is_complete(self):
        self.assertEqual([a["id"] for a in RS["abilities"]], ["str", "dex", "con", "int", "wis", "cha"])
        self.assertEqual(len(RS["skills"]), 18)
        self.assertTrue(all(s["ability"] in {a["id"] for a in RS["abilities"]} for s in RS["skills"]))
        self.assertEqual(len({s["id"] for s in RS["skills"]}), 18)
        self.assertEqual(len(RS["proficiency_bonus"]), 20)
        self.assertEqual(len(RS["spell_slots"]["full_caster"]), 20)
        self.assertTrue(all(len(row) == 9 for row in RS["spell_slots"]["full_caster"]))
        self.assertIn("Player's Handbook", RS["source"]["book"])

    def test_tables_are_monotone(self):
        pb = RS["proficiency_bonus"]
        self.assertEqual((pb[0], pb[4], pb[8], pb[12], pb[16], pb[19]), (2, 3, 4, 5, 6, 6))
        self.assertEqual(pb, sorted(pb))
        slots = RS["spell_slots"]["full_caster"]
        for lv in range(9):
            col = [row[lv] for row in slots]
            self.assertEqual(col, sorted(col), "spell level %d" % (lv + 1))
        for i in range(1, 20):
            self.assertGreaterEqual(sum(slots[i]), sum(slots[i - 1]))
        for cid, cls in RS["classes"].items():
            for key in ("cantrips_known", "prepared_spells"):
                self.assertEqual(len(cls[key]), 20, (cid, key))
                self.assertEqual(cls[key], sorted(cls[key]), (cid, key))
        self.assertEqual(sorted(RS["classes"]), ["sorcerer", "wizard"])

    def test_known_rows_from_the_book(self):
        w, s = RS["classes"]["wizard"], RS["classes"]["sorcerer"]
        self.assertEqual((w["cantrips_known"][0], w["cantrips_known"][3], w["cantrips_known"][9]), (3, 4, 5))
        self.assertEqual((w["prepared_spells"][0], w["prepared_spells"][4], w["prepared_spells"][19]), (4, 9, 25))
        self.assertEqual((s["cantrips_known"][0], s["cantrips_known"][3], s["cantrips_known"][9]), (4, 5, 6))
        self.assertEqual((s["prepared_spells"][0], s["prepared_spells"][4], s["prepared_spells"][19]), (2, 9, 22))
        self.assertEqual([s["sorcery_points"][i] for i in (0, 1, 4, 19)], [None, 2, 5, 20])
        self.assertEqual(RS["spell_slots"]["full_caster"][4], [4, 3, 2, 0, 0, 0, 0, 0, 0])
        self.assertEqual(RS["spell_slots"]["full_caster"][19], [4, 3, 3, 3, 3, 2, 2, 1, 1])

    def test_passive_checks_name_real_skills(self):
        ids = {s["id"] for s in RS["skills"]}
        self.assertEqual([p["id"] for p in RS["passive_checks"]], ["passive_perception"])
        self.assertTrue(all(p["skill"] in ids and p["base"] == 10 for p in RS["passive_checks"]))

    def test_layout_sections_use_known_fields(self):
        ids = [sec["id"] for sec in RS["layout"]["sections"]]
        self.assertEqual(len(ids), len(set(ids)))
        for sec in RS["layout"]["sections"]:
            for f in sec["fields"]:
                self.assertTrue(f in RS["fields"] or f in ("proficiency_bonus", "passive_perception"), f)

    def test_the_engine_names_no_class_skill_or_ruleset(self):
        with open(rulesets.__file__, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        docstrings = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef))
                      and n.body and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
        words = {c.value.lower() for c in ast.walk(tree) if isinstance(c, ast.Constant) and isinstance(c.value, str) and id(c) not in docstrings}
        for rule_word in ("wizard", "sorcerer", "arcana", "perception", "dnd-2024", "full_caster"):
            self.assertNotIn(rule_word, words)


class LoadTest(unittest.TestCase):
    def test_list_and_load(self):
        self.assertIn({"id": "dnd-2024", "name": RS["name"]}, rulesets.list_rulesets())

    def test_unknown_or_malformed_ids_are_refused(self):
        for bad in ("nope", "", "../data/rulesets/dnd-2024", "DND-2024", None, 5):
            with self.assertRaises(rulesets.RulesetError, msg=repr(bad)):
                rulesets.load(bad)

    def test_a_new_game_is_just_a_new_file(self):
        d = tempfile.mkdtemp()
        try:
            shutil.copy(os.path.join(rulesets.RULESET_DIR, "dnd-2024.json"), d)
            with open(os.path.join(d, "wh40k.json"), "w") as fh:
                json.dump({"id": "wh40k", "name": "Warhammer 40,000", "fields": ["name"]}, fh)
            with open(os.path.join(d, "broken.json"), "w") as fh:
                fh.write("{")
            self.assertEqual([r["id"] for r in rulesets.list_rulesets(d)], ["dnd-2024", "wh40k"])
            self.assertEqual(rulesets.load("wh40k", d)["name"], "Warhammer 40,000")
            with self.assertRaises(rulesets.RulesetError):
                rulesets.load("broken", d)
        finally:
            shutil.rmtree(d)

    def test_an_id_cannot_climb_out_of_the_folder(self):
        base = tempfile.mkdtemp()
        try:
            os.mkdir(os.path.join(base, "rulesets"))
            with open(os.path.join(base, "evil.json"), "w") as fh:
                json.dump({"id": "../evil"}, fh)            # a file OUTSIDE the folder that even declares the traversal id
            with self.assertRaises(rulesets.RulesetError):
                rulesets.load("../evil", os.path.join(base, "rulesets"))
        finally:
            shutil.rmtree(base)

    def test_a_file_with_the_wrong_id_is_refused(self):
        d = tempfile.mkdtemp()
        try:
            with open(os.path.join(d, "abc.json"), "w") as fh:
                json.dump({"id": "other"}, fh)
            with self.assertRaises(rulesets.RulesetError):
                rulesets.load("abc", d)
        finally:
            shutil.rmtree(d)


class DeriveTest(unittest.TestCase):
    def test_modifier_rounds_down(self):
        self.assertEqual([rulesets.modifier(s) for s in (1, 8, 9, 10, 11, 12, 20)], [-5, -1, -1, 0, 0, 1, 5])

    def test_level_3_wizard(self):
        d = rulesets.derive(RS, wizard3())
        self.assertEqual((d["level"], d["proficiency_bonus"]), (3, 2))
        self.assertEqual(d["abilities"]["int"], {"score": 16, "modifier": 3, "save": 5, "save_proficient": True})
        self.assertEqual(d["abilities"]["str"]["modifier"], -1)
        self.assertEqual(d["abilities"]["dex"]["save"], 2)
        self.assertEqual(d["skills"]["arcana"]["bonus"], 5)            # int +3, proficient +2
        self.assertEqual(d["skills"]["athletics"]["bonus"], -1)
        self.assertEqual(d["passives"], {"passive_perception": 10})
        sc = d["spellcasting"]
        self.assertEqual((sc["ability"], sc["save_dc"], sc["attack_bonus"]), ("int", 13, 5))
        self.assertEqual(sc["slots"], [4, 2, 0, 0, 0, 0, 0, 0, 0])
        self.assertEqual(sc["cantrips"], {"allowed": 3, "count": 3, "status": "exact"})
        self.assertEqual(sc["prepared"], {"allowed": 6, "count": 5, "status": "under"})     # the item's Detect Magic is free
        self.assertIsNone(sc["sorcery_points"])

    def test_level_5_sorcerer(self):
        d = rulesets.derive(RS, sorcerer5())
        self.assertEqual((d["level"], d["proficiency_bonus"]), (5, 3))
        self.assertEqual(d["abilities"]["cha"], {"score": 18, "modifier": 4, "save": 7, "save_proficient": True})
        self.assertEqual(d["abilities"]["con"]["save"], 5)
        self.assertEqual(d["abilities"]["int"]["save"], 0)
        self.assertEqual(d["skills"]["persuasion"]["bonus"], 4 + 3 * 2)                      # expertise doubles the proficiency bonus
        sc = d["spellcasting"]
        self.assertEqual((sc["ability"], sc["save_dc"], sc["attack_bonus"]), ("cha", 15, 7))
        self.assertEqual(sc["slots"], [4, 3, 2, 0, 0, 0, 0, 0, 0])
        self.assertEqual(sc["cantrips"], {"allowed": 5, "count": 5, "status": "exact"})
        self.assertEqual(sc["prepared"], {"allowed": 9, "count": 9, "status": "exact"})
        self.assertEqual(sc["sorcery_points"], 5)

    def test_a_level_0_key_in_spells_is_not_a_prepared_spell(self):
        data = wizard3()
        data["spells"]["0"] = [spell("Light"), spell("Mage Hand")]
        self.assertEqual(rulesets.derive(RS, data)["spellcasting"]["prepared"]["count"], 5)

    def test_over_the_limit_and_source_rules(self):
        data = wizard3()
        data["spells"]["1"] += [spell("Sleep"), spell("Fog Cloud")]
        self.assertEqual(rulesets.derive(RS, data)["spellcasting"]["prepared"], {"allowed": 6, "count": 7, "status": "over"})
        data["spells"] = {"1": [spell("Cure Wounds", "feat"), spell("Burning Hands", "subclass")]}
        self.assertEqual(rulesets.derive(RS, data)["spellcasting"]["prepared"]["count"], 0)

    def test_no_class_means_no_spellcasting_and_bad_input_is_refused(self):
        d = rulesets.derive(RS, {"level": 1})
        self.assertIsNone(d["spellcasting"])
        self.assertEqual(d["abilities"]["str"]["modifier"], 0)
        for bad in ({"level": 0}, {"level": 21}, {"level": "x"}, {}, {"level": 3, "class": "bard"}):
            with self.assertRaises(rulesets.RulesetError, msg=repr(bad)):
                rulesets.derive(RS, bad)

    def test_unknown_fields_are_named_not_dropped(self):
        data = dict(wizard3(), mood="smug", zzz=1)
        self.assertEqual(rulesets.unknown_fields(RS, data), ["mood", "zzz"])
        self.assertEqual(rulesets.unknown_fields(RS, wizard3()), [])
        self.assertEqual(rulesets.unknown_fields(RS, None), [])


if __name__ == "__main__":
    unittest.main()
