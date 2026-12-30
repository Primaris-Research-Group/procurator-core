"""0.59.0 (speed S1): a control past the first 120 on a long page can be pressed.

Batch S page s1 (a storefront of about 15,000 elements): the read lists 120 controls; a read with `find` lists the product first,
but prepare and the step read the page again without the search, so the product was never pressed (108 of 108 tries refused,
"Control changed"). The model's search is now kept beside the shown read, prepare reads the page with it and translates the refs
through it, the plan carries it (bound in its hash) and the step sends it to the driver. Nothing about review changes: a final,
commit or protected step on a long page never runs by itself (since 0.59.23 it is the owner's card, not a refusal)."""
import json
import tempfile
import unittest
from pathlib import Path

from broker import Broker
from test_broker import Provider
from test_outlook_tasks import row
from test_tasks import CONTEXT

SHOP = 'https://shop.example.com'
PAGE = SHOP + '/aisle/chairs'
REQ = lambda b, tid, rc: b.call('task_requirements', {'id': tid, 'runtime_context': rc, 'requirements': ['what the task asks for']})


class LongPage(Provider):
    """A page of 300 controls, read like the driver reads it: 120 at most, those matching `find` first."""
    def __init__(self):
        super().__init__()
        self.all = [row('e%d' % i, 'Open item %d details' % i) for i in range(1, 301)]
        self.calls, self.pressed = [], []
    def read(self, find=None):
        hits = [c for c in self.all if find and find.lower() in c['label'].lower()][:40]
        return {'url': PAGE, 'title': 'Chairs', 'text': 'Chairs', 'controls': (hits + [c for c in self.all if c not in hits])[:120],
                'controls_truncated': True, 'frame_count': 0, 'form_errors': []}
    def run(self, s, operation, **kw):
        self.calls.append((operation, kw.get('find')))
        if operation == 'act':
            ctl = kw['steps'][0]['control']
            if not any(c['ref'] == ctl['ref'] and c['label'] == ctl['label'] for c in self.read(kw.get('find'))['controls']):
                return {'ok': False, 'kind': 'not_dispatched', 'reason': 'page_changed', 'error_stage': 'action', 'error_type': 'driver_error', 'error_detail': 'Control changed'}
            self.acts += 1; self.pressed.append(ctl['label'])
        return {'ok': True, 'snapshot': self.read(kw.get('find'))}


class LongPageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.provider = LongPage(); self.b = Broker(Path(self.tmp.name) / 't.sqlite3', self.provider)
        self.s = self.b.call('open', {'request_id': 'shop-open-1', 'url': 'practice'})
        with self.b.db() as db: db.execute('UPDATE sessions SET origin=?,url=?,practice=0 WHERE id=?', (SHOP, PAGE, self.s['id']))
        t = self.b.call('task_prepare', {'request_id': 'shop-task-1', 'session_id': self.s['id'], 'title': 'Find a chair', 'goal': 'Read item 250.', 'mode': 'research', 'facts': []})
        self.b.call('task_review', {'id': t['id']})
        r = self.b.tasks.row(t['id']); self.b.call('task_activate', {'id': t['id'], 'hash': r['hash'][:16], 'context': CONTEXT}, True)
        self.t, self.n = t['id'], 0
    def tearDown(self): self.tmp.cleanup()
    def step(self, ref, **extra):
        self.n += 1; REQ(self.b, self.t, CONTEXT)
        return self.b.call('task_step', {'id': self.t, 'runtime_context': CONTEXT, 'request_id': 'shop-step-%d' % self.n, 'steps': [{'kind': 'click', 'ref': ref, **extra}]})
    def search(self, words, label=None):
        out = self.b.call('snapshot', {'id': self.s['id'], 'find': words})
        return next(c['ref'] for c in out['snapshot']['controls'] if c['label'] == (label or words))

    def test_a_control_found_by_a_search_is_pressed_with_that_search(self):
        ref = self.search('Open item 250 details')
        self.provider.calls.clear()
        out = self.step(ref)
        self.assertEqual(out['status'], 'completed', out)
        self.assertEqual(self.provider.pressed, ['Open item 250 details'])
        self.assertEqual(self.provider.calls, [('snapshot', 'Open item 250 details'), ('act', 'Open item 250 details')], 'prepare and the step both read with the search')
        with self.b.db() as db: plan = json.loads(db.execute('SELECT plan FROM plans ORDER BY rowid DESC LIMIT 1').fetchone()['plan'])
        self.assertEqual(plan['find'], 'Open item 250 details', 'the search is part of the plan (and so of its hash)')

    def test_before_this_change_the_same_step_was_refused(self):
        # what 0.58.5 did: prepare read the page without the search, so the ref the model held was not on it
        ref = self.search('Open item 250 details')
        self.b._searched.clear()
        with self.assertRaises(ValueError): self.step(ref)
        self.assertEqual(self.provider.pressed, [])

    def test_a_plain_read_after_the_search_ends_it(self):
        ref = self.search('Open item 250 details')
        self.b.call('snapshot', {'id': self.s['id']})
        self.assertIsNone(self.b.searched_read(self.b.session(self.s['id'])))
        self.provider.calls.clear()
        out = self.step('e5')
        self.assertEqual(out['status'], 'completed'); self.assertEqual(self.provider.pressed, ['Open item 5 details'])
        self.assertTrue(all(f is None for _, f in self.provider.calls), 'no search once the model read the page plainly')

    def test_a_next_step_on_the_same_long_page_keeps_the_search(self):
        first = self.search('Open item 25', 'Open item 251 details')       # the search matches 25 and 250-259
        self.assertEqual(self.step(first)['status'], 'completed')
        second = next(c['ref'] for c in self.provider.read('Open item 25')['controls'] if c['label'] == 'Open item 252 details')
        self.assertEqual(self.step(second)['status'], 'completed', 'the step after it still reads with the search')
        self.assertEqual(self.provider.pressed, ['Open item 251 details', 'Open item 252 details'])

    def test_a_read_only_task_still_presses_no_final_step_on_a_long_page(self):
        self.provider.all[249] = {**self.provider.all[249], 'label': 'Place order', 'tag': 'button', 'type': 'submit', 'role': '', 'form_action': ''}
        ref = self.search('Place order')
        out = self.step(ref)
        self.assertNotEqual(out.get('status'), 'completed', out)
        self.assertEqual(self.provider.pressed, [])

    def test_a_search_is_forgotten_after_its_five_minutes(self):
        self.search('Open item 250 details')
        self.b._searched[self.s['id']]['at'] -= self.b.SHOWN_FOR + 1
        self.assertIsNone(self.b.searched_read(self.b.session(self.s['id'])))


if __name__ == '__main__':
    unittest.main()
