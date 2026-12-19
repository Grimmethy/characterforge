"""Tests for FF-4/4a: age chart loader and stage lookup.

Covers:
  - Stage ages follow 0..20 then step 5 to max for each species.
  - All three shipped JSON files load and validate.
  - A malformed JSON file raises ValidationError with a clear message including the file path.
  - get_stage returns the correct stage for a given age.
  - get_stage returns None for ages beyond the species norm lifespan.
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))

from core import agecharts


class TestStageAgesPattern(unittest.TestCase):
    """Stage ages must be 0..20 then step 5 to the max for every species."""

    EXPECTED = {
        "human": {
            "lifespan": 80,
            "expected": list(range(0, 21)) + list(range(21, 81, 5)),
        },
        "goat": {
            "lifespan": 18,
            "expected": list(range(0, 19)),
        },
        "pig": {
            "lifespan": 20,
            "expected": list(range(0, 21)),
        },
    }

    def test_stage_ages_match_pattern(self):
        agecharts.load_all()
        for species, info in self.EXPECTED.items():
            chart = agecharts.get_chart(species)
            self.assertIsNotNone(chart, f"{species} chart not loaded")
            ages = [s["age_years"] for s in chart.stages]
            self.assertEqual(ages, info["expected"],
                             f"{species}: ages {ages} != expected {info['expected']}")


class TestFileLoadingAndValidation(unittest.TestCase):
    """Every shipped JSON file loads and validates."""

    def setUp(self):
        self.original_charts_dir = agecharts.CHARTS_DIR
        self.tmp_dir = tempfile.mkdtemp()
        agecharts.CHARTS_DIR = self.tmp_dir

    def tearDown(self):
        agecharts.CHARTS_DIR = self.original_charts_dir
        agecharts._loaded = False
        agecharts._charts = {}
        import shutil
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _copy_shipped(self, species: str):
        shipped = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "data", "age-charts", f"{species}.json"
        )
        dest = os.path.join(self.tmp_dir, f"{species}.json")
        with open(shipped, "rb") as src, open(dest, "wb") as dst:
            dst.write(src.read())

    def test_human_loads(self):
        self._copy_shipped("human")
        charts = agecharts.load_all()
        self.assertIn("human", charts)
        self.assertEqual(charts["human"].species_norm_lifespan, 80)

    def test_goat_loads(self):
        self._copy_shipped("goat")
        charts = agecharts.load_all()
        self.assertIn("goat", charts)
        self.assertEqual(charts["goat"].species_norm_lifespan, 18)

    def test_pig_loads(self):
        self._copy_shipped("pig")
        charts = agecharts.load_all()
        self.assertIn("pig", charts)
        self.assertEqual(charts["pig"].species_norm_lifespan, 20)

    def test_all_three_load_together(self):
        for sp in ("human", "goat", "pig"):
            self._copy_shipped(sp)
        charts = agecharts.load_all()
        self.assertEqual(sorted(charts.keys()), ["goat", "human", "pig"])


class TestMalformedFileRaisesValidationError(unittest.TestCase):
    """A bad chart file must raise ValidationError with a clear message including the path."""

    def setUp(self):
        self.original_charts_dir = agecharts.CHARTS_DIR
        self.tmp_dir = tempfile.mkdtemp()
        agecharts.CHARTS_DIR = self.tmp_dir

    def tearDown(self):
        agecharts.CHARTS_DIR = self.original_charts_dir
        agecharts._loaded = False
        agecharts._charts = {}
        import shutil
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _write(self, name: str, content):
        path = os.path.join(self.tmp_dir, name)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(content, f)
        return path

    def test_missing_species_key(self):
        self._write("human.json", {"species_norm_lifespan": 80, "stages": []})
        with self.assertRaises(agecharts.ValidationError) as ctx:
            agecharts.load_all()
        self.assertIn("human.json", str(ctx.exception))
        self.assertIn("'species'", str(ctx.exception))

    def test_missing_stages_key(self):
        self._write("goat.json", {"species": "goat", "species_norm_lifespan": 18})
        with self.assertRaises(agecharts.ValidationError) as ctx:
            agecharts.load_all()
        self.assertIn("goat.json", str(ctx.exception))
        self.assertIn("'stages'", str(ctx.exception))

    def test_stage_missing_prompt(self):
        # Build a valid-count pig chart but with one stage missing 'prompt'.
        stages = [{"id": f"pig_{i}", "age_years": i,
                    "prompt": {"body": "b", "face": "f", "wear": "w"}}
                   for i in range(21)]
        stages[5].pop("prompt")  # remove prompt from stage 5
        self._write("pig.json", {"species": "pig", "species_norm_lifespan": 20, "stages": stages})
        with self.assertRaises(agecharts.ValidationError) as ctx:
            agecharts.load_all()
        self.assertIn("pig.json", str(ctx.exception))
        self.assertIn("'prompt'", str(ctx.exception))

    def test_wrong_age_pattern(self):
        # Right count (21) but wrong ages (every 2 years, so only 11 unique ages in 0..20).
        self._write("pig.json", {
            "species": "pig",
            "species_norm_lifespan": 20,
            "stages": [{"id": f"pig_{i}", "age_years": i * 2,
                        "prompt": {"body": "b", "face": "f", "wear": "w"}}
                       for i in range(21)],
        })
        with self.assertRaises(agecharts.ValidationError) as ctx:
            agecharts.load_all()
        self.assertIn("pig.json", str(ctx.exception))
        # The error mentions the mismatched ages.
        self.assertIn("stage ages", str(ctx.exception))

    def test_invalid_json_file(self):
        path = os.path.join(self.tmp_dir, "pig.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write("{not valid json")
        with self.assertRaises(agecharts.ValidationError):
            agecharts.load_all()


class TestStageLookup(unittest.TestCase):
    """get_stage returns the correct stage and None for out-of-range ages."""

    def setUp(self):
        self.original_charts_dir = agecharts.CHARTS_DIR
        self.tmp_dir = tempfile.mkdtemp()
        agecharts.CHARTS_DIR = self.tmp_dir

    def tearDown(self):
        agecharts.CHARTS_DIR = self.original_charts_dir
        agecharts._loaded = False
        agecharts._charts = {}
        import shutil
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _load(self, species: str):
        shipped = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "data", "age-charts", f"{species}.json"
        )
        dest = os.path.join(self.tmp_dir, f"{species}.json")
        with open(shipped, "rb") as src, open(dest, "wb") as dst:
            dst.write(src.read())
        agecharts.load_all()

    def test_human_stage_at_26(self):
        self._load("human")
        stage = agecharts.get_stage("human", 26)
        self.assertIsNotNone(stage)
        self.assertEqual(stage["age_years"], 26)
        self.assertEqual(stage["id"], "human_22")

    def test_human_stage_at_0(self):
        self._load("human")
        stage = agecharts.get_stage("human", 0)
        self.assertIsNotNone(stage)
        self.assertEqual(stage["age_years"], 0)
        self.assertEqual(stage["id"], "human_00")

    def test_human_stage_beyond_lifespan_returns_none(self):
        self._load("human")
        self.assertIsNone(agecharts.get_stage("human", 81))
        self.assertIsNone(agecharts.get_stage("human", 100))

    def test_human_stage_negative_returns_none(self):
        self._load("human")
        self.assertIsNone(agecharts.get_stage("human", -1))

    def test_unknown_species_returns_none(self):
        self._load("human")
        self.assertIsNone(agecharts.get_stage("dragon", 5))

    def test_goat_stage_at_18(self):
        self._load("goat")
        stage = agecharts.get_stage("goat", 18)
        self.assertIsNotNone(stage)
        self.assertEqual(stage["age_years"], 18)

    def test_goat_stage_beyond_lifespan_returns_none(self):
        self._load("goat")
        self.assertIsNone(agecharts.get_stage("goat", 19))

    def test_stage_has_prompt_fields(self):
        self._load("human")
        stage = agecharts.get_stage("human", 31)
        self.assertIsNotNone(stage)
        self.assertIn("body", stage["prompt"])
        self.assertIn("face", stage["prompt"])
        self.assertIn("wear", stage["prompt"])
        self.assertIsInstance(stage["prompt"]["body"], str)
        self.assertIsInstance(stage["prompt"]["face"], str)
        self.assertIsInstance(stage["prompt"]["wear"], str)

    def test_load_all_required_before_get_stage(self):
        with self.assertRaises(RuntimeError):
            agecharts.get_stage("human", 5)


if __name__ == "__main__":
    unittest.main()
