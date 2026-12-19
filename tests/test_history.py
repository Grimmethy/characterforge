"""Append-only history.jsonl envelope API (FF-3/3a). Run from the repo root: python3 -m unittest tests.test_history -v
Synthetic data only; every test points store.USER_DIR and store.SAMPLE_DIR at its own temp folders."""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import history, store  # noqa: E402

BODY = "# Mira\n\nA test courier.\n\n## Keywords\n\n1girl, courier\n\n## Backstory\n\nSynthetic.\n"


def _char_text():
    front = {"name": "Mira", "answers": {"name": "Mira", "hook": "A test courier."}, "weight": 1.0,
             "default_outfit": None, "negative_add": "", "autofill": False}
    return "---\n" + json.dumps(front, indent=2) + "\n---\n" + BODY


def _env(event_id="e1", **over):
    e = {"event_id": event_id, "sim_date": "1204-03-02", "type": "birth", "payload": {"note": "x"}, "version": 1}
    e.update(over)
    return e


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cf-history-")
        self.samples = tempfile.mkdtemp(prefix="cf-samples-")
        saved = (store.USER_DIR, store.SAMPLE_DIR)
        store.USER_DIR, store.SAMPLE_DIR = self.tmp, self.samples

        def restore():
            store.USER_DIR, store.SAMPLE_DIR = saved
            shutil.rmtree(self.tmp, ignore_errors=True)
            shutil.rmtree(self.samples, ignore_errors=True)
        self.addCleanup(restore)
        with open(os.path.join(self.tmp, "Mira.md"), "w", encoding="utf-8") as fh:
            fh.write(_char_text())
        self.hist = os.path.join(self.tmp, "Mira.history.jsonl")

    def raw(self):
        if not os.path.exists(self.hist):
            return None
        with open(self.hist, "rb") as fh:
            return fh.read()


class HistoryApiTest(_Base):
    def test_append_writes_one_line_and_reads_back(self):
        history.append_event("Mira", _env("e1"))
        lines = self.raw().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0]), _env("e1"))
        events, unreadable = history.read_events("Mira")
        self.assertEqual(events, [_env("e1")])
        self.assertEqual(unreadable, [])

    def test_idempotent_retry_is_rejected_and_file_unchanged(self):
        history.append_event("Mira", _env("e1"))
        before = self.raw()
        with self.assertRaises(history.DuplicateEvent):
            history.append_event("Mira", _env("e1", payload={"note": "different"}))
        self.assertEqual(self.raw(), before)

    def test_malformed_envelopes_rejected_and_nothing_written(self):
        history.append_event("Mira", _env("e0"))
        before = self.raw()
        bad = [
            {k: v for k, v in _env("e2").items() if k != "event_id"},
            {k: v for k, v in _env("e2").items() if k != "payload"},
            _env("e2", owner="x"),
            _env(""),
            _env("e2", type="  "),
            _env("e2", sim_date=5),
            _env("e2", version=2),
            _env("e2", version=True),
            _env("e2", version="1"),
            ["not", "an", "object"],
            None,
        ]
        for case in bad:
            with self.subTest(case=case):
                with self.assertRaises(history.InvalidEnvelope):
                    history.append_event("Mira", case)
                self.assertEqual(self.raw(), before)

    def test_payload_passes_through_untouched(self):
        odd = {"a": [1, {"b": None}], "z": 1.5, "nested": {"keep": "exactly"}}
        history.append_event("Mira", _env("e1", payload=odd))
        events, _ = history.read_events("Mira")
        self.assertEqual(events[0]["payload"], odd)

    def test_file_is_never_truncated(self):
        history.append_event("Mira", _env("e1"))
        history.append_event("Mira", _env("e2"))
        before = self.raw()
        history.append_event("Mira", _env("e3"))
        self.assertTrue(self.raw().startswith(before))
        self.assertEqual(len(history.read_events("Mira")[0]), 3)

    def test_protected_changed_is_logged(self):
        history.record_protected_change("Mira", True, False)
        events, _ = history.read_events("Mira")
        self.assertEqual(events[-1]["type"], "protected_changed")
        self.assertEqual(events[-1]["payload"], {"old": True, "new": False})

    def test_partial_last_line_is_reported_not_merged(self):
        with open(self.hist, "w", encoding="utf-8") as fh:
            fh.write('{"event_id": "bad"')
        events, unreadable = history.read_events("Mira")
        self.assertEqual(events, [])
        self.assertEqual(unreadable, [1])
        history.append_event("Mira", _env("e1"))
        events, unreadable = history.read_events("Mira")
        self.assertEqual([e["event_id"] for e in events], ["e1"])
        self.assertEqual(unreadable, [1])


class HistoryRouteTest(_Base):
    def setUp(self):
        super().setUp()
        import app as server_app  # server/app.py, on sys.path via the insert above
        self.client = server_app.app.test_client()

    def test_post_append_201_then_get_lists_it(self):
        r = self.client.post("/api/characters/Mira/history", json=_env("e1"))
        self.assertEqual(r.status_code, 201)
        g = self.client.get("/api/characters/Mira/history")
        self.assertEqual(g.status_code, 200)
        self.assertEqual([e["event_id"] for e in g.get_json()["events"]], ["e1"])

    def test_post_duplicate_409_leaves_file_identical(self):
        self.client.post("/api/characters/Mira/history", json=_env("e1"))
        before = self.raw()
        r = self.client.post("/api/characters/Mira/history", json=_env("e1"))
        self.assertEqual(r.status_code, 409)
        self.assertEqual(self.raw(), before)

    def test_post_malformed_400_writes_nothing(self):
        r = self.client.post("/api/characters/Mira/history", json=_env("e1", version=9))
        self.assertEqual(r.status_code, 400)
        self.assertIsNone(self.raw())

    def test_unknown_character_is_404(self):
        r = self.client.post("/api/characters/Nobody/history", json=_env("e1"))
        self.assertEqual(r.status_code, 404)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "Nobody.history.jsonl")))


if __name__ == "__main__":
    unittest.main()
