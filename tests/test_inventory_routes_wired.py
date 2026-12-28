"""The real CharacterForge app serves POST /api/inventory-cards, and no other route changed.

Run from the repo root: .venv/bin/python -m unittest tests.test_inventory_routes_wired -v
No requests are made; the test only reads the app's URL map."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import app as server_app  # noqa: E402

NEW_RULE = "/api/inventory-cards"

# Rule -> methods (HEAD and OPTIONS left out), recorded from the app before inventory_routes was wired in.
BASELINE = {
    "/": {"GET"},
    "/<path:path>": {"GET"},
    "/api/characters": {"GET", "POST"},
    "/api/characters/<slug>": {"DELETE", "GET"},
    "/api/characters/<slug>/death": {"POST"},
    "/api/characters/<slug>/death/<int:n>/account": {"POST"},
    "/api/characters/<slug>/death/<int:n>/reverse": {"POST"},
    "/api/characters/<slug>/history": {"GET", "POST"},
    "/api/characters/<slug>/history/compact": {"POST"},
    "/api/characters/<slug>/image": {"DELETE", "GET", "PUT"},
    "/api/characters/<slug>/image/generate": {"POST"},
    "/api/characters/<slug>/images": {"GET", "POST"},
    "/api/characters/<slug>/images/<image_id>": {"DELETE", "PATCH"},
    "/api/characters/<slug>/images/<image_id>/file": {"GET"},
    "/api/characters/<slug>/images/<image_id>/send-to-promptforge": {"POST"},
    "/api/characters/<slug>/images/order": {"PUT"},
    "/api/characters/<slug>/sheet": {"GET", "PUT"},
    "/api/characters/<slug>/slots/<role>/send-to-promptforge": {"POST"},
    "/api/config": {"GET"},
    "/api/drafts": {"GET"},
    "/api/drafts/<slug>": {"GET"},
    "/api/drafts/<slug>/<action>": {"POST"},
    "/api/facets": {"GET"},
    "/api/forms": {"GET"},
    "/api/forms/<fid>": {"PUT"},
    "/api/groups/<slug>/image/random": {"GET"},
    "/api/groups/<slug>/members": {"GET"},
    "/api/health": {"GET"},
    "/api/image-jobs/<jid>": {"GET"},
    "/api/images/generate-missing": {"POST"},
    "/api/images/purge-trash": {"POST"},
    "/api/import": {"POST"},
    "/api/interview/job/<jid>": {"GET"},
    "/api/interview/section": {"POST"},
    "/api/interview/text": {"POST"},
    "/api/link-target": {"GET"},
    "/api/questions": {"GET"},
    "/api/regen": {"POST"},
    "/api/regen/<rid>": {"GET"},
    "/api/render-profiles": {"GET"},
    "/api/resolve": {"GET"},
    "/api/rulesets": {"GET"},
    "/api/rulesets/<rid>": {"GET"},
    "/api/squads/<slug>": {"GET"},
    "/api/trash": {"GET"},
    "/api/trash/<slug>/<name>/restore": {"POST"},
    "/sheet/<slug>": {"GET"},
}


class InventoryRoutesWiredTest(unittest.TestCase):
    def rules(self):
        out = {}
        for rule in server_app.app.url_map.iter_rules():
            out.setdefault(rule.rule, set()).update(rule.methods - {"HEAD", "OPTIONS"})
        return out

    def test_inventory_cards_accepts_post(self):
        rules = self.rules()
        self.assertIn(NEW_RULE, rules)
        self.assertIn("POST", rules[NEW_RULE])

    def test_other_routes_match_baseline(self):
        rules = self.rules()
        rules.pop(NEW_RULE, None)
        self.assertEqual(rules, BASELINE)


if __name__ == "__main__":
    unittest.main()
