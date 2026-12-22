"""Tests for the death-account request writer and finisher in core/jobs.py.

Run from server/ (python3 -m unittest core.test_jobs_death_account) or from the repo root
(python3 -m unittest server.core.test_jobs_death_account). Both work.
"""

import atexit
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

# Make the `core` package importable whatever the working directory is (server/ is its parent).
_SERVER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SERVER_DIR not in sys.path:
    sys.path.insert(0, _SERVER_DIR)

# jobs.py reads CHARACTERFORGE_JOBS_DIR at import time; point it at a throwaway directory so
# importing this module never touches the live jobs queue.
_IMPORT_JOBS_DIR = tempfile.mkdtemp()
atexit.register(shutil.rmtree, _IMPORT_JOBS_DIR, True)
os.environ["CHARACTERFORGE_JOBS_DIR"] = _IMPORT_JOBS_DIR

from core import jobs  # noqa: E402


class DeathAccountJobTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        death = os.path.join(self.tmp, "death_account")
        # The DEATH_* paths are computed from JOBS_DIR at import time, so each must be patched too.
        overrides = (
            ("JOBS_DIR", self.tmp),
            ("DEATH_DIR", death),
            ("DEATH_REQ_DIR", os.path.join(death, "requests")),
            ("DEATH_DONE_DIR", os.path.join(death, "done")),
        )
        for name, value in overrides:
            patcher = mock.patch.object(jobs, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _req(self, did):
        return os.path.join(self.tmp, "death_account", "requests", did + ".json")

    def _done(self, did):
        return os.path.join(self.tmp, "death_account", "done", did + ".json")

    def test_submit_writes_under_death_account_requests(self):
        rec = jobs.submit_death_account("mira-vance", "evt-001")
        self.assertEqual(rec["death_event_id"], "evt-001")
        self.assertTrue(os.path.isfile(self._req("evt-001")))

    def test_submit_does_not_write_under_jobs_requests(self):
        jobs.submit_death_account("mira-vance", "evt-002")
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "requests")))

    def test_submit_record_has_expected_keys(self):
        returned = jobs.submit_death_account("mira-vance", "evt-003")
        with open(self._req("evt-003"), encoding="utf-8") as fh:
            rec = json.load(fh)
        self.assertEqual(set(rec), {"id", "slug", "death_event_id", "created"})
        self.assertTrue(rec["id"])
        self.assertEqual(rec["slug"], "mira-vance")
        self.assertEqual(rec["death_event_id"], "evt-003")
        self.assertEqual(rec, returned)

    def test_submit_leaves_no_tmp_file(self):
        jobs.submit_death_account("mira-vance", "evt-004")
        self.assertFalse(os.path.exists(self._req("evt-004") + ".tmp"))

    def test_invalid_id_raises_and_writes_nothing(self):
        for bad in ("../escape", "evt/001", "", "evt 1", None, 7):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    jobs.submit_death_account("mira-vance", bad)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "death_account")))

    def test_finish_moves_request_to_done(self):
        jobs.submit_death_account("mira-vance", "evt-005")
        jobs.finish_death_account("evt-005")
        self.assertTrue(os.path.isfile(self._done("evt-005")))
        self.assertFalse(os.path.exists(self._req("evt-005")))

    def test_finish_missing_request_raises_and_creates_nothing(self):
        with self.assertRaises(FileNotFoundError):
            jobs.finish_death_account("evt-missing")
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "death_account", "done")))

    def test_finish_invalid_id_raises_value_error(self):
        with self.assertRaises(ValueError):
            jobs.finish_death_account("../escape")


if __name__ == "__main__":
    unittest.main()
