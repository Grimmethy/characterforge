"""FF-9/9a: protected or favourite characters are never compacted. Run from the repo root: python3 -m unittest tests.test_compaction -v
Synthetic data only; every test points store.USER_DIR and store.SAMPLE_DIR at its own temp folders."""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import compaction, history, jobs, store  # noqa: E402
import app as server_app  # noqa: E402

BODY = "# Mira\n\nA test courier.\n\n## Keywords\n\n1girl, courier\n\n## Backstory\n\nSynthetic.\n"


def _env(event_id, type_, payload):
    return {"event_id": event_id, "sim_date": "1204-01-01", "type": type_, "payload": payload,
            "version": history.ENVELOPE_VERSION}


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cf-compaction-")
        self.samples = tempfile.mkdtemp(prefix="cf-compaction-samples-")
        jobs_tmp = tempfile.mkdtemp(prefix="cf-compaction-jobs-")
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
        self.client = server_app.app.test_client()

    def _write_character(self, slug, meta):
        import json
        with open(os.path.join(self.tmp, slug + ".md"), "w", encoding="utf-8") as fh:
            fh.write("---\n" + json.dumps(dict({"name": slug}, **meta)) + "\n---\n" + BODY)

    def _raw(self, slug):
        with open(history.history_path(slug), "rb") as fh:
            return fh.read()

    def _seed_log(self, slug):
        history.append_event(slug, _env("c1", history.CONVERTED, {"from": "human", "to": "elf"}))
        return self._raw(slug)


class IsCompactableTest(unittest.TestCase):
    def test_protected_is_refused(self):
        self.assertFalse(compaction.is_compactable({"protected": True, "favourite": False}))
        self.assertEqual(compaction.refusal_reason({"protected": True}), "protected")

    def test_favourite_is_refused(self):
        self.assertFalse(compaction.is_compactable({"protected": False, "favourite": True}))
        self.assertEqual(compaction.refusal_reason({"protected": False, "favourite": True}), "favourite")

    def test_ordinary_character_is_compactable(self):
        self.assertTrue(compaction.is_compactable({"protected": False, "favourite": False}))
        self.assertTrue(compaction.is_compactable({"protected": False}))


class CompactRouteTest(_Base):
    def test_protected_refused_with_403_and_raw_log_untouched(self):
        self._write_character("Mira", {"protected": True})
        before = self._seed_log("Mira")
        r = self.client.post("/api/characters/Mira/compact", json={"archive_link": "archive/Mira.raw"})
        self.assertEqual(r.status_code, 403)
        self.assertIn("protected", r.get_json()["error"])
        self.assertEqual(self._raw("Mira"), before)

    def test_favourite_refused_with_403_and_raw_log_untouched(self):
        self._write_character("Mira", {"protected": False, "favourite": True})
        before = self._seed_log("Mira")
        r = self.client.post("/api/characters/Mira/compact", json={"archive_link": "archive/Mira.raw"})
        self.assertEqual(r.status_code, 403)
        self.assertIn("favourite", r.get_json()["error"])
        self.assertEqual(self._raw("Mira"), before)

    def test_ordinary_character_compacted_and_raw_log_kept(self):
        self._write_character("Mira", {"protected": False})
        before = self._seed_log("Mira")
        r = self.client.post("/api/characters/Mira/compact", json={"archive_link": "archive/Mira.raw"})
        self.assertEqual(r.status_code, 201)
        events, _ = history.read_events("Mira")
        compacted = [e for e in events if e.get("type") == history.COMPACTED]
        self.assertEqual(len(compacted), 1)
        self.assertEqual(compacted[0]["payload"]["archive_link"], "archive/Mira.raw")
        self.assertIn("life_summary", compacted[0]["payload"])
        self.assertTrue(self._raw("Mira").startswith(before))

    def test_history_compact_route_refuses_protected(self):
        self._write_character("Mira", {"protected": True})
        before = self._seed_log("Mira")
        r = self.client.post("/api/characters/Mira/history/compact", json={"archive_link": "archive/Mira.raw"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self._raw("Mira"), before)


class FavouriteStoreTest(_Base):
    def test_favourite_defaults_false_and_survives_save_and_reload(self):
        store.save_detail({"name": "Fay", "origin": "sim"})
        self.assertFalse(store.get("Fay").get("favourite", False))
        store.save_detail({"slug": "Fay", "name": "Fay", "favourite": True})
        self.assertIs(store.get("Fay")["favourite"], True)
        store.save_detail({"slug": "Fay", "name": "Fay", "role": "scout"})  # partial save keeps it
        self.assertIs(store.get("Fay")["favourite"], True)

    def test_non_bool_favourite_rejected(self):
        with self.assertRaises(ValueError):
            store.save_detail({"name": "Fay", "origin": "sim", "favourite": "yes"})


if __name__ == "__main__":
    unittest.main()
