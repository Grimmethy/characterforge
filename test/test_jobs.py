"""Request/result exchange (python3 -m unittest discover -s test -p 'test_*.py')."""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

TMP = tempfile.mkdtemp(prefix="cf-jobs-")
os.environ["CHARACTERFORGE_JOBS_DIR"] = TMP
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
from core import jobs  # noqa: E402


class JobsTests(unittest.TestCase):
    def setUp(self):
        # each test starts with NO requests/ and NO results/ (results/ only appears with the first result)
        shutil.rmtree(jobs.REQ_DIR, ignore_errors=True)
        shutil.rmtree(jobs.RES_DIR, ignore_errors=True)

    def test_pending_counts_requests_even_before_results_dir_exists(self):
        # regression: results/ is created by the first applied result, so it is absent at first;
        # that used to make pending_count() return 0 with a request sitting in the queue
        self.assertFalse(os.path.exists(jobs.RES_DIR))
        self.assertEqual(jobs.pending_count(), 0)
        jid = jobs.submit_section("a dwarf", "identity", {"name": "Borin"})
        self.assertEqual(jobs.pending_count(), 1)
        self.assertEqual(jobs.status(jid)["status"], "pending")

    def test_oldest_pending_age_and_result_clears_it(self):
        jid = jobs.submit_text("keywords", "Borin", {"species": "dwarf"}, "premium")
        req = os.path.join(jobs.REQ_DIR, jid + ".json")
        old = time.time() - 400
        os.utime(req, (old, old))
        self.assertGreaterEqual(jobs.oldest_pending_seconds(), 399)
        self.assertEqual(json.load(open(req))["priority"], "premium")
        os.makedirs(jobs.RES_DIR, exist_ok=True)
        with open(os.path.join(jobs.RES_DIR, jid + ".json"), "w") as fh:
            json.dump({"id": jid, "status": "done", "text": "x"}, fh)
        self.assertEqual(jobs.status(jid)["status"], "done")
        self.assertNotIn(jid, {f[:-5] for f in os.listdir(jobs.REQ_DIR)} - {f[:-5] for f in os.listdir(jobs.RES_DIR)})

    def test_a_fully_answered_section_files_nothing_and_junk_priority_is_low(self):
        from core import questions
        ids = [q[0] for q in questions.SECTION_BY_ID["identity"]["questions"]]
        self.assertIsNone(jobs.submit_section("s", "identity", {i: "x" for i in ids}))
        jid = jobs.submit_text("backstory", "B", {}, "URGENT")
        self.assertEqual(json.load(open(os.path.join(jobs.REQ_DIR, jid + ".json")))["priority"], "low")


class DeathAccountJobsTest(unittest.TestCase):
    EID = "ab12" * 8

    def setUp(self):
        shutil.rmtree(jobs.REQ_DIR, ignore_errors=True)
        shutil.rmtree(jobs.RES_DIR, ignore_errors=True)
        shutil.rmtree(jobs.DEATH_DIR, ignore_errors=True)

    def test_paths_live_outside_interview_requests(self):
        self.assertEqual(jobs.DEATH_REQ_DIR, os.path.join(jobs.JOBS_DIR, "death_account", "requests"))
        self.assertEqual(jobs.DEATH_DONE_DIR, os.path.join(jobs.JOBS_DIR, "death_account", "done"))

    def test_submit_writes_request_file(self):
        rec = jobs.submit_death_account("slug-a", self.EID)
        path = os.path.join(jobs.DEATH_REQ_DIR, self.EID + ".json")
        with open(path) as fh:
            data = json.load(fh)
        self.assertEqual(set(data), {"id", "slug", "death_event_id", "created"})
        self.assertEqual(data["slug"], "slug-a")
        self.assertEqual(data["death_event_id"], self.EID)
        self.assertEqual(data, rec)
        self.assertEqual(os.listdir(jobs.DEATH_REQ_DIR), [self.EID + ".json"])

    def test_submit_leaves_interview_queue_untouched(self):
        before = jobs.pending_count()
        jobs.submit_death_account("slug-a", self.EID)
        self.assertFalse(os.path.exists(jobs.REQ_DIR) and os.listdir(jobs.REQ_DIR))
        self.assertEqual(jobs.pending_count(), before)

    def test_finish_moves_file_to_done(self):
        jobs.submit_death_account("slug-a", self.EID)
        src = os.path.join(jobs.DEATH_REQ_DIR, self.EID + ".json")
        with open(src) as fh:
            original = json.load(fh)
        dst = jobs.finish_death_account(self.EID)
        self.assertEqual(dst, os.path.join(jobs.DEATH_DONE_DIR, self.EID + ".json"))
        self.assertFalse(os.path.exists(src))
        with open(dst) as fh:
            self.assertEqual(json.load(fh), original)
        self.assertEqual(jobs.finish_death_account(self.EID), dst)

    def test_bad_ids_rejected(self):
        for bad in ("../x", "a/b", "", None):
            with self.assertRaises(ValueError):
                jobs.submit_death_account("slug-a", bad)
            with self.assertRaises(ValueError):
                jobs.finish_death_account(bad)
        self.assertFalse(os.path.exists(jobs.DEATH_DIR))

    def test_finish_unknown_id_raises(self):
        with self.assertRaises(FileNotFoundError):
            jobs.finish_death_account("deadbeef")


if __name__ == "__main__":
    unittest.main()
