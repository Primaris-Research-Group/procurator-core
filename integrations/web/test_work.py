"""0.47.0: the work engine's store (work.py) and the browser lock inside the broker."""
import json
import os
import tempfile
import time
import unittest
from unittest.mock import patch
from pathlib import Path

from work import WorkStore, holder_ok
from broker import Broker
from test_broker import Provider


def task(n, status='running', **kw):
    return {'version': 1, 'id': 'T-%d' % n, 'n': n, 'kind': 'job', 'status': status, 'title': 'Task %d' % n, 'created_ms': 1000, 'notes': [], 'legs': [], **kw}


class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sessions = []
        self.w = WorkStore(os.path.join(self.tmp.name, 'work.sqlite3'), sessions=lambda: self.sessions)

    def tearDown(self):
        self.tmp.cleanup()

    def test_records_round_trip_numbering_never_goes_back(self):
        self.w.call('work_put', {'task': task(3, notes=[{'heading': 'h', 'text': 'é ✓'}])}, True)
        self.w.call('work_put', {'task': task(3, 'done', finished_ms=2000)}, True)
        r = self.w.call('work_load', {}, True)
        self.assertEqual([t['status'] for t in r['tasks']], ['done'])
        self.assertEqual(r['next'], 4)
        self.w.call('work_remove', {'id': 'T-3'}, True)
        self.assertEqual(self.w.call('work_load', {}, True), {'tasks': [], 'next': 4}, 'a removed number is not handed out again')

    def test_bad_records_are_refused(self):
        for bad in [{'id': 'T-3', 'n': 4, 'status': 'running'}, {'id': 'DW-3', 'n': 3, 'status': 'running'}, task(1, 'exploded'), task(1, kind='virus'),
                    task(1, notes=['x' * 950_000])]:
            with self.assertRaises(ValueError):
                self.w.call('work_put', {'task': bad}, True)

    def test_the_model_socket_cannot_read_or_write_records(self):
        for action in ('work_put', 'work_load', 'work_remove', 'work_release', 'work_get', 'work_list'):
            with self.assertRaisesRegex(ValueError, 'written by the plugin only'):
                self.w.call(action, {'task': task(1), 'id': 'T-1', 'holder': 'T-1'}, False)
        self.assertEqual(self.w.call('work_resource_free', {'resource': 'browser'}, False), {'free': True})

    def test_holders(self):
        for ok in ('T-1', 'T-12/p3', 'packet:bg', 'packet:leave-2'):
            self.assertTrue(holder_ok(ok), ok)
        for bad in ('T-1/p0', 'T-1/p10', 'packet:', 'packet:Bad', 'owner', 'T-1; drop', None, 7):
            self.assertFalse(holder_ok(bad), bad)

    def test_lock_follows_its_browser(self):
        self.sessions.append({'id': 'b1', 'status': 'open', 'provider_id': 'home:pc:b1', 'created': time.time()})
        self.w.bind({'holder': 'T-2/p1', 'title': 'Helper'}, 'b1')
        self.assertEqual(self.w.call('work_locks', {}, False)['browser']['holder'], 'T-2/p1')
        self.assertEqual(self.w.busy()['machine'], 'PC')
        self.assertEqual(self.w.held('T-2'), ['b1'], 'a task covers its helpers')
        self.assertEqual(self.w.held('T-2/p2'), [])
        self.sessions[0]['status'] = 'closed'
        self.assertEqual(self.w.locks(), [], 'a closed browser holds nothing')
        self.assertIsNone(self.w.busy())


class BrokerLock(unittest.TestCase):
    """The broker asks the store before a browser opens or closes; the plugin says who asks with _work."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        # 0.51.15: these tests use the cloud alone; with one cloud browser the lock works as it did for all machines before.
        env = patch.dict('os.environ', {'WEB_CLOUD_BROWSERS': '1'}); env.start(); self.addCleanup(env.stop)
        self.b = Broker(Path(self.tmp.name) / 'test.sqlite3', Provider())

    def tearDown(self):
        self.tmp.cleanup()

    def open(self, rid, holder=None, title='Portal errand'):
        return self.b.call('open', {'request_id': rid, 'url': 'practice', **({'_work': {'holder': holder, 'title': title}} if holder else {})})

    def test_a_task_holds_the_browser_another_task_waits_and_cannot_close_it(self):
        s = self.open('task-one-open', 'T-1')
        self.assertEqual(self.b.work.held('T-1'), [s['id']])
        with self.assertRaisesRegex(ValueError, r'RESOURCE BUSY: the cloud browser \(browser %s\) is in use by background task T-1 "Portal errand".*work_wait.*machine "cloud"' % s['id']):
            self.open('task-two-open', 'T-2')
        with self.assertRaisesRegex(ValueError, 'Log it with mission_log'):
            self.open('packet-open-1', 'packet:bg')
        with self.assertRaisesRegex(ValueError, 'belongs to background task T-1'):
            self.b.call('close', {'id': s['id'], '_work': {'holder': 'T-2'}})
        self.assertEqual(self.open('task-one-open', 'T-1')['id'], s['id'], 'its own retry gets its own browser back')

    def test_the_owners_chat_is_told_who_has_the_browser_and_may_close_it(self):
        s = self.open('task-one-open', 'T-4')
        with self.assertRaisesRegex(ValueError, r'in use by background task T-4.*/jobcancel T-4.*web_browser_close id ' + s['id']):
            self.open('chat-open-1')
        self.assertEqual(self.b.call('close', {'id': s['id']})['status'], 'closed')
        self.assertEqual(self.b.work.locks(), [])
        self.assertTrue(self.open('chat-open-2')['id'])

    def test_a_task_is_not_parked_on_the_owners_own_browser_but_told_to_read_it(self):
        # 0.52.6 (Nov 30, T-44): the owner's chat held the browser; the task waited for ever.
        s = self.open('chat-open-1')
        with self.assertRaises(ValueError) as e:
            self.open('task-open-1', 'T-9')
        msg = str(e.exception)
        self.assertIn("the owner's conversation", msg)
        self.assertIn('do not wait for it', msg)
        self.assertNotIn('work_wait', msg)
        self.assertIn('id ' + s['id'], msg)
        self.assertIn('needs_owner', msg)
        self.assertEqual(self.b.session(s['id'])['status'], 'open', 'nothing is closed')
        with self.b.db() as db:
            db.execute("UPDATE sessions SET origin='https://outlook.office.com' WHERE id=?", (s['id'],))
        with self.assertRaisesRegex(ValueError, 'outlook_mail id ' + s['id']):
            self.open('task-open-2', 'T-9')

    def test_a_forged_or_malformed_holder_counts_as_no_holder(self):
        s = self.b.call('open', {'request_id': 'forged-open', 'url': 'practice', '_work': {'holder': 'owner'}})
        self.assertEqual(self.b.work.locks(), [])
        self.assertTrue(s['id'])

    def test_a_finished_task_gives_the_browser_back_unless_a_browser_task_still_runs_there(self):
        s = self.open('task-one-open', 'T-5')
        with self.b.db() as db:
            db.execute("INSERT INTO web_tasks(id,request_id,spec,hash,status) VALUES('t1','r1',?, 'h','active')", (json.dumps({'session_id': s['id']}),))
        r = self.b.call('work_release', {'holder': 'T-5', 'close': True}, True)
        self.assertEqual((r['kept'], r['closed']), ([s['id']], []))
        self.assertEqual(self.b.work.held('T-5'), [s['id']], 'the lock stays with the running browser task')
        with self.b.db() as db:
            db.execute("UPDATE web_tasks SET status='complete'")
        r = self.b.call('work_release', {'holder': 'T-5', 'close': True}, True)
        self.assertEqual(r['closed'], [s['id']])
        self.assertIsNone(self.b.work.busy())
        with self.assertRaisesRegex(ValueError, 'written by the plugin only'):
            self.b.call('work_release', {'holder': 'T-5', 'close': True}, False)

    def test_a_browser_kept_for_a_pending_browser_task_is_given_back_when_that_task_ends(self):
        s = self.open('task-one-open', 'T-6')
        with self.b.db() as db:
            db.execute("INSERT INTO web_tasks(id,request_id,spec,hash,status) VALUES('t6','r6',?, 'h','reviewed')", (json.dumps({'session_id': s['id']}),))
        self.b.call('work_put', {'task': task(6, 'needs_owner', finished_ms=int(time.time() * 1000))}, True)
        self.b.call('work_release', {'holder': 'T-6', 'close': False}, True)
        self.assertEqual(self.b.call('work_locks', {}, False)['browser']['holder'], 'T-6', 'kept while its browser task is pending')
        with self.b.db() as db:
            db.execute("UPDATE web_tasks SET status='stopped'")
        self.assertIsNone(self.b.call('work_locks', {}, False)['browser'], 'given back and closed once it is stopped')
        self.assertEqual(self.b.session(s['id'])['status'], 'closed')

    def test_a_running_task_keeps_its_browser(self):
        s = self.open('task-seven-open', 'T-7')
        self.b.call('work_put', {'task': task(7)}, True)
        self.assertEqual(self.b.call('work_resource_free', {'resource': 'browser'}, False)['by'], 'T-7')
        self.assertEqual(self.b.session(s['id'])['status'], 'open')

    def test_a_refused_site_is_refused_as_such_even_while_a_task_holds_the_browser(self):
        # 0.47.2: the deploy test (B03, B10) got RESOURCE BUSY for banks and health portals while T-26 held the Mac browser.
        # Site refusals come first; only an allowed site is told the browser is busy.
        import socket
        from unittest.mock import patch
        self.open('task-one-open', 'T-8')
        public = lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 443))]
        cases = [('https://www.chase.com/', {}, 'Not opened'), ('https://patient.acmelab.example/', {'browser': 'cloud'}, 'only in your own Mac or PC'),
                 ('https://example.com/', {}, 'RESOURCE BUSY')]
        with patch('socket.getaddrinfo', public):
            for url, extra, want in cases:
                for who in ({}, {'_work': {'holder': 'T-9'}}):
                    with self.assertRaises(ValueError) as e:
                        self.b.call('open', {'request_id': 'site-open-%s-%d' % (url[12:20], len(who)), 'url': url, 'session_minutes': 15, **extra, **who})
                    self.assertIn(want, str(e.exception), url)

    def test_the_state_of_a_browser_task_a_background_task_waits_on(self):
        s = self.open('task-one-open', 'T-10')
        with self.b.db() as db:
            db.execute("INSERT INTO web_tasks(id,request_id,spec,hash,status,expires,result) VALUES('aaaabbbbccccdddd','r10',?, 'h','reviewed',?,NULL)",
                       (json.dumps({'session_id': s['id']}), time.time() + 3600))
        self.assertEqual(self.b.call('work_browser_task', {'id': 'aaaabbbbccccdddd'}, True), {'status': 'reviewed', 'final': False, 'result': None})
        with self.b.db() as db:
            db.execute("UPDATE web_tasks SET status='complete',result=? WHERE id='aaaabbbbccccdddd'", (json.dumps({'answer': 'Two stays: Dec 3 and Jan 9.'}),))
        self.assertEqual(self.b.call('work_browser_task', {'id': 'aaaabbbbccccdddd'}, True), {'status': 'complete', 'final': True, 'result': 'Two stays: Dec 3 and Jan 9.'})
        with self.b.db() as db:
            db.execute("UPDATE web_tasks SET status='reviewed',expires=? WHERE id='aaaabbbbccccdddd'", (time.time() - 5,))
        r = self.b.call('work_browser_task', {'id': 'aaaabbbbccccdddd'}, True)
        self.assertTrue(r['final']); self.assertIn('expired', r['status'])
        self.assertEqual(self.b.call('work_browser_task', {'id': '0000000000000000'}, True)['status'], 'unknown')
        with self.assertRaisesRegex(ValueError, 'written by the plugin only'):
            self.b.call('work_browser_task', {'id': 'aaaabbbbccccdddd'}, False)
        with self.assertRaisesRegex(ValueError, 'bad browser task id'):
            self.b.call('work_browser_task', {'id': "x' OR 1"}, True)

    def test_records_through_the_broker(self):
        self.b.call('work_put', {'task': task(1)}, True)
        self.assertEqual(self.b.call('work_load', {}, True)['next'], 2)


class Retention(unittest.TestCase):
    """0.49.3: finished tasks are archived after a week, not deleted; kept 400 days unless pinned."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = [1_000_000.0]
        self.w = WorkStore(os.path.join(self.tmp.name, 'work.sqlite3'), now=lambda: self.t[0])

    def tearDown(self):
        self.tmp.cleanup()

    def test_archived_task_leaves_the_live_list_but_stays_readable(self):
        self.w.call('work_put', {'task': task(1, 'done', finished_ms=1_000_000_000, result='the answer')}, True)
        self.w.call('work_put', {'task': task(2, 'running')}, True)
        self.assertEqual(self.w.call('work_archive', {'id': 'T-1'}, True), {'archived': 'T-1'})
        self.assertEqual(self.w.call('work_archive', {'id': 'T-2'}, True), {'archived': None}, 'a running task is never archived')
        self.assertEqual([t['id'] for t in self.w.call('work_load', {}, True)['tasks']], ['T-2'])
        self.assertEqual(self.w.call('work_get', {'id': 'T-1'}, True)['task']['result'], 'the answer')
        rows = {r['id']: r for r in self.w.call('work_list', {}, True)['tasks']}
        self.assertIsNotNone(rows['T-1']['archived'])
        self.assertEqual(self.w.call('work_load', {}, True)['next'], 3)

    def test_putting_an_archived_task_again_brings_it_back(self):
        self.w.call('work_put', {'task': task(1, 'done', finished_ms=1)}, True)
        self.w.call('work_archive', {'id': 'T-1'}, True)
        self.w.call('work_put', {'task': task(1, 'running')}, True)
        self.assertEqual([t['id'] for t in self.w.call('work_load', {}, True)['tasks']], ['T-1'])

    def test_prune_after_400_days_unless_pinned(self):
        for n in (1, 2, 3):
            self.w.call('work_put', {'task': task(n, 'done', finished_ms=1_000_000_000)}, True)
            self.w.call('work_archive', {'id': 'T-%d' % n}, True)
        self.w.call('work_pin', {'id': 'T-2'}, True)
        self.t[0] = 1_000_000 + 399 * 86400
        self.assertEqual(self.w.prune(), [])
        self.t[0] = 1_000_000 + 401 * 86400
        self.assertEqual(sorted(self.w.prune()), ['T-1', 'T-3'])
        self.assertIsNotNone(self.w.call('work_get', {'id': 'T-2'}, True)['task'])
        self.w.call('work_pin', {'id': 'T-2', 'on': False}, True)
        self.assertEqual(self.w.prune(), ['T-2'])

    def test_old_store_gains_the_columns(self):
        import sqlite3
        path = os.path.join(self.tmp.name, 'old.sqlite3')
        db = sqlite3.connect(path)
        db.execute('CREATE TABLE tasks(id TEXT PRIMARY KEY,n INTEGER UNIQUE,kind TEXT,status TEXT,title TEXT,created REAL,updated REAL,finished REAL,doc TEXT)')
        db.execute("INSERT INTO tasks VALUES('T-1',1,'job','done','x',1,1,1,?)", (json.dumps(task(1, 'done')),))
        db.commit(); db.close()
        w = WorkStore(path)
        self.assertEqual(len(w.load()['tasks']), 1)
        self.assertEqual(w.archive('T-1'), {'archived': 'T-1'})

    def test_model_socket_cannot_archive_or_pin(self):
        for action in ('work_archive', 'work_pin'):
            with self.assertRaisesRegex(ValueError, 'written by the plugin only'):
                self.w.call(action, {'id': 'T-1'}, False)

if __name__ == '__main__':
    unittest.main()
