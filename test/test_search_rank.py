"""Search ranking: name matches before other-field matches, stable by name inside a tier, empty query unchanged
(python3 -m unittest discover -s test -p 'test_*.py')."""
import os
import sys
import tempfile
import unittest

TMP = tempfile.mkdtemp(prefix="cf-rank-")
os.environ.setdefault("CHARACTERFORGE_DIR", os.path.join(TMP, "chars"))  # only if no other test module claimed the store first
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
from core import store  # noqa: E402

NAMES = ["Zqrat", "Zqrat Hound", "Zqrat Alpha", "The Zqrat Watch", "Aaa Zqrat Den"]
HOOK_ONLY = "Bard Zqgoat"


class RankTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for n in NAMES:
            store.save({"name": n, "keywords": "plain"})
        store.save({"name": HOOK_ONLY, "keywords": "plain", "faction": "aaa", "answers": {"hook": "once met a zqrat in a bar"}})

    @classmethod
    def tearDownClass(cls):
        for n in NAMES + [HOOK_ONLY]:
            store.delete(n)

    def names(self, *a, **kw):
        return [r["name"] for r in store.search(*a, **kw) if r["name"] in NAMES + [HOOK_ONLY]]

    def test_prefix_then_substring_then_other_fields_and_name_order_inside_a_tier(self):
        self.assertEqual(self.names("zqrat"), ["Zqrat", "Zqrat Alpha", "Zqrat Hound", "Aaa Zqrat Den", "The Zqrat Watch", HOOK_ONLY])

    def test_multi_term_query_uses_the_whole_query_as_a_prefix(self):
        self.assertEqual(self.names("zqrat hound"), ["Zqrat Hound"])
        self.assertEqual(self.names("watch zqrat"), ["The Zqrat Watch"])  # every term in the name, not a prefix: tier 1

    def test_descending_name_order_flips_inside_tiers_only(self):
        self.assertEqual(self.names("zqrat", order="desc"), ["Zqrat Hound", "Zqrat Alpha", "Zqrat", "The Zqrat Watch", "Aaa Zqrat Den", HOOK_ONLY])

    def test_other_sorts_and_an_empty_query_are_unchanged(self):
        everything = [r["name"] for r in store.search()]
        self.assertEqual(everything, sorted(everything, key=str.lower))
        # a non-name sort keeps its own order: the filled faction first, blanks after by name, no name-tier reordering
        self.assertEqual(self.names("zqrat", sort="faction"), [HOOK_ONLY, "Aaa Zqrat Den", "The Zqrat Watch", "Zqrat", "Zqrat Alpha", "Zqrat Hound"])
        self.assertEqual(sorted(self.names("zqrat", sort="updated")), sorted(self.names("zqrat")))
        self.assertEqual([r["name"] for r in store.search("")], everything)


if __name__ == "__main__":
    unittest.main()
