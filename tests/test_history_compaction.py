"""History compaction, conversion and captivity events (FF-3/3d). Run from the repo root: python3 -m unittest tests.test_history_compaction -v
Synthetic data only; every test points store.USER_DIR and store.SAMPLE_DIR at its own temp folders.
Route tests need Flask and are skipped when it is not installed; the core compaction tests do not."""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import death, history, jobs, store  # noqa: E402
try:
    import app as server_app  # noqa: E402  (needs flask)
    HAS_FLASK = True
except ModuleNotFoundError:
    server_app = None
    HAS_FLASK = False

BODY = "# Mira\n\nA test courier.\n\n## Keywords\n\n1girl, courier\n\n## Backstory\n\nSynthetic.\n"
ARCHIVE = "archive/Mira.raw.history.jsonl"
NEED_FLASK = unittest.skipUnless(HAS_FLASK, "flask not installed; route test skipped")


def _env(event_id, type_, payload):
    return {"event_id": event_id, "sim_date": "1204-01-01", "type": type_, "payload": payload,
            "version": history.ENVELOPE_VERSION}


def _death_payload():
    return {"sim_date": "1204-05-09", "age": 41, "cause": "fever", "place": "Ashford",
            "present": ["tomas"], "account": None}


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cf-compact-")
        self.samples = tempfile.mkdtemp(prefix="cf-compact-samples-")
        jobs_tmp = tempfile.mkdtemp(prefix="cf-compact-jobs-")
        saved_jobs = (jobs.DEATH_REQ_DIR, jobs.DEATH_DONE_DIR)
        jobs.DEATH_REQ_DIR = os.path.join(jobs_tmp, "requests")
        jobs.DEATH_DONE_DIR = os.path.join(jobs_tmp, "done")
        saved = (store.USER_DIR, store.SAMPLE_DIR)
        store.USER_DIR, store.SAMPLE_DIR = self.tmp, self.samples

        def restore():
            store.USER_DIR, store.SAMPLE_DIR = saved
            jobs.DEATH_REQ_DIR, jobs.DEATH_DONE_DIR = saved_jobs
            shutil.rmtree(self.tmp, ignore_errors=True)
            shutil.rmtree(self.samples, ignore_errors=True)
            shutil.rmtree(jobs_tmp, ignore_errors=True)
        self.addCleanup(restore)
        with open(os.path.join(self.tmp, "Mira.md"), "w", encoding="utf-8") as fh:
            fh.write("---\n{\"name\": \"Mira\"}\n---\n" + BODY)
        self.client = server_app.app.test_client() if HAS_FLASK else None

    def _raw(self):
        with open(history.history_path("Mira"), "rb") as fh:
            return fh.read()


class CompactionTest(_Base):
    @NEED_FLASK
    def test_compacted_event_keeps_archive_link_and_get_returns_it(self):
        history.append_event("Mira", _env("c1", history.CONVERTED, {"from": "human", "to": "elf"}))
        rec = history.compact_history("Mira", ARCHIVE, "1204-06-01")
        self.assertEqual(rec["type"], history.COMPACTED)
        self.assertEqual(rec["payload"]["archive_link"], ARCHIVE)
        resp = self.client.get("/api/characters/Mira/history")
        self.assertEqual(resp.status_code, 200)
        compacted = [e for e in resp.get_json()["events"] if e["type"] == history.COMPACTED]
        self.assertEqual(len(compacted), 1)
        self.assertEqual(compacted[0]["payload"]["archive_link"], ARCHIVE)

    def test_compacted_record_stores_archive_link(self):
        history.append_event("Mira", _env("c1", history.CONVERTED, {"from": "human", "to": "elf"}))
        rec = history.compact_history("Mira", ARCHIVE, "1204-06-01")
        self.assertEqual(rec["type"], history.COMPACTED)
        self.assertEqual(rec["sim_date"], "1204-06-01")
        self.assertEqual(rec["payload"]["archive_link"], ARCHIVE)

    def test_conversion_and_captivity_survive_into_summary_in_order(self):
        history.append_event("Mira", _env("c1", history.CONVERTED, {"from": "human", "to": "elf"}))
        death.record_death("Mira", _death_payload())
        history.append_event("Mira", _env("k1", history.CAPTURED, {"by": "raiders"}))
        history.append_event("Mira", _env("r1", history.RELEASED, {"by": "ransom"}))
        history.append_event("Mira", _env("x1", "sighting", {"note": "not a life event"}))
        rec = history.compact_history("Mira", ARCHIVE)
        summary = rec["payload"]["life_summary"]
        self.assertEqual([s["type"] for s in summary],
                         [history.CONVERTED, death.DEATH_TYPE, history.CAPTURED, history.RELEASED])
        self.assertEqual(summary[0]["event_id"], "c1")
        self.assertEqual(summary[2]["payload"], {"by": "raiders"})
        self.assertEqual(rec["payload"]["kept_count"], 4)

    def test_no_line_rewritten_or_truncated(self):
        history.append_event("Mira", _env("c1", history.CONVERTED, {"to": "elf"}))
        history.append_event("Mira", _env("k1", history.CAPTURED, {"by": "raiders"}))
        before = self._raw()
        history.compact_history("Mira", ARCHIVE)
        after = self._raw()
        self.assertTrue(after.startswith(before))
        new_lines = after[len(before):].decode("utf-8").splitlines()
        self.assertEqual(len(new_lines), 1)
        self.assertEqual(json.loads(new_lines[0])["type"], history.COMPACTED)
        self.assertEqual(history.read_events("Mira")[1], [])

    def test_unreadable_line_refuses_compaction_and_leaves_file_identical(self):
        history.append_event("Mira", _env("c1", history.CONVERTED, {"to": "elf"}))
        with open(history.history_path("Mira"), "a", encoding="utf-8") as fh:
            fh.write("{not json\n")
        before = self._raw()
        with self.assertRaises(history.UnreadableHistory):
            history.compact_history("Mira", ARCHIVE)
        self.assertEqual(self._raw(), before)

    def test_blank_archive_link_rejected_and_nothing_written(self):
        history.append_event("Mira", _env("c1", history.CONVERTED, {"to": "elf"}))
        before = self._raw()
        with self.assertRaises(ValueError):
            history.compact_history("Mira", "   ")
        self.assertEqual(self._raw(), before)

    @NEED_FLASK
    def test_compact_route_writes_record(self):
        history.append_event("Mira", _env("c1", history.CONVERTED, {"to": "elf"}))
        resp = self.client.post("/api/characters/Mira/history/compact", json={"archive_link": ARCHIVE})
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(self.client.post("/api/characters/Mira/history/compact",
                                          json={"archive_link": ""}).status_code, 400)

    @NEED_FLASK
    def test_raw_compacted_post_refused_on_generic_route(self):
        resp = self.client.post("/api/characters/Mira/history",
                                json=_env("z1", history.COMPACTED, {"archive_link": ARCHIVE, "life_summary": []}))
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(history.read_events("Mira")[0], [])


class CompactionGapTest(_Base):
    def test_repeated_captured_events_are_both_kept(self):
        history.append_event("Mira", _env("k1", history.CAPTURED, {"by": "raiders"}))
        history.append_event("Mira", _env("k2", history.CAPTURED, {"by": "bandits"}))
        rec = history.compact_history("Mira", ARCHIVE)
        summary = rec["payload"]["life_summary"]
        self.assertEqual([s["event_id"] for s in summary], ["k1", "k2"])
        self.assertEqual([s["type"] for s in summary], [history.CAPTURED, history.CAPTURED])
        self.assertEqual(rec["payload"]["kept_count"], 2)

    def test_dismissed_sighting_stays_raw_and_is_excluded_from_summary(self):
        sighting = _env("s1", "sighting", {"note": "far north"})
        history.append_event("Mira", sighting)
        history.append_event("Mira", _env("c1", history.CONVERTED, {"to": "elf"}))
        sighting_line = (json.dumps(sighting, ensure_ascii=False) + "\n").encode("utf-8")
        before = self._raw()
        self.assertIn(sighting_line, before)
        rec = history.compact_history("Mira", ARCHIVE)
        after = self._raw()
        self.assertTrue(after.startswith(before))
        self.assertIn(sighting_line, after)
        ids = [s["event_id"] for s in rec["payload"]["life_summary"]]
        self.assertNotIn("s1", ids)
        self.assertEqual(ids, ["c1"])


if __name__ == "__main__":
    unittest.main()
