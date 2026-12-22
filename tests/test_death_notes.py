"""Death notes as history-log events (FF-3/3b). Run from the repo root: python3 -m unittest tests.test_death_notes -v
Synthetic data only; every test points store.USER_DIR and store.SAMPLE_DIR at its own temp folders."""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import death, history, jobs, store  # noqa: E402
from core import sheet_page  # noqa: E402

BODY = "# Mira\n\nA test courier.\n\n## Keywords\n\n1girl, courier\n\n## Backstory\n\nSynthetic.\n"


def _payload(**over):
    p = {"sim_date": "1204-05-09", "age": 41, "cause": "fever", "place": "Ashford",
         "present": ["tomas"], "account": None}
    p.update(over)
    return p


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cf-death-")
        self.samples = tempfile.mkdtemp(prefix="cf-death-samples-")
        jobs_tmp = tempfile.mkdtemp(prefix="cf-death-jobs-")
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

    def _lines(self):
        with open(history.history_path("Mira"), encoding="utf-8") as fh:
            return fh.read().splitlines()


class DeathCoreTest(_Base):
    def test_death_recorded_with_account_null(self):
        env = death.record_death("Mira", _payload())
        events, unreadable = history.read_events("Mira")
        self.assertEqual(unreadable, [])
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["type"], "death")
        self.assertIsNone(events[0]["payload"]["account"])
        self.assertEqual(events[0]["event_id"], env["event_id"])

    def test_death_with_account_rejected_and_nothing_written(self):
        with self.assertRaises(death.InvalidDeath):
            death.record_death("Mira", _payload(account="story"))
        self.assertEqual(history.read_events("Mira")[0], [])

    def test_reversal_appended_and_original_death_unchanged(self):
        death.record_death("Mira", _payload())
        before = self._lines()[0]
        rev = death.reverse_death("Mira", 1, "1204-06-01", "by decree")
        after = self._lines()
        self.assertEqual(len(after), 2)
        self.assertEqual(after[0], before)  # byte-identical original death line
        self.assertEqual(rev["type"], death.REVERSAL_TYPE)
        self.assertEqual(rev["payload"]["by"], "God")
        self.assertEqual(rev["payload"]["death_event_id"], json.loads(before)["event_id"])

    def test_double_reversal_refused_and_nothing_written(self):
        death.record_death("Mira", _payload())
        death.reverse_death("Mira", 1, "1204-06-01")
        before = self._lines()
        with self.assertRaises(death.AlreadyReversed):
            death.reverse_death("Mira", 1, "1204-06-02")
        self.assertEqual(self._lines(), before)

    def test_unknown_death_index_refused(self):
        death.record_death("Mira", _payload())
        with self.assertRaises(death.DeathNotFound):
            death.reverse_death("Mira", 2, "1204-06-01")
        with self.assertRaises(death.DeathNotFound):
            death.reverse_death("Mira", 0, "1204-06-01")

    def test_generic_history_post_cannot_write_death_types(self):
        # the core guard is in app.py; here we check the envelope itself is accepted by history but deaths
        # must come through record_death for the validated payload shape.
        with self.assertRaises(death.InvalidDeath):
            death.record_death("Mira", {"sim_date": "x"})


class DeathSectionTest(_Base):
    def test_section_renders_death_and_reversal(self):
        death.record_death("Mira", _payload())
        death.reverse_death("Mira", 1, "1204-06-01")
        html = sheet_page._death_html("Mira")
        self.assertIn("<h2>Death notes</h2>", html)
        self.assertIn("reversed by God on 1204-06-01", html)
        self.assertIn("fever", html)

    def test_section_regenerated_on_every_save(self):
        death.record_death("Mira", _payload())
        t1, _, _ = store._merge(open(os.path.join(self.tmp, "Mira.md"), encoding="utf-8").read(),
                                {"name": "Mira", "answers": {"hook": "A test courier."}}, "Mira")
        self.assertIn("## Death notes", t1)
        self.assertEqual(t1.count("## Death notes"), 1)
        death.reverse_death("Mira", 1, "1204-06-01")
        t2, _, _ = store._merge(t1, {"name": "Mira", "answers": {"hook": "A test courier."}}, "Mira")
        self.assertEqual(t2.count("## Death notes"), 1)
        self.assertIn("reversed by God on 1204-06-01", t2)


try:
    import flask  # noqa: F401
    HAVE_FLASK = True
except ImportError:
    HAVE_FLASK = False


@unittest.skipUnless(HAVE_FLASK, "flask not importable")
class DeathRouteTest(_Base):
    def setUp(self):
        super().setUp()
        from app import app as flask_app
        self.client = flask_app.test_client()

    def test_death_post_201_and_reversal_201_then_409(self):
        r = self.client.post("/api/characters/Mira/death", json=_payload())
        self.assertEqual(r.status_code, 201)
        r1 = self.client.post("/api/characters/Mira/death/1/reverse", json={"sim_date": "1204-06-01"})
        self.assertEqual(r1.status_code, 201)
        n = len(self._lines())
        r2 = self.client.post("/api/characters/Mira/death/1/reverse", json={"sim_date": "1204-06-02"})
        self.assertEqual(r2.status_code, 409)
        self.assertEqual(len(self._lines()), n)

    def test_unknown_index_404(self):
        self.client.post("/api/characters/Mira/death", json=_payload())
        r = self.client.post("/api/characters/Mira/death/9/reverse", json={"sim_date": "1204-06-01"})
        self.assertEqual(r.status_code, 404)

    def test_generic_post_rejects_death_type(self):
        r = self.client.post("/api/characters/Mira/history",
                             json={"event_id": "d1", "sim_date": "x", "type": "death", "payload": {}, "version": 1})
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
