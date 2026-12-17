"""0.56.0: the dashboard review against the live box and the provider consoles (Dec 2).

Usage: cost now includes the list-price estimate for models whose cost the gateway does not report (GPT-6.1 Terra, GPT-6.2 Sol),
the daily budget counts it, models are split per day from by_model, and background tasks, browser tasks and tests are their own
sources. Machines: a worker older than this server's is flagged; an offline machine's last report is not shown as current; code
builders only on PROCURATOR-X. Accounts and Setup: mailboxes connected with the console scripts (the mail service's status) are
shown. The attention inbox is structured, includes tasks that need the owner, and is served as GET /api/attention.
"""
import json
import os
import socketserver
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import addons as ADD
import dashboard
import dashboard_agents
from broker import Broker, QUIET_ACTIONS
from dashboard import Dashboard
from test_dashboard import Provider, seed_state


def usage_doc(today):
    return {'version': 1, 'days': {
        # written by 0.56.0's meter: per-model buckets, an estimate for Terra, the new sources
        today: {'total': {'calls': 6, 'input': 3000, 'output': 900, 'cacheRead': 200000, 'cacheWrite': 40000, 'cost': 0.5, 'est': 0.2},
                'by': {'chat': {'calls': 2, 'input': 1000, 'output': 300, 'cacheRead': 60000, 'cacheWrite': 10000, 'cost': 0, 'est': 0.2},
                       'tasks': {'calls': 3, 'input': 1500, 'output': 500, 'cacheRead': 120000, 'cacheWrite': 25000, 'cost': 0.4},
                       'browser': {'calls': 1, 'input': 500, 'output': 100, 'cacheRead': 20000, 'cacheWrite': 5000, 'cost': 0.1}},
                'by_model': {'gpt-6.1-terra': {'calls': 2, 'input': 1000, 'output': 300, 'cacheRead': 60000, 'cacheWrite': 10000, 'cost': 0, 'est': 0.2},
                             'claude-sonnet-5-5': {'calls': 4, 'input': 2000, 'output': 600, 'cacheRead': 140000, 'cacheWrite': 30000, 'cost': 0.5}},
                'model': 'claude-sonnet-5-5'},
        # written before 0.56.0: no by_model (shown under the day's last model, and the page says so)
        '2000-01-01': {'total': {'calls': 1, 'input': 1, 'output': 1, 'cacheRead': 0, 'cacheWrite': 0, 'cost': 0}, 'model': 'gpt-6.1-terra'}}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.b = Broker(self.root / 'browser.sqlite3', Provider())
        seed_state(self.root / 'state')
        self.dash = Dashboard(self.b, self.root / 'state', str(self.root / 'dashboard.sqlite3'))
        self.dash.MAIL_SOCKET = self.root / 'no-mail.sock'

    def write_usage(self, doc):
        (self.root / 'state' / 'procurator-admin' / 'usage.json').write_text(json.dumps(doc))

    def hello(self, name, **kw):
        d = self.b.lanes.root / name
        d.mkdir(parents=True, exist_ok=True)
        h = {'name': name, 'label': kw.pop('label', 'Home PC' if name == 'home' else 'Mac'), 'version': kw.pop('version', '1.7.18+44397e63'),
             'chrome': 'Google Chrome 157', 'headed': True, 'profiles': [{'name': 'leaveco', 'ready': True}], 'sessions': ['bc977aa9c3f0422b'], 'vitals': {'load1': 0.2},
             'vault': True, 'seen_at': kw.pop('seen_at', time.time() * 1000)}
        h.update(kw)
        (d / 'hello.json').write_text(json.dumps(h))


class UsageTests(Base):
    def test_cost_includes_the_estimate_and_the_daily_budget_counts_it(self):
        today = dashboard.day_key(time.time())
        self.write_usage(usage_doc(today))
        u = self.dash.usage(14)
        self.assertAlmostEqual(u['today']['spend'], 0.7)
        self.assertTrue(u['estimated'])
        self.dash.sessions.set('daily_budget_usd', 1.0)
        self.assertAlmostEqual(self.dash.daily_budget_state(u)['spent_today'], 0.7)   # before 0.56.0: 0.5 (the estimate was dropped)
        page = self.dash.page_overview()
        self.assertIn('data-key="usage.today.spend"', page)
        self.assertIn('$0.70', page)
        self.assertIn('includes an estimate from list prices', page)

    def test_models_come_from_by_model_and_old_days_are_marked(self):
        today = dashboard.day_key(time.time())
        doc = usage_doc(today)
        doc['days'][dashboard.day_key(time.time() - 86400)] = doc['days'].pop('2000-01-01')
        self.write_usage(doc)
        u = self.dash.usage(14)
        self.assertEqual(set(u['by_model']), {'gpt-6.1-terra', 'claude-sonnet-5-5'})
        self.assertEqual(u['by_model']['claude-sonnet-5-5']['calls'], 4)
        self.assertEqual(u['by_model']['gpt-6.1-terra']['calls'], 3)          # 2 today + 1 from the old day, under its last model
        self.assertEqual(u['model_days_approx'], 1)
        self.assertEqual(u['models']['claude-sonnet-5-5'], 2000 + 140000 + 30000 + 600)   # cached tokens count (they were left out)
        page = self.dash.page_usage()
        self.assertIn('recorded before the per-model split', page)
        self.assertIn('In (with cache)', page)

    def test_sources_and_csv(self):
        self.write_usage(usage_doc(dashboard.day_key(time.time())))
        page = self.dash.page_usage()
        for name in ('Background tasks', 'Browser tasks', 'Your chat'):
            self.assertIn(name, page)
        csv = self.dash.usage_csv(3).splitlines()
        head = csv[0].split(',')
        self.assertEqual(head[:12], ['day', 'model_replies', 'tokens_in', 'tokens_cached', 'tokens_out', 'cost_usd', 'build_cost_usd', 'chat_cost', 'missions_cost', 'phone_cost', 'other_cost', 'model'])
        self.assertEqual(head[12:14], ['estimated_usd', 'total_usd'])
        last = dict(zip(head, csv[-1].split(',')))
        self.assertEqual(last['cost_usd'], '0.5000'); self.assertEqual(last['estimated_usd'], '0.2000'); self.assertEqual(last['tasks_total'], '0.4000')


class MachineTests(Base):
    def test_worker_state(self):
        exp = {'version': '1.7.25', 'driver': '0cac4dbb'}
        self.assertEqual(Dashboard.worker_state('1.7.25+0cac4dbb', exp), 'current')
        self.assertEqual(Dashboard.worker_state('1.7.25', exp), 'current')
        self.assertEqual(Dashboard.worker_state('1.7.18+44397e63', exp), 'update')
        self.assertEqual(Dashboard.worker_state('1.7.25+deadbeef', exp), 'update')   # same version, another driver
        self.assertEqual(Dashboard.worker_state('', exp), 'unknown')
        self.assertEqual(Dashboard.worker_state('1.7.25', None), 'unknown')

    def setUp(self):
        super().setUp()
        # The server runs its tests on a copy without integrations/browser-worker (0.55.1); there is nothing to compare with.
        if not (Dashboard.WORKER_FILE.exists() and Dashboard.RUNNER_FILE.exists()) and self._testMethodName in ('test_expected_worker_is_what_this_tree_ships', 'test_machines_say_what_needs_doing_and_hide_stale_state'):
            self.skipTest('browser-worker not in this copy')

    def test_expected_worker_is_what_this_tree_ships(self):
        e = self.dash.expected_worker()
        self.assertRegex(e['version'], r'^\d+\.\d+\.\d+$'); self.assertRegex(e['driver'], r'^[0-9a-f]{8}$')

    def test_machines_say_what_needs_doing_and_hide_stale_state(self):
        exp = self.dash.expected_worker()
        self.hello('home', version='1.7.18+44397e63')
        self.hello('mac', version='%s+%s' % (exp['version'], exp['driver']), seen_at=time.time() * 1000 - 3600e3)
        ms = {m['name']: m for m in self.dash.browser_machines()}
        self.assertEqual(ms['home']['worker'], 'update'); self.assertEqual(ms['mac']['worker'], 'current')
        self.assertFalse(ms['mac']['online']); self.assertEqual(ms['mac']['sessions'], [])      # an offline machine's browsers are unknown
        self.assertEqual(ms['mac']['order'], 1); self.assertEqual(ms['home']['order'], 2)      # the default order: Mac first
        page = self.dash.page_machines()
        self.assertIn('update needed', page); self.assertIn('this server ships ' + exp['version'], page)
        self.assertIn('unknown while offline', page); self.assertNotIn('62e931bf', page)
        self.assertIn('Browser · PC', page); self.assertIn('Browser · Mac', page)
        card = self.dash.machines_card()
        self.assertIn('1 / 2 online', card); self.assertIn('PC: the worker is older than this server', card)

    def test_code_builders_only_on_procurator_x(self):
        with mock.patch.object(ADD, 'has', lambda a: False):
            self.assertNotIn('Code builder', self.dash.page_machines())
            self.assertNotIn('Code builders', self.dash.page_overview())
        with mock.patch.object(ADD, 'has', lambda a: True):
            self.assertIn('Code builder · Windows PC', self.dash.page_machines())


class FakeMail:
    def __init__(self, path, result):
        class H(socketserver.StreamRequestHandler):
            def handle(h):
                req = json.loads(h.rfile.readline())
                assert req['action'] == 'status'
                h.wfile.write(json.dumps({'ok': True, 'result': result}).encode() + b'\n')
        self.server = socketserver.ThreadingUnixStreamServer(str(path), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


class AccountTests(Base):
    STATUS = {'accounts': {'gmail': 'someone@gmail.example', 'icloud': 'owner@icloud.example'}, 'assistant_address': 'helper@example.com (send ready)',
              'gmail_send_authorized': True, 'gmail_modify_authorized': True, 'google_calendar_tasks_authorized': True,
              'icloud_connected': True, 'icloud_send_enabled': True, 'icloud_native_drafts_enabled': True}

    def test_mailboxes_connected_on_the_server_are_shown(self):
        sock = self.root / 'mail.sock'
        fake = FakeMail(sock, self.STATUS); self.addCleanup(fake.server.shutdown)
        self.dash.MAIL_SOCKET = sock
        sa = self.dash.server_accounts()
        self.assertEqual([a['provider'] for a in sa['accounts']], ['gmail', 'icloud'])
        self.assertEqual(sa['accounts'][1]['email'], 'address not set')        # the mail service's placeholder is not shown as an address
        page = self.dash.page_accounts()
        self.assertIn('Connected on this server', page); self.assertIn('someone@gmail.example', page)
        self.assertNotIn('No Google account connected yet', page); self.assertNotIn('No Apple account connected yet', page)
        setup = self.dash.page_setup()          # 0.57.4: the Install Manager's guide (setup_guide.py) reads the same mail service
        self.assertIn('id="setup-email"><b>Email</b> <span class="chip done ready">done</span>', setup)
        self.assertIn('someone@gmail.example (gmail).', setup)        # the placeholder iCloud address is not shown
        self.assertIn('Signed in with Google', setup)

    def test_a_silent_mail_service_is_said_not_guessed(self):
        self.assertIsNone(self.dash.mail_status())
        self.assertIn('did not answer', self.dash.page_accounts())
        self.assertIn('No Google account connected yet', self.dash.page_accounts())


class AttentionTests(Base):
    def test_tasks_that_need_the_owner_and_machines_to_update(self):
        old = time.time() - 9 * 86400
        self.b.work.put({'id': 'T-20', 'n': 20, 'kind': 'job', 'status': 'needs_owner', 'title': 'Continue research', 'created_ms': old * 1000})
        self.b.work.put({'id': 'T-21', 'n': 21, 'kind': 'job', 'status': 'done', 'title': 'Finished'})
        self.hello('home', version='1.0.0')
        items = self.dash.attention_items()
        if self.dash.expected_worker() is None:        # a server-style copy without browser-worker: no machine item to expect
            items.append({'id': 'machine:home', 'blocking': False})
        ids = [i['id'] for i in items]
        self.assertIn('task:T-20', ids); self.assertNotIn('task:T-21', ids); self.assertIn('machine:home', ids)
        self.assertLess(ids.index('task:T-20'), ids.index('machine:home'))       # blocking first
        html = self.dash.attention_html()
        self.assertNotIn(' hidden', html[:120]); self.assertIn('Needs your attention (', html); self.assertIn('data-post="/tasks/T-20/close"', html)   # 0.57.6: Close, not /jobcancel
        self.assertNotIn('Nothing is waiting for you', self.dash.page_overview())

    def test_empty_inbox_and_api_shape(self):
        self.assertTrue(' hidden' in self.dash.attention_html()[:120])
        self.assertIn('Nothing is waiting for you', self.dash.page_overview())
        r = self.dash.api('GET', 'attention', {}, None)
        self.assertEqual((r['count'], r['blocking'], r['items']), (0, 0, []))

    def test_add_on_items_are_validated_and_sourced(self):
        def x_items():
            return [{'id': 'merge:pkg-1', 'kind': 'merge_review', 'title': 'Merge review: pkg-1', 'href': '/builds/0123456789abcdef', 'blocking': True, 'secret': 'never'},
                    {'title': 'no id: dropped'}]
        self.dash.x_items = x_items
        with mock.patch.object(ADD, 'dashboard_hooks', lambda kind: ['x_items'] if kind == 'attention_items' else []):
            items = self.dash.attention_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]['source'], 'x_items'); self.assertNotIn('secret', items[0])
        self.assertIn('attention_items', ADD.HOOKS)


class XReadiness(Base):
    """What PROCURATOR-X builds on (build-plans/PROCURATOR_X_SUITE_BUILD_PLAN.md §8.1, §14): one inbox with what an item holds up and
    the choices, and one event stream (cursor, SSE) that an add-on writes to under its own id."""
    def test_inbox_items_say_what_they_hold_up_and_the_choices(self):
        self.dash.x_items = lambda: [{'id': 'plan:p1:r3', 'kind': 'plan_review', 'title': 'Approve plan p1, revision 3', 'href': '/x/plans/p1', 'blocking': True,
                                      'blocks': ['WP-1', 'WP-2'], 'choices': ['Approve: two packages start', 'Amend: work waits']}]
        with mock.patch.object(ADD, 'dashboard_hooks', lambda kind: ['x_items'] if kind == 'attention_items' else []):
            html = self.dash.attention_html()
            r = self.dash.api('GET', 'attention', {}, None)
        self.assertIn('Holds up: WP-1, WP-2', html); self.assertIn('Choices: Approve: two packages start · Amend: work waits', html)
        self.assertEqual(r['items'][0]['blocks'], ['WP-1', 'WP-2'])

    def test_an_add_on_writes_state_changes_to_the_one_stream(self):
        import stream
        with mock.patch.object(ADD, 'INSTALLED', [{'id': 'x'}]):
            eid = self.b.stream.emit('x', 'state_change', 'plan p1 revision 3 approved')
        ev = self.b.stream.since(eid - 1)[0]
        self.assertEqual((ev['source'], ev['kind']), ('x', 'state_change'))
        with mock.patch.object(ADD, 'INSTALLED', []):
            with self.assertRaises(ValueError):
                self.b.stream.emit('x', 'state_change', 'no add-on, no source')


class SmallerFixes(Base):
    def test_quiet_polling_and_eastern_times(self):
        for a in ('site_signin_events', 'health_policy', 'recall_context', 'mission_due', 'activity_upcoming_push'):
            self.assertIn(a, QUIET_ACTIONS)
        self.b.stream.emit('web', 'tool', 'web read example.com')
        with mock.patch.object(dashboard, 'EASTERN', dashboard.dt.timezone(dashboard.dt.timedelta(hours=-5))):
            page = self.dash.page_live()
        ts = self.b.stream.recent(1)[0]['ts']
        self.assertIn(dashboard.dt.datetime.fromtimestamp(ts, dashboard.dt.timezone(dashboard.dt.timedelta(hours=-5))).strftime('%H:%M:%S'), page)

    def test_the_tab_strip_wraps(self):
        import dashboard_assets as A
        self.assertIn('nav.strip{flex-wrap:wrap', A.CSS)

    def test_task_age_and_models_missing_a_key(self):
        now = time.time()
        self.assertIn('waiting since 9 days ago: answer it, or close it once it is handled', self.dash.task_age({'id': 'T-20', 'status': 'needs_owner', 'updated': now - 9 * 86400}))
        self.assertEqual(self.dash.task_age({'id': 'T-1', 'status': 'running', 'updated': now - 60}), '')
        with mock.patch.dict(os.environ, {'GEMINI_API_KEY': ''}):
            import agent_profiles as AP
            missing = self.dash.models_missing_keys(AP.models())
        self.assertTrue(all(v == 'GEMINI_API_KEY' for v in missing.values()))


if __name__ == '__main__':
    unittest.main()
