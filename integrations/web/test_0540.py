"""0.54.0 (release 3a of the browsing fix plan, from pilot a821fd34): the requirement list, the route ladder and bot checks. None of
this is tuned to a pilot task; every rule applies to every read-only task."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from broker import Broker
from test_broker import Provider

CONTEXT = {'agentId': 'main', 'sessionKey': 'agent:main:telegram:direct:100000001', 'sessionId': 'test-session', 'accountId': 'default'}
PAGE = 'https://shop.example.com/search?q=cable'
SHOP = {'url': PAGE, 'title': 'Cables', 'text': 'Results\nAnker 6 ft USB-C cable $9.99'}


def ctl(ref, tag, typ, label, href=''):
    return {'ref': ref, 'tag': tag, 'type': typ, 'name': label.lower(), 'id': '', 'label': label, 'href': href, 'form_action': 'about:blank',
            'disabled': False, 'checked': False, 'value': '', 'options': []}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.p = Provider(); self.b = Broker(Path(self.tmp.name) / 't.sqlite3', self.p)
        self.p.snap = {'url': 'about:blank', 'title': 'Shop', 'text': 'USB-C cables', 'frame_count': 0,
                       'controls': [ctl('e0', 'input', 'search', 'Search'), ctl('e1', 'button', 'submit', 'Search'), ctl('e2', 'button', 'button', 'Add to cart'),
                                    ctl('e3', 'button', 'button', 'Next page'), ctl('e4', 'button', 'button', 'Cables'), ctl('e5', 'button', 'button', 'Sort by price')]}
        self.s = self.b.call('open', {'request_id': 'practice-open-0540', 'url': 'practice'})
        t = self.b.call('task_prepare', {'request_id': 'research-0540', 'session_id': self.s['id'], 'title': 'Cable price', 'goal': 'Read the price of a USB-C cable.',
                                         'mode': 'research', 'facts': ['USB-C cable 6 ft'], 'max_steps': 10})
        self.b.call('task_review', {'id': t['id']}); r = self.b.tasks.row(t['id'])
        self.b.call('task_activate', {'id': t['id'], 'hash': r['hash'][:16], 'context': CONTEXT}, True); self.id = t['id']
        self.n = 0

    def tearDown(self): self.tmp.cleanup()

    def reqs(self, items=('price of a 6 ft USB-C cable',)):
        return self.b.call('task_requirements', {'id': self.id, 'runtime_context': CONTEXT, 'requirements': list(items)})

    def step(self, steps):
        self.n += 1
        return self.b.call('task_step', {'id': self.id, 'runtime_context': CONTEXT, 'request_id': 'step-0540-%02d' % self.n, 'steps': steps})

    def complete(self, **kw):
        return self.b.call('task_complete', {'id': self.id, 'runtime_context': CONTEXT, **kw})

    def events(self, kind):
        with self.b.db() as db:
            return [json.loads(x['detail'] or 'null') for x in db.execute('SELECT detail FROM task_events WHERE task_id=? AND kind=? ORDER BY rowid', (self.id, kind))]


class Requirements(Base):
    def test_the_first_step_of_a_read_only_task_waits_for_its_requirements(self):
        out = self.step([{'kind': 'click', 'ref': 'e3'}])
        self.assertEqual(out['status'], 'requirements_first'); self.assertIn('web_task_requirements', out['next'])
        self.assertEqual(self.b.tasks.row(self.id)['steps_used'], 0)                       # nothing ran, no step spent
        got = self.reqs(['a 6 ft cable', 'the price as shown'])
        self.assertEqual([x['n'] for x in got['requirements']], [1, 2])
        self.assertEqual(self.step([{'kind': 'click', 'ref': 'e3'}])['status'], 'completed')

    def test_requirements_are_short_lines_one_to_ten(self):
        for bad in ([], ['x'] * 11, 'one line', [' ']):
            with self.assertRaises(ValueError):
                self.b.call('task_requirements', {'id': self.id, 'runtime_context': CONTEXT, 'requirements': bad})

    def test_each_requirement_is_checked_off_with_a_page_read_in_this_task(self):
        self.reqs(['a 6 ft cable', 'the price as shown']); self.step([{'kind': 'click', 'ref': 'e3'}])
        self.b.note_read(self.s['id'], PAGE, SHOP)
        with self.assertRaisesRegex(ValueError, 'no entry for requirement'):
            self.complete(answer='$9.99', outcome='found', requirements_check=[{'n': 1, 'met': True, 'page': PAGE}])
        with self.assertRaisesRegex(ValueError, 'not read in this task'):
            self.complete(answer='$9.99', outcome='found', requirements_check=[{'n': 1, 'met': True, 'page': PAGE},
                                                                               {'n': 2, 'met': True, 'page': 'https://elsewhere.example.org/p'}])
        with self.assertRaisesRegex(ValueError, 'say why'):
            self.complete(answer='$9.99', outcome='partial', requirements_check=[{'n': 1, 'met': True, 'page': PAGE}, {'n': 2, 'met': False}])
        with self.assertRaisesRegex(ValueError, 'not "found"'):
            self.complete(answer='$9.99', outcome='found', requirements_check=[{'n': 1, 'met': True, 'page': PAGE}, {'n': 2, 'met': False, 'note': 'no price shown'}])
        out = self.complete(answer='Anker 6 ft cable, $9.99', outcome='found',
                            requirements_check=[{'n': 1, 'met': True, 'page': PAGE}, {'n': 2, 'met': True, 'page': PAGE + '&page=2'}])   # same page, other query
        self.assertEqual(out['status'], 'complete')
        res = json.loads(self.b.tasks.row(self.id)['result'])
        self.assertEqual(res['outcome'], 'found'); self.assertEqual([x['met'] for x in res['requirements']], [True, True])


class RouteLadder(Base):
    def test_could_not_with_steps_left_and_one_route_goes_back_with_the_ladder_twice_then_is_kept_marked(self):
        self.reqs(); self.step([{'kind': 'click', 'ref': 'e3'}])
        check = [{'n': 1, 'met': False, 'note': 'no 6 ft cable listed'}]
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "Not yet: ROUTE LADDER.*Routes tried so far: 1 \\(control\\); steps left: 9.*site's own search"):
                self.complete(answer='I could not find a 6 ft cable.', requirements_check=check)  # no outcome given: read from the answer
        out = self.complete(answer='I could not find a 6 ft cable.', requirements_check=check)
        self.assertEqual(out['status'], 'complete')
        res = json.loads(self.b.tasks.row(self.id)['result'])
        self.assertEqual((res['outcome'], res['routes_tried'], res['routes_short']), ('not_found', 1, True))
        self.assertEqual(len(self.events('ladder_held')), 2)

    def test_three_different_routes_tried_a_not_found_answer_is_kept(self):
        self.reqs()
        self.step([{'kind': 'fill', 'ref': 'e0', 'value': 'USB-C cable 6 ft'}])           # the site's search
        self.step([{'kind': 'click', 'ref': 'e4'}])                                         # a category link
        self.step([{'kind': 'click', 'ref': 'e5'}])                                         # another control
        self.assertEqual(len(self.b.tasks.routes(self.id)), 3)
        out = self.complete(answer='Not found on this site.', outcome='not_found', requirements_check=[{'n': 1, 'met': False, 'note': 'not sold here'}])
        self.assertEqual(out['status'], 'complete'); self.assertNotIn('routes_short', json.loads(self.b.tasks.row(self.id)['result']))

    def test_the_same_control_pressed_again_is_one_route(self):
        self.reqs()
        for _ in range(3):
            self.step([{'kind': 'click', 'ref': 'e3'}])
        self.assertEqual(len(self.b.tasks.routes(self.id)), 1)

    def test_no_steps_left_ends_the_ladder(self):
        self.reqs(); self.step([{'kind': 'click', 'ref': 'e3'}])
        with self.b.db() as db:
            db.execute('UPDATE web_tasks SET steps_used=10 WHERE id=?', (self.id,))
        out = self.complete(answer='Could not find it.', requirements_check=[{'n': 1, 'met': False, 'note': 'not listed'}])
        self.assertEqual(out['status'], 'complete')

    def test_a_refused_step_carries_the_ladder(self):
        self.reqs()
        out = self.step([{'kind': 'click', 'ref': 'e2'}])                                  # Add to cart in a read-only task
        self.assertEqual(out['status'], 'refused_read_only'); self.assertIn('ROUTE LADDER', out['route_ladder'])
        self.assertIn('Only a held review card', out['route_ladder'])

    def test_a_found_answer_is_never_held(self):
        self.reqs(); self.b.note_read(self.s['id'], PAGE, SHOP)
        out = self.complete(answer='$9.99', outcome='found', requirements_check=[{'n': 1, 'met': True, 'page': PAGE}])
        self.assertEqual(out['status'], 'complete')


class BotChecks(Base):
    def human_check(self):
        self.p.snap['readiness'] = {'state': 'verification_required'}

    def test_attended_the_owner_is_asked_with_a_picture_once_and_the_task_waits(self):
        self.reqs(); self.human_check()
        shots = []
        self.b.screenshot_to_owner = lambda s, caption, full=False, why=None: shots.append(caption) or True
        out = self.step([{'kind': 'click', 'ref': 'e3'}])
        self.assertEqual((out['status'], out['stop_reason']), ('waiting_owner', 'bot_check'))
        self.assertIn('Never click, solve or wait out', out['next'])
        self.assertEqual(len(shots), 1); self.assertIn('human check', shots[0]); self.assertIn('/webtakeover ' + self.s['id'], shots[0])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        self.assertEqual(len(shots), 1)                                                      # not again within five minutes
        self.assertEqual(self.b.tasks.row(self.id)['steps_used'], 0)

    def test_unattended_the_task_ends_as_blocked_by_the_site(self):
        self.reqs(); self.human_check()
        self.b.event(self.id, 'autostarted', {})
        out = self.step([{'kind': 'click', 'ref': 'e3'}])
        self.assertEqual((out['status'], out['stop_reason']), ('blocked_by_site', 'bot_check'))
        self.assertIn('outcome=blocked_by_site', out['next'])
        out = self.complete(answer='The site showed a robot check.', outcome='blocked_by_site')   # no requirement check needed
        self.assertEqual(json.loads(self.b.tasks.row(self.id)['result'])['outcome'], 'blocked_by_site')

    def test_blocked_by_site_with_nothing_on_record_counts_as_not_found(self):
        self.reqs()
        with self.b.db() as db:
            db.execute('UPDATE web_tasks SET steps_used=10 WHERE id=?', (self.id,))
        self.complete(answer='Blocked.', outcome='blocked_by_site', requirements_check=[{'n': 1, 'met': False, 'note': 'stopped'}])
        self.assertEqual(json.loads(self.b.tasks.row(self.id)['result'])['outcome'], 'not_found')

    def test_a_page_read_of_a_human_check_says_who_clears_it(self):
        self.human_check()
        out = self.b.call('snapshot', {'id': self.s['id']})
        self.assertIn('Never click, solve or wait it out', out['human_check']); self.assertIn('blocked_by_site', out['human_check'])


class StayOnSite(Base):
    def test_tabs_the_driver_closed_are_logged_with_the_task(self):
        self.reqs()
        run = self.p.run
        def with_ad(s, operation, **kw):
            out = run(s, operation, **kw)
            if operation == 'act' and isinstance(out, dict):
                out = {**out, 'closed_tabs': [{'host': 'ads.example-ads.com', 'why': 'advertisement'}]}
            return out
        self.p.run = with_ad
        self.assertEqual(self.step([{'kind': 'click', 'ref': 'e3'}])['status'], 'completed')
        self.assertEqual(self.events('ad_tab_closed'), [{'hosts': ['ads.example-ads.com']}])


if __name__ == '__main__':
    unittest.main()
