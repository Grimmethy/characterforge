"""Body state derivation and route (FF-10/10a). Run from the repo root: python3 -m unittest tests.test_bodystate -v
Synthetic data only; every test points store.USER_DIR at its own temp folder."""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import bodystate, history, store  # noqa: E402


def _env(event_id, etype, sim_date="1204-03-02", payload=None):
    return {"event_id": event_id, "sim_date": sim_date, "type": etype,
            "payload": payload or {}, "version": 1}


def _base_events():
    return [
        _env("e0", history.BODY_PART_ADDED, payload={"part": "head", "form": "human", "source": "MechanicsForge"}),
        _env("e1", history.BODY_PART_ADDED, payload={"part": "torso", "form": "human", "source": "MechanicsForge"}),
        _env("e2", history.BODY_PART_ADDED, payload={"part": "left_arm", "form": "human", "source": "MechanicsForge"}),
    ]


class BodystateDeriveTest(unittest.TestCase):
    def test_derive_after_injure(self):
        events = _base_events() + [
            _env("e3", history.INJURED, payload={"part": "head", "injury": "concussion", "severity": 2}),
        ]
        state = bodystate.derive_body_state(events)
        self.assertEqual(state["parts"], ["head", "torso", "left_arm"])
        self.assertIn("head", state["injuries"])
        self.assertEqual(state["injuries"]["head"]["injury"], "concussion")
        self.assertEqual(state["injuries"]["head"]["severity"], 2)
        self.assertEqual(state["injuries"]["head"]["sim_date"], "1204-03-02")
        self.assertEqual(state["replacements"], [])

    def test_derive_after_heal(self):
        events = _base_events() + [
            _env("e3", history.INJURED, payload={"part": "head", "injury": "concussion", "severity": 2}),
            _env("e4", history.HEALED, payload={"part": "head"}),
        ]
        state = bodystate.derive_body_state(events)
        self.assertEqual(state["parts"], ["head", "torso", "left_arm"])
        self.assertEqual(state["injuries"], {})
        self.assertEqual(state["replacements"], [])

    def test_derive_after_replace(self):
        events = _base_events() + [
            _env("e3", history.PART_REPLACED, payload={"old_part": "left_arm", "new_part": "left_arm_v2", "form": "human"}),
        ]
        state = bodystate.derive_body_state(events)
        self.assertEqual(state["parts"], ["head", "torso", "left_arm"])
        self.assertEqual(state["injuries"], {})
        self.assertEqual(len(state["replacements"]), 1)
        self.assertEqual(state["replacements"][0]["old_part"], "left_arm")
        self.assertEqual(state["replacements"][0]["new_part"], "left_arm_v2")
        self.assertEqual(state["replacements"][0]["form"], "human")

    def test_log_lines_never_rewritten(self):
        events = _base_events() + [
            _env("e3", history.INJURED, payload={"part": "head", "injury": "concussion", "severity": 2}),
        ]
        frozen = [json.dumps(e, sort_keys=True) for e in events]
        bodystate.derive_body_state(events)
        self.assertEqual([json.dumps(e, sort_keys=True) for e in events], frozen)

    def test_heal_without_prior_injury_is_noop(self):
        events = _base_events() + [
            _env("e3", history.HEALED, payload={"part": "head"}),
        ]
        state = bodystate.derive_body_state(events)
        self.assertEqual(state["injuries"], {})

    def test_duplicate_part_added_is_deduped(self):
        events = _base_events() + [
            _env("e3", history.BODY_PART_ADDED, payload={"part": "head", "form": "human", "source": "MechanicsForge"}),
        ]
        state = bodystate.derive_body_state(events)
        self.assertEqual(state["parts"], ["head", "torso", "left_arm"])

    def test_injured_overwrites_previous_injury_on_same_part(self):
        events = _base_events() + [
            _env("e3", history.INJURED, payload={"part": "head", "injury": "bruise", "severity": 1}),
            _env("e4", history.INJURED, payload={"part": "head", "injury": "concussion", "severity": 2}),
        ]
        state = bodystate.derive_body_state(events)
        self.assertEqual(state["injuries"]["head"]["injury"], "concussion")
        self.assertEqual(state["injuries"]["head"]["severity"], 2)


class BodystateRouteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cf-bodystate-")
        saved = store.USER_DIR
        store.USER_DIR = self.tmp

        def restore():
            store.USER_DIR = saved
            shutil.rmtree(self.tmp, ignore_errors=True)
        self.addCleanup(restore)

        import app as server_app
        self.client = server_app.app.test_client()

        self.hist = os.path.join(self.tmp, "testy.history.jsonl")
        events = _base_events() + [
            _env("e3", history.INJURED, payload={"part": "head", "injury": "bruise", "severity": 1}),
        ]
        with open(self.hist, "w", encoding="utf-8") as fh:
            for ev in events:
                fh.write(json.dumps(ev) + "\n")

    def test_body_state_route_returns_parts_injuries_replacements(self):
        r = self.client.get("/api/characters/testy/body-state")
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assertIn("parts", data)
        self.assertIn("injuries", data)
        self.assertIn("replacements", data)
        self.assertEqual(data["parts"], ["head", "torso", "left_arm"])
        self.assertIn("head", data["injuries"])
        self.assertEqual(data["injuries"]["head"]["injury"], "bruise")

    def test_body_state_route_404_for_unknown_slug(self):
        r = self.client.get("/api/characters/nobody/body-state")
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assertEqual(data["parts"], [])
        self.assertEqual(data["injuries"], {})
        self.assertEqual(data["replacements"], [])


class BodystatePartListTest(unittest.TestCase):
    def test_part_list_for_known_form(self):
        parts = bodystate._part_list_for_form("human")
        self.assertIsInstance(parts, list)
        self.assertIn("head", parts)
        self.assertIn("torso", parts)

    def test_part_list_for_unknown_form(self):
        parts = bodystate._part_list_for_form("unicorn")
        self.assertEqual(parts, [])


if __name__ == "__main__":
    unittest.main()
