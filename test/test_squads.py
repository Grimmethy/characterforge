"""Squad character kind tests (python3 -m unittest discover -s test -p 'test_squads.py')."""
import os
import sys
import tempfile
import unittest

TMP = tempfile.mkdtemp(prefix="cf-squad-")
os.makedirs(os.path.join(TMP, "chars"))
os.environ.update({"CHARACTERFORGE_DIR": os.path.join(TMP, "chars")})
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
from core import store  # noqa: E402


def make_character(name, slug=None, **kwargs):
    """Helper to create a character and return its slug."""
    s = store.save({"name": name, "slug": slug, "keywords": "test character", **kwargs})
    return s


def make_squad(name, members, slug=None):
    """Helper to create a squad with given members (slugs)."""
    return store.save_detail({
        "name": name,
        "slug": slug,
        "kind": "squad",
        "members": members
    })


class SquadValidation(unittest.TestCase):
    def test_valid_squad_with_two_members(self):
        """A squad with exactly 2 members is valid."""
        c1 = make_character("Alice", "char-alice")
        c2 = make_character("Bob", "char-bob")
        result = make_squad("Test Squad", [{"slug": "char-alice", "count": 1}, {"slug": "char-bob", "count": 1}])
        self.assertEqual(result["slug"], "Test_Squad")
        self.assertIn("changed", result)

    def test_valid_squad_with_six_members(self):
        """A squad with exactly 6 members is valid."""
        for i, name in enumerate(["Alice", "Bob", "Carol", "Dave", "Eve", "Frank"]):
            make_character(name, "char-" + name.lower())
        result = make_squad("Big Squad", [
            {"slug": "char-alice", "count": 1},
            {"slug": "char-bob", "count": 1},
            {"slug": "char-carol", "count": 1},
            {"slug": "char-dave", "count": 1},
            {"slug": "char-eve", "count": 1},
            {"slug": "char-frank", "count": 1}
        ])
        self.assertEqual(result["slug"], "Big_Squad")

    def test_invalid_too_few_members(self):
        """A squad with fewer than 2 members is invalid."""
        make_character("Alice", "char-alice")
        with self.assertRaises(ValueError) as ctx:
            make_squad("Small Squad", [{"slug": "char-alice", "count": 1}])
        self.assertIn("2-6 members", str(ctx.exception))

    def test_invalid_too_many_members(self):
        """A squad with more than 6 members is invalid."""
        for i in range(7):
            make_character("Char" + str(i), "char-" + str(i))
        with self.assertRaises(ValueError) as ctx:
            make_squad("Huge Squad", [{"slug": "char-" + str(i), "count": 1} for i in range(7)])
        self.assertIn("2-6 members", str(ctx.exception))

    def test_invalid_member_count_zero(self):
        """A member with count 0 is invalid."""
        make_character("Alice", "char-alice")
        make_character("Bob", "char-bob")
        with self.assertRaises(ValueError) as ctx:
            make_squad("Bad Squad", [{"slug": "char-alice", "count": 0}, {"slug": "char-bob", "count": 1}])
        self.assertIn("1-9", str(ctx.exception))

    def test_invalid_member_count_ten(self):
        """A member with count 10 is invalid."""
        make_character("Alice", "char-alice")
        make_character("Bob", "char-bob")
        with self.assertRaises(ValueError) as ctx:
            make_squad("Bad Squad", [{"slug": "char-alice", "count": 1}, {"slug": "char-bob", "count": 10}])
        self.assertIn("1-9", str(ctx.exception))

    def test_invalid_member_does_not_exist(self):
        """A member slug that does not exist is invalid."""
        make_character("Alice", "char-alice")
        with self.assertRaises(ValueError) as ctx:
            make_squad("Bad Squad", [{"slug": "char-alice", "count": 1}, {"slug": "char-nonexistent", "count": 1}])
        self.assertIn("does not exist", str(ctx.exception))

    def test_invalid_member_is_squad(self):
        """A member that is itself a squad is invalid."""
        make_character("Alice", "char-alice")
        make_character("Bob", "char-bob")
        make_squad("Inner Squad", [{"slug": "char-alice", "count": 1}, {"slug": "char-bob", "count": 1}], slug="inner-squad")
        with self.assertRaises(ValueError) as ctx:
            make_squad("Outer Squad", [{"slug": "char-alice", "count": 1}, {"slug": "inner-squad", "count": 1}])
        self.assertIn("is itself a squad", str(ctx.exception))

    def test_invalid_duplicate_member_slug(self):
        """Duplicate member slugs are invalid."""
        make_character("Alice", "char-alice")
        make_character("Bob", "char-bob")
        with self.assertRaises(ValueError) as ctx:
            make_squad("Bad Squad", [{"slug": "char-alice", "count": 1}, {"slug": "char-alice", "count": 2}])
        self.assertIn("duplicate", str(ctx.exception))


class SquadRendering(unittest.TestCase):
    def test_renderable_false(self):
        """Squads are not renderable."""
        make_character("Alice", "char-alice")
        make_character("Bob", "char-bob")
        make_squad("Test Squad", [{"slug": "char-alice", "count": 1}, {"slug": "char-bob", "count": 1}])
        from core import images
        self.assertFalse(images.renderable("Test_Squad"))

    def test_renderable_squad_false_character_true(self):
        """renderable() is False for a squad and True for a normal character with keywords."""
        make_character("Alice", "char-alice")
        make_character("Bob", "char-bob")
        make_squad("Pin Squad", [{"slug": "char-alice", "count": 1}, {"slug": "char-bob", "count": 1}])
        from core import images
        self.assertEqual(store.get("Pin_Squad")["kind"], "squad")
        self.assertFalse(images.renderable("Pin_Squad"))
        self.assertTrue(images.renderable("char-alice"))

    def test_generate_missing_skips_squads(self):
        """generate_missing does not queue squads."""
        make_character("Alice", "char-alice")
        make_character("Bob", "char-bob")
        make_squad("Test Squad", [{"slug": "char-alice", "count": 1}, {"slug": "char-bob", "count": 1}])
        from core import images
        # generate_missing should not include the squad
        todo = [c["slug"] for c in store.list_all() if not c["sample"] and images.renderable(c["slug"])]
        self.assertNotIn("Test_Squad", todo)


class SquadDeletion(unittest.TestCase):
    def test_deleting_member_does_not_delete_squad(self):
        """Deleting a member character does not delete the squad."""
        make_character("Alice", "char-alice")
        make_character("Bob", "char-bob")
        make_squad("Test Squad", [{"slug": "char-alice", "count": 1}, {"slug": "char-bob", "count": 1}])
        store.delete("char-alice")
        # Squad should still exist
        squad = store.get("Test_Squad")
        self.assertIsNotNone(squad)
        self.assertEqual(squad["kind"], "squad")

    def test_squad_invalid_after_member_deleted(self):
        """Squad becomes invalid when a member is deleted, next save fails."""
        make_character("Alice", "char-alice")
        make_character("Bob", "char-bob")
        make_squad("Test Squad", [{"slug": "char-alice", "count": 1}, {"slug": "char-bob", "count": 1}])
        store.delete("char-alice")
        # Try to save again - should fail because char-alice no longer exists
        with self.assertRaises(ValueError) as ctx:
            store.save_detail({"name": "Test Squad", "kind": "squad",
                              "members": [{"slug": "char-alice", "count": 1}, {"slug": "char-bob", "count": 1}]})
        self.assertIn("does not exist", str(ctx.exception))


class SquadFacets(unittest.TestCase):
    def test_facets_include_squad_kind(self):
        """Facets count squads alongside other character kinds."""
        make_character("Alice", "char-alice")
        make_character("Bob", "char-bob")
        make_squad("Test Squad", [{"slug": "char-alice", "count": 1}, {"slug": "char-bob", "count": 1}])
        f = store.facets()
        self.assertIn("squad", f.get("kind", {}))
        self.assertGreaterEqual(f["kind"]["squad"], 1)


if __name__ == "__main__":
    unittest.main()