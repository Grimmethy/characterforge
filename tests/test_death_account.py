"""Death accounts as separate history events (FF-3, step 2). Run from the repo root:
python3 -m unittest tests.test_death_account -v
Synthetic data only; every test points store and the death-account job folders at its own temp folders."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import death, history, jobs, store  # noqa: E402

PAYLOAD = {'sim_date': '1204-05-09', 'age': 41, 'cause': 'fever', 'place': 'Ashford',
           'present': ['tomas'], 'account': None}


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='cf-acct-')
        self.samples = tempfile.mkdtemp(prefix='cf-acct-samples-')
        self.jobs_tmp = tempfile.mkdtemp(prefix='cf-acct-jobs-')
        saved = (store.USER_DIR, store.SAMPLE_DIR)
        saved_jobs = (jobs.DEATH_REQ_DIR, jobs.DEATH_DONE_DIR)
        store.USER_DIR, store.SAMPLE_DIR = self.tmp, self.samples
        jobs.DEATH_REQ_DIR = os.path.join(self.jobs_tmp, 'requests')
        jobs.DEATH_DONE_DIR = os.path.join(self.jobs_tmp, 'done')

        def restore():
            store.USER_DIR, store.SAMPLE_DIR = saved
            jobs.DEATH_REQ_DIR, jobs.DEATH_DONE_DIR = saved_jobs
            for d in (self.tmp, self.samples, self.jobs_tmp):
                shutil.rmtree(d, ignore_errors=True)
        self.addCleanup(restore)

    def _lines(self):
        with open(history.history_path('Mira'), encoding='utf-8') as fh:
            return fh.read().splitlines()

    def _death(self):
        return death.record_death('Mira', dict(PAYLOAD))['event_id']


class SubmitHookTest(_Base):
    def test_record_death_queues_request(self):
        eid = self._death()
        self.assertTrue(os.path.isfile(os.path.join(jobs.DEATH_REQ_DIR, eid + '.json')))

    def test_submit_failure_is_logged_and_death_kept(self):
        with mock.patch.object(jobs, 'submit_death_account', side_effect=OSError('disk full')):
            with self.assertLogs('core.death', level='ERROR'):
                env = death.record_death('Mira', dict(PAYLOAD))
        self.assertEqual(env['type'], 'death')
        lines = self._lines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])['event_id'], env['event_id'])


class RecordAccountTest(_Base):
    def test_happy_path_appends_one_account_event(self):
        eid = self._death()
        before = self._lines()[0]
        env = death.record_account('Mira', 1, 'A story.')
        lines = self._lines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0], before)
        ev = json.loads(lines[1])
        self.assertEqual(ev['type'], 'death_account')
        self.assertEqual(env['event_id'], ev['event_id'])
        self.assertEqual(set(ev['payload']), {'sim_date', 'death_event_id', 'account'})
        self.assertEqual(ev['payload']['death_event_id'], eid)
        self.assertEqual(ev['payload']['account'], 'A story.')
        self.assertEqual(ev['payload']['sim_date'], '1204-05-09')
        self.assertTrue(os.path.isfile(os.path.join(jobs.DEATH_DONE_DIR, eid + '.json')))
        self.assertFalse(os.path.exists(os.path.join(jobs.DEATH_REQ_DIR, eid + '.json')))

    def test_second_account_refused_and_file_unchanged(self):
        self._death()
        death.record_account('Mira', 1, 'A story.')
        before = self._lines()
        with self.assertRaises(death.AccountAlreadySet):
            death.record_account('Mira', 1, 'Another story.')
        self.assertEqual(self._lines(), before)
        self.assertEqual(json.loads(self._lines()[0])['payload']['account'], None)

    def test_bad_text_refused_and_nothing_appended(self):
        self._death()
        for bad in ['', '   ', None, 5]:
            with self.assertRaises(death.InvalidDeath):
                death.record_account('Mira', 1, bad)
        self.assertEqual(len(self._lines()), 1)

    def test_unknown_death_index_refused(self):
        self._death()
        for n in (0, 2):
            with self.assertRaises(death.DeathNotFound):
                death.record_account('Mira', n, 'A story.')
        self.assertEqual(len(self._lines()), 1)

    def test_corrupt_log_refused(self):
        self._death()
        with open(history.history_path('Mira'), 'a', encoding='utf-8') as fh:
            fh.write('{bad json\n')
        before = self._lines()
        with self.assertRaises(death.UnreadableLog):
            death.record_account('Mira', 1, 'A story.')
        self.assertEqual(self._lines(), before)

    def test_finish_failure_is_logged_and_account_kept(self):
        self._death()
        with mock.patch.object(jobs, 'finish_death_account', side_effect=OSError('locked')):
            with self.assertLogs('core.death', level='ERROR'):
                death.record_account('Mira', 1, 'A story.')
        lines = self._lines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(json.loads(lines[1])['type'], 'death_account')


class AccountRouteTest(_Base):
    def setUp(self):
        super().setUp()
        import app as server_app  # server/ is on sys.path (set at the top of this file)
        self.client = server_app.app.test_client()
        with open(os.path.join(self.tmp, 'Mira.md'), 'w', encoding='utf-8') as fh:
            fh.write('---\n{"name": "Mira"}\n---\n# Mira\n')

    def _post(self, n=1, **kw):
        return self.client.post('/api/characters/Mira/death/%d/account' % n, **kw)

    def test_valid_post_returns_201_and_appends_one_account_event(self):
        self._death()
        r = self._post(json={'text': 'A story.'})
        self.assertEqual(r.status_code, 201)
        lines = self._lines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(json.loads(lines[1])['type'], 'death_account')
        self.assertEqual(json.loads(lines[1])['payload']['account'], 'A story.')

    def test_second_post_returns_409_and_file_unchanged(self):
        self._death()
        self.assertEqual(self._post(json={'text': 'A story.'}).status_code, 201)
        before = self._lines()
        r = self._post(json={'text': 'Another story.'})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(self._lines(), before)

    def test_bad_bodies_return_400_and_nothing_appended(self):
        self._death()
        bodies = [{'text': ''}, {'text': '   '}, {}, {'text': None}, {'text': 5}, ['x']]
        for body in bodies:
            r = self._post(json=body)
            self.assertEqual(r.status_code, 400, body)
        r = self._post()  # no body at all
        self.assertEqual(r.status_code, 400)
        self.assertEqual(len(self._lines()), 1)

    def test_unknown_death_returns_404(self):
        self._death()
        r = self._post(n=2, json={'text': 'A story.'})
        self.assertEqual(r.status_code, 404)
        self.assertEqual(len(self._lines()), 1)


if __name__ == '__main__':
    unittest.main()
