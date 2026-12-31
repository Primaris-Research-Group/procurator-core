"""0.59.0 (speed S2 and S3): the server's side of the shorter waits.

Driver 0.48.0 waits for the page's own data when it opens a page (and for requests still out when it reads one), and says so
when a page was still waiting at the cap: pending {requests, oldest_ms, note}. Only a server that asks with proto 39 gets it.
The server never counts it in the exact-page check (both VOLATILE lists), and never reuses a read taken while the page was still
waiting as the read a step is planned on. The driver's side, in a real Chrome, is web-plugin/runner.speed23.test.cjs."""
import re
import tempfile
import unittest
from pathlib import Path

import broker
from broker import Broker
from lanes import DRIVER_PROTO
from test_broker import Provider
from test_outlook_tasks import row
from test_tasks import CONTEXT

RUNNER = Path(__file__).resolve().parent.parent / 'web-plugin' / 'runner.cjs'
SHOP = 'https://shop.example.com'
PAGE = SHOP + '/orders'
PENDING = {'requests': 1, 'oldest_ms': 3100, 'note': 'The page was still waiting for its own data when it was read.'}


class Orders(Provider):
    def __init__(self):
        super().__init__(); self.pending = None
    def run(self, s, operation, **kw):
        snap = {'url': PAGE, 'title': 'Orders', 'text': 'Orders', 'controls': [row('e1', 'Show orders')], 'frame_count': 0, 'form_errors': []}
        if self.pending: snap['pending'] = dict(self.pending)
        return {'ok': True, 'snapshot': snap}


class Protocol(unittest.TestCase):
    def test_the_server_asks_with_40_and_the_driver_knows_39_and_40(self):
        self.assertEqual(DRIVER_PROTO, 43)      # 43 since 0.60.0 (pictures, marks, gestures), 40 since 0.59.14 (Chrome's account box), 41 since 0.59.15 (its permission boxes)
        self.assertIn('const PROTO_PENDING=39;', RUNNER.read_text())

    def test_pending_is_volatile_on_both_ends(self):
        js = re.search(r"^const VOLATILE=\[([^\]]*)\];", RUNNER.read_text(), re.M).group(1)
        self.assertEqual(tuple(re.findall(r"'([^']+)'", js)), broker.VOLATILE)
        self.assertIn('pending', broker.VOLATILE)

    def test_the_exact_page_check_is_the_same_with_or_without_it(self):
        snap = {'url': PAGE, 'title': 'Orders', 'text': 'Orders', 'controls': [row('e1', 'Show orders')]}
        self.assertEqual(broker.digest(snap), broker.digest({**snap, 'pending': PENDING}))


class NoReuse(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.p = Orders(); self.b = Broker(Path(self.tmp.name) / 't.sqlite3', self.p)
        self.s = self.b.call('open', {'request_id': 'orders-open-1', 'url': 'practice'})
        with self.b.db() as db: db.execute('UPDATE sessions SET origin=?,url=?,practice=0 WHERE id=?', (SHOP, PAGE, self.s['id']))
        t = self.b.call('task_prepare', {'request_id': 'orders-task-1', 'session_id': self.s['id'], 'title': 'Read my orders', 'goal': 'Read the orders.', 'mode': 'research', 'facts': []})
        self.b.call('task_review', {'id': t['id']})
        r = self.b.tasks.row(t['id']); self.b.call('task_activate', {'id': t['id'], 'hash': r['hash'][:16], 'context': CONTEXT}, True)
        self.t = t['id']
    def tearDown(self): self.tmp.cleanup()
    def reuse(self):
        self.b.call('snapshot', {'id': self.s['id']})
        return self.b.reusable_read(self.b.session(self.s['id']), self.t, [{'kind': 'click', 'ref': 'e1'}], mode='research')

    def test_a_settled_read_is_reused_as_before(self):
        self.assertIsNotNone(self.reuse())

    def test_a_read_taken_while_the_page_still_waited_is_never_reused(self):
        self.p.pending = PENDING
        self.assertIsNone(self.reuse())

    def test_the_model_sees_the_note(self):
        self.p.pending = PENDING
        out = self.b.call('snapshot', {'id': self.s['id']})
        self.assertEqual(out['snapshot']['pending']['requests'], 1)
        self.assertIn('still waiting', out['snapshot']['pending']['note'])


if __name__ == '__main__':
    unittest.main()
