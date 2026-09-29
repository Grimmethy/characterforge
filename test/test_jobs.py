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


if __name__ == "__main__":
    unittest.main()
