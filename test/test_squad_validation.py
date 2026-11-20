"""Squad validation applies to every public store write path: save_detail() and save()
(python3 -m unittest discover -s test -p 'test_*.py')."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from test_linked_images import Base  # noqa: E402,F401  (sets CHARACTERFORGE_DIR before store is used)
from core import store  # noqa: E402

A, B, SQUAD = "Sqv_A", "Sqv_B", "Sqv_Team"


class SquadValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        store.save_detail({"name": A, "keywords": "a"})
        store.save_detail({"name": B, "keywords": "b"})

    @classmethod
    def tearDownClass(cls):
        for s in (A, B, SQUAD):
            store.delete(s)

    def squad(self, members):
        return {"name": SQUAD, "kind": "squad", "keywords": "squad", "members": members}

    def invalid_squads(self):
        return [
            [{"slug": A, "count": 1}],  # too few
            [{"slug": A, "count": 1}, {"slug": A, "count": 2}],  # duplicate
            [{"slug": A, "count": 0}, {"slug": B, "count": 1}],  # bad count
            [{"slug": A, "count": 1}, {"slug": "Sqv_Missing", "count": 1}],  # unknown member
        ]

    def test_save_detail_rejects_invalid(self):
        for members in self.invalid_squads():
            with self.assertRaises(ValueError):
                store.save_detail(self.squad(members))
            self.assertIsNone(store.get(SQUAD))

    def test_save_rejects_invalid(self):
        for members in self.invalid_squads():
            with self.assertRaises(ValueError):
                store.save(self.squad(members))
            self.assertIsNone(store.get(SQUAD))

    def test_valid_squad_saves_via_both_paths(self):
        members = [{"slug": A, "count": 1}, {"slug": B, "count": 2}]
        self.assertEqual(store.save_detail(self.squad(members))["slug"], SQUAD)
        self.assertIsNotNone(store.get(SQUAD))
        store.delete(SQUAD)
        self.assertEqual(store.save(self.squad(members)), SQUAD)
        self.assertIsNotNone(store.get(SQUAD))


if __name__ == "__main__":
    unittest.main()
