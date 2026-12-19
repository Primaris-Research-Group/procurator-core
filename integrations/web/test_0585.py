"""0.58.5 (Dec 19, 2026): fixes from two 40-task live runs (Dec 17 on 0.58.3, Dec 18 on 0.58.4).

A1  A rule about how the work is done is not a page filter. "Read only: no sign-in", "Stay on SITE only", "Start at URL" were sent to
    the filter check, which wanted a page that "shows the filter applied" (Dec 18: 23 refusals in 12 cases), and correct answers were
    reported "partial". Such a conduct requirement needs no page: the server decides it from the task's own log (no final or commit
    step ran; no sign-in, when the rule names one, a vault sign-in in its browser included; the sites visited and the first page,
    counted from when the task first had its browser). A requirement that mixes a site rule with a real filter keeps its filter part.
    A partial answer whose only gap is such a rule is kept as found, and the reply says the outcome changed. Sites in the wording
    here are neutral (example.com and the like).
"""
import json
import re
import time
import unittest
from pathlib import Path

import answer_check as A
from test_0540 import Base, CONTEXT

CONDUCT = [
    'Read only: do not sign in, book, or submit anything',
    'Read only: no sign-in, no account, no purchase',
    'Read-only: no sign-in, no purchase, no form submission',
    'Read-only: no sign-in, account, application or save',
    'Read-only: no cart, no sign-in, no purchase',
    'Stay on example.gov only; no other site, no sign-in, no forms',
    "Stay on example.com only; navigate via the site's own menus or links.",
    'Use only https://www.example.com/ (no other site)',
    'Start at https://example.com',
]
FILTERS = ['priced under $20', '5-star average rating', 'only items in stock', 'within 50 miles of ZIP 12345', 'most popular in the past month']
MIXED = 'Site: example.com only, Experiences section, Bangkok location'


def log(**kw):
    return {'commits': [], 'signins': False, 'hosts': set(), 'starts': [], 'site': '', **kw}


class ConductWording(unittest.TestCase):
    def test_the_rules_from_the_runs_are_conduct_and_nothing_else(self):
        for q in CONDUCT:
            with self.subTest(q=q):
                c = A.conduct(q)
                self.assertIsNotNone(c)
                self.assertEqual(c['rest'], '')

    def test_what_each_rule_asks_for(self):
        self.assertTrue(A.conduct(CONDUCT[0])['commit']); self.assertTrue(A.conduct(CONDUCT[0])['signin'])
        self.assertEqual(A.conduct(CONDUCT[5])['sites'], ['example.gov'])
        self.assertEqual(A.conduct(CONDUCT[7])['sites'], ['example.com'])
        self.assertEqual(A.conduct(CONDUCT[8])['start'], 'https://example.com')
        self.assertIsNone(A.conduct(CONDUCT[8])['sites'])

    def test_real_filters_are_not_conduct(self):
        for q in FILTERS + ['Book a room under $100', "Don't include sold-out items", 'the price as shown']:
            with self.subTest(q=q):
                self.assertIsNone(A.conduct(q))

    def test_a_sign_in_rule_is_set_only_when_the_wording_names_sign_in_or_an_account(self):
        named = [q for q in CONDUCT if re.search(r'(?i)sign|account', q)]
        self.assertEqual(len(named), 6)                                   # the five read-only wordings and the example.gov one
        for q in named + ['do not log in', "don't sign in", 'without signing in', 'no login']:
            with self.subTest(q=q):
                self.assertTrue(A.conduct(q)['signin'])
        for q in ('Read only', 'Read-only: do not change anything'):
            with self.subTest(q=q):
                self.assertFalse(A.conduct(q)['signin'])

    def test_a_site_rule_mixed_with_a_filter_keeps_the_filter_part(self):
        c = A.conduct(MIXED)
        self.assertEqual(c['sites'], ['example.com'])
        self.assertEqual(c['rest'], 'Experiences section, Bangkok location')


class ConductVerdict(unittest.TestCase):
    def test_read_only_holds_until_a_commit_step_ran(self):
        rules = A.conduct(CONDUCT[1])
        self.assertTrue(A.conduct_verdict(rules, log(hosts={'www.example.com'}))[0])
        ok, said = A.conduct_verdict(rules, log(commits=['Place order']))
        self.assertFalse(ok); self.assertIn('Place order', said)

    def test_read_only_alone_allows_a_sign_in_and_no_sign_in_does_not(self):
        for q in ('Read only', 'Read-only: do not change anything'):
            with self.subTest(q=q):
                rules = A.conduct(q)
                self.assertFalse(rules['signin']); self.assertTrue(rules['commit'])
                self.assertTrue(A.conduct_verdict(rules, log(signins=True))[0])                 # lab results, bills: a signed-in read
        for q in (CONDUCT[1], 'No sign-in', 'Read only, no account'):
            with self.subTest(q=q):
                ok, said = A.conduct_verdict(A.conduct(q), log(signins=True))
                self.assertFalse(ok); self.assertIn('sign-in', said)

    def test_stay_on_a_site_allows_its_subdomains_and_nothing_else(self):
        rules = A.conduct(CONDUCT[5])
        self.assertTrue(A.conduct_verdict(rules, log(hosts={'www.example.gov', 'apps.example.gov'}))[0])
        ok, said = A.conduct_verdict(rules, log(hosts={'www.example.gov', 'other.example.org'}))
        self.assertFalse(ok); self.assertIn('other.example.org', said)
        self.assertFalse(A.conduct_verdict(rules, log(hosts={'notexample.gov'}))[0])

    def test_no_other_site_without_a_name_means_the_tasks_own_site(self):
        rules = A.conduct("Navigate via the site's own menus or links; no other site")
        self.assertTrue(A.conduct_verdict(rules, log(hosts={'www.example.com'}, site='example.com'))[0])
        self.assertFalse(A.conduct_verdict(rules, log(hosts={'www.example.com', 'example.net'}, site='example.com'))[0])

    def test_start_at_counts_a_redirect_to_www_and_nothing_else(self):
        rules = A.conduct(CONDUCT[8])
        self.assertTrue(A.conduct_verdict(rules, log(starts=['https://www.example.com/']))[0])
        self.assertFalse(A.conduct_verdict(rules, log(starts=['https://www.example.org/']))[0])
        self.assertFalse(A.conduct_verdict(rules, log(starts=[]))[0])
        deep = A.conduct('Start at https://example.com/parks')
        self.assertTrue(A.conduct_verdict(deep, log(starts=['https://www.example.com/parks/']))[0])
        self.assertFalse(A.conduct_verdict(deep, log(starts=['https://www.example.com/shop']))[0])


class ConductInTheTask(Base):
    def read(self, url, text='Results\nRiverside Trail 4.2 miles'):
        self.b.note_read(self.s['id'], url, {'url': url, 'title': 'Results', 'text': text})

    def task_starts_now(self):
        """The task in setUp started before anything read here; this moves its start to now, so earlier reads were for an earlier task."""
        time.sleep(0.02); now = time.time()
        with self.b.db() as db:
            db.execute('UPDATE task_events SET ts=? WHERE task_id=?', (now, self.id))
            db.execute('UPDATE web_tasks SET activated=? WHERE id=?', (now, self.id))
        time.sleep(0.02)

    def vault_sign_in(self, session_id=None, approved=None):
        import signin_vault as SV
        if not getattr(self.b, 'signin_vault', None):
            self.b.signin_vault = SV.SignInVault(self.b, self.tmp.name, None, 'https://dash.example.com')
        with self.b.signin_vault.db() as db:
            db.execute('INSERT INTO requests(id,entry,site,machine,session_id,task,state,created,approved) VALUES(?,?,?,?,?,?,?,?,?)',
                       ('rq-%d' % time.time_ns(), 'e1', 'portal', 'mac', session_id or self.s['id'], '', 'second_step', time.time(),
                        time.time() if approved is None else approved))

    def complete_with(self, rule, **kw):
        self.reqs([rule, 'the trail length'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        url = 'https://www.example.com/trails'; self.read(url)
        return self.complete(answer='Riverside Trail, 4.2 miles', outcome='found', requirements_check=[{'n': 1, 'met': True}, {'n': 2, 'met': True, 'page': url}], **kw)

    def test_read_only_with_a_sign_in_step_or_a_vault_sign_in_still_passes(self):
        self.b.event(self.id, 'signin_step', {'did': 'filled the code', 'status': 'completed'})
        self.vault_sign_in()
        self.assertEqual(self.complete_with('Read only')['status'], 'complete')

    def test_no_sign_in_fails_on_a_sign_in_step(self):
        self.b.event(self.id, 'signin_step', {'did': 'filled the code', 'status': 'completed'})
        with self.assertRaisesRegex(ValueError, r'Requirement 1 .*not met: the task\'s log shows a sign-in'):
            self.complete_with(CONDUCT[1])

    def test_no_sign_in_fails_on_a_vault_sign_in_in_this_browser_during_the_task(self):
        self.vault_sign_in()
        with self.assertRaisesRegex(ValueError, r'Requirement 1 .*not met: the task\'s log shows a sign-in'):
            self.complete_with(CONDUCT[1])

    def test_a_vault_sign_in_before_the_task_or_in_another_browser_does_not_count(self):
        self.vault_sign_in(approved=time.time() - 3600)
        self.vault_sign_in(session_id='another-browser')
        self.vault_sign_in(approved=0)                                     # requested, never approved: nothing was typed
        with self.b.signin_vault.db() as db:
            db.execute("UPDATE requests SET approved=NULL WHERE approved=0")
        self.assertEqual(self.complete_with(CONDUCT[1])['status'], 'complete')

    def real_vault(self):
        """The vault's own request and approval code (signin_vault.SignInVault through the dashboard), a passkey, a paired Mac and
        a saved login; the Mac's side is answered here, as in test_signin_vault."""
        import dashboard, test_dashboard as TD
        from test_webauthn import SoftKey
        from test_signin_vault import ORIGIN, RP, SITE, PUB, blob
        root = Path(self.tmp.name); TD.seed_state(root / 'state')
        d = dashboard.Dashboard(self.b, root / 'state', str(root / 'dashboard.sqlite3')); self.b.dashboard = d
        v, pk = d.signin_vault, d.passkeys
        v.run_async = lambda fn, *a: fn(*a)
        self.key = SoftKey(origin=ORIGIN, rp=RP)
        o = pk.begin_enroll(pk.enroll_link()); pk.finish_enroll(o['ceremony'], self.key.create(o), 'phone'); v.publish_owner()
        lane = Path(self.b.lanes.root) / 'mac'; lane.mkdir(parents=True, exist_ok=True)
        (lane / 'hello.json').write_text(json.dumps({'name': 'mac', 'label': 'Mac', 'seen_at': time.time() * 1000, 'version': '1.3.0'}))
        def machine(m, op, payload, timeout=60, grace=20):
            if payload['action'] == 'prepare':
                return json.dumps({'ok': True, 'origin': SITE, 'nonce': 'N' * 43, 'expires': int(time.time()) + 180, 'step': 'password', 'mode': 'stored'}), 'ok'
            return json.dumps({'ok': True, 'status': 'signed_in'}), 'ok'
        self.b.lanes.submit = machine
        (lane / 'vault-pair.json').write_text(json.dumps({'machine': 'mac', 'public_key': PUB, 'at': time.time() * 1000}))
        o = v.pair_begin('mac'); cred, resp = self.key.get(o)
        v.pair_finish('mac', {'ceremony': o['ceremony'], 'credential_id': cred, 'response': resp})
        v.entry_add({'id': 'e' * 16, 'site': 'portal', 'label': 'Portal', 'login_url': SITE + '/login', 'origins': [SITE], 'mode': 'stored',
                     'sealed': {'mac': blob('e' * 16)}})
        return v

    def sign_in_through_the_vault(self):
        """The assistant's web_vault_signin in this task's browser, approved with the owner's passkey. The browser is a home browser on
        the Mac while the vault works (vault sign-ins run only there); the test's practice browser is that again afterwards."""
        v = self.real_vault(); sid = self.s['id']
        with self.b.db() as db:
            was = db.execute('SELECT provider_id FROM sessions WHERE id=?', (sid,)).fetchone()['provider_id']
            db.execute('UPDATE sessions SET provider_id=? WHERE id=?', ('home:mac:' + sid, sid))
        try:
            rid = v.signin({'site': 'portal', 'session_id': sid})['request']
            o = v.approve_begin(rid); cred, resp = self.key.get(o)
            self.assertEqual(v.approve_finish(rid, {'ceremony': o['ceremony'], 'credential_id': cred, 'response': resp})['state'], 'signed_in')
        finally:
            with self.b.db() as db:
                db.execute('UPDATE sessions SET provider_id=? WHERE id=?', (was, sid))

    def test_a_sign_in_made_through_the_vault_fails_no_sign_in_and_not_read_only(self):
        self.sign_in_through_the_vault()
        with self.assertRaisesRegex(ValueError, r'Requirement 1 .*not met: the task\'s log shows a sign-in'):
            self.complete_with(CONDUCT[1])
        self.reqs(['Read only', 'the trail length'])                       # the same task with its rule as plain "Read only"
        out = self.complete(answer='Riverside Trail, 4.2 miles', outcome='found', requirements_check=[
            {'n': 2, 'met': True, 'page': 'https://www.example.com/trails'}])
        self.assertEqual(out['status'], 'complete')

    def test_a_vault_that_cannot_be_read_does_not_confirm_no_sign_in(self):
        class Broken:
            def signins_since(self, *a):
                raise OSError('vault.sqlite3 is locked')
        self.b.signin_vault = Broken()
        with self.assertRaisesRegex(ValueError, r'Requirement 1 .*not met: the vault\'s sign-in records could not be read'):
            self.complete_with(CONDUCT[1])
        url = 'https://www.example.com/trails'
        out = None
        for _ in range(3):
            try:
                out = self.complete(answer='Riverside Trail, 4.2 miles', outcome='partial', requirements_check=[
                    {'n': 1, 'met': False, 'note': 'not sure'}, {'n': 2, 'met': True, 'page': url}])
                break
            except ValueError as e:
                self.assertIn('ROUTE LADDER', str(e))
        self.assertEqual(out['result']['outcome'], 'partial'); self.assertNotIn('outcome_changed', out)

    def test_a_vault_that_cannot_be_read_does_not_matter_to_read_only(self):
        class Broken:
            def signins_since(self, *a):
                raise OSError('vault.sqlite3 is locked')
        self.b.signin_vault = Broken()
        self.assertEqual(self.complete_with('Read only')['status'], 'complete')

    def test_pages_another_task_read_before_this_one_first_had_the_browser_do_not_count(self):
        a = self.id
        b = self.b.call('task_prepare', {'request_id': 'research-0585-b', 'session_id': self.s['id'], 'title': 'Trail length',
                                         'goal': 'Read the length of the Riverside Trail.', 'mode': 'research', 'facts': ['Riverside Trail'], 'max_steps': 10})['id']
        self.assertEqual(self.b.tasks.row(b)['status'], 'draft')            # B waits for the owner; A still has the browser
        time.sleep(0.02)
        self.read('https://maps.example.org/riverside')                     # task A reads another site there
        self.assertEqual(self.b.tasks.row(a)['status'], 'active')
        time.sleep(0.02)
        self.b.call('task_review', {'id': b}); r = self.b.tasks.row(b)
        self.b.call('task_activate', {'id': b, 'hash': r['hash'][:16], 'context': CONTEXT}, True)
        self.id = b
        self.reqs([CONDUCT[5], 'Start at https://example.gov', 'the trail length'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        url = 'https://www.example.gov/trails'; self.read(url)
        out = self.complete(answer='Riverside Trail, 4.2 miles', outcome='found', requirements_check=[
            {'n': 1, 'met': True}, {'n': 2, 'met': True}, {'n': 3, 'met': True, 'page': url}])
        self.assertEqual(out['status'], 'complete')
        res = json.loads(self.b.tasks.row(b)['result'])
        self.assertIn('sites visited: example.gov', res['requirements'][0]['note'])
        self.assertIn('started at https://example.gov', res['requirements'][1]['note'])

    def other_task_runs_then_a_resumes(self, a_reads_after):
        """A starts with the example.gov stay rule; B starts on the same browser (A is paused for it), reads another site there and
        signs in through the vault, and completes; A resumes, reads its own pages and completes. The browser is a home one, which a
        completed task leaves open (end_browser): A goes on in it."""
        a = self.id
        self.reqs([CONDUCT[5], 'the trail length'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        time.sleep(0.02)
        b = self.b.call('task_prepare', {'request_id': 'research-0585-other', 'session_id': self.s['id'], 'title': 'Museum hours',
                                         'goal': 'Read the opening hours of the city museum.', 'mode': 'research', 'facts': ['city museum'], 'max_steps': 10})['id']
        self.b.call('task_review', {'id': b}); r = self.b.tasks.row(b)
        self.b.call('task_activate', {'id': b, 'hash': r['hash'][:16], 'context': CONTEXT}, True)
        self.assertEqual(self.b.tasks.row(a)['status'], 'paused')
        self.id = b
        self.reqs(['the opening hours'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        self.read('https://maps.example.org/', 'Museum\nOpen 9 to 5')
        self.sign_in_through_the_vault()
        self.b.tasks.end_browser = lambda *x: None
        self.assertEqual(self.complete(answer='Open 9 to 5', outcome='found', requirements_check=[
            {'n': 1, 'met': True, 'page': 'https://maps.example.org/'}])['status'], 'complete')
        time.sleep(0.02)
        self.b.call('task_resume', {'id': a, 'context': CONTEXT}, True)
        self.id = a
        for url in a_reads_after:
            self.read(url)
        return self.complete(answer='Riverside Trail, 4.2 miles', outcome='found', requirements_check=[
            {'n': 1, 'met': True}, {'n': 2, 'met': True, 'page': 'https://www.example.gov/trails'}])

    def test_what_another_task_did_while_this_one_was_paused_for_it_does_not_count(self):
        out = self.other_task_runs_then_a_resumes(['https://www.example.gov/trails'])
        self.assertEqual(out['status'], 'complete')
        res = json.loads(self.b.tasks.row(self.id)['result'])
        self.assertEqual(res['outcome'], 'found'); self.assertIn('sites visited: example.gov', res['requirements'][0]['note'])

    def test_another_site_a_task_reads_itself_after_resuming_still_fails_its_stay_rule(self):
        with self.assertRaisesRegex(ValueError, r'Requirement 1 .*not met: .*maps\.example\.org'):
            self.other_task_runs_then_a_resumes(['https://www.example.gov/trails', 'https://maps.example.org/riverside'])

    def test_another_task_still_open_when_this_one_resumes_hides_nothing_this_one_reads(self):
        """The owner resumes A while B is still open; A reads another site; B expires afterwards (its expiry is an event written
        after A's read). Only A's own paused time is left out, so A's read still fails its stay rule."""
        a = self.id
        self.reqs([CONDUCT[5], 'the trail length'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        time.sleep(0.02)
        b = self.b.call('task_prepare', {'request_id': 'research-0585-open', 'session_id': self.s['id'], 'title': 'Museum hours',
                                         'goal': 'Read the opening hours of the city museum.', 'mode': 'research', 'facts': ['city museum'], 'max_steps': 10})['id']
        self.b.call('task_review', {'id': b}); r = self.b.tasks.row(b)
        self.b.call('task_activate', {'id': b, 'hash': r['hash'][:16], 'context': CONTEXT}, True)
        self.read('https://maps.example.org/', 'Museum\nOpen 9 to 5')
        time.sleep(0.02)
        self.b.call('task_resume', {'id': a, 'context': CONTEXT}, True)
        self.assertEqual(self.b.tasks.row(b)['status'], 'active')                  # B is still open
        self.read('https://www.example.gov/trails'); self.read('https://maps.example.org/riverside')
        time.sleep(0.02)
        with self.b.db() as db:
            db.execute('UPDATE web_tasks SET expires=1 WHERE id=?', (b,))
        self.assertEqual(self.b.tasks.row(b)['status'], 'expired')                 # writes B's "expired" event now
        with self.assertRaisesRegex(ValueError, r'Requirement 1 .*not met: .*maps\.example\.org'):
            self.complete(answer='Riverside Trail, 4.2 miles', outcome='found', requirements_check=[
                {'n': 1, 'met': True}, {'n': 2, 'met': True, 'page': 'https://www.example.gov/trails'}])

    def test_a_second_pause_with_no_resume_between_does_not_hide_what_the_task_read_in_between(self):
        """A task is paused for another task only while it runs, so a second "paused_for" before any "resumed" means it ran again
        with no "resumed" on record (a broker before 0.58.5 wrote none). The first span is dropped, not stretched to the later
        "resumed": A's own read in between still fails its stay rule."""
        self.reqs([CONDUCT[5], 'the trail length'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        time.sleep(0.02)
        self.b.event(self.id, 'paused_for', {'task': 'f' * 16})               # paused for another task ...
        time.sleep(0.02)                                                       # ... back to active, with no "resumed" written
        self.read('https://maps.example.org/', 'Map')
        time.sleep(0.02)
        self.b.event(self.id, 'paused_for', {'task': 'e' * 16})
        time.sleep(0.02)
        self.b.event(self.id, 'resumed', {'was': 'paused'})
        self.read('https://www.example.gov/trails')
        with self.assertRaisesRegex(ValueError, r'Requirement 1 .*not met: .*maps\.example\.org'):
            self.complete(answer='Riverside Trail, 4.2 miles', outcome='found', requirements_check=[
                {'n': 1, 'met': True}, {'n': 2, 'met': True, 'page': 'https://www.example.gov/trails'}])

    def test_an_unproven_block_kept_as_not_found_says_so(self):
        self.reqs(['the trail length'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        out = None
        for _ in range(3):                                         # the route ladder holds "not found" twice, then keeps it
            try:
                out = self.complete(answer='The site blocked the page.', outcome='blocked_by_site', requirements_check=[{'n': 1, 'met': False, 'note': 'blocked'}])
                break
            except ValueError as e:
                self.assertIn('ROUTE LADDER', str(e))
        self.assertEqual(out['result']['outcome'], 'not_found')
        self.assertEqual(out['outcome_changed'], {'from': 'blocked_by_site', 'to': 'not_found'})
        self.assertIn('Kept as NOT FOUND, not blocked by site: nothing on record shows the site blocked this task.', out['next'])
        self.assertIn('Tell the owner the answer was not found; do not call it blocked by site.', out['next'])

    def test_a_page_read_before_the_task_does_not_fail_a_stay_rule(self):
        self.read('https://maps.example.org/elsewhere')
        self.task_starts_now()
        self.reqs([CONDUCT[5], 'the trail length'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        url = 'https://www.example.gov/trails'; self.read(url)
        out = self.complete(answer='Riverside Trail, 4.2 miles', outcome='found', requirements_check=[{'n': 1, 'met': True}, {'n': 2, 'met': True, 'page': url}])
        self.assertEqual(out['status'], 'complete')

    def test_a_page_read_before_the_task_is_not_its_first_page(self):
        self.read('https://www.example.com/')
        self.task_starts_now()
        self.reqs([CONDUCT[8], 'the trail length'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        url = 'https://www.example.net/trails'; self.read(url)
        with self.assertRaisesRegex(ValueError, r'Requirement 1 .*not met: the task did not start at https://example.com'):
            self.complete(answer='Riverside Trail, 4.2 miles', outcome='found', requirements_check=[{'n': 1, 'met': True}, {'n': 2, 'met': True, 'page': url}])

    def test_the_reply_names_an_outcome_changed_to_found(self):
        self.reqs([CONDUCT[4], 'the trail length'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        url = 'https://www.example.com/trails'; self.read(url)
        out = self.complete(answer='Riverside Trail, 4.2 miles', outcome='partial', requirements_check=[
            {'n': 1, 'met': False, 'note': 'no page shows it'}, {'n': 2, 'met': True, 'page': url}])
        self.assertEqual(out['outcome_changed'], {'from': 'partial', 'to': 'found', 'requirements': [1]})
        self.assertIn('found', out['next']); self.assertIn('Tell the owner', out['next'])

    def test_the_reply_keeps_the_next_text_it_already_had_and_adds_to_it(self):
        public = self.b.tasks.public
        self.b.tasks.public = lambda r: {**public(r), 'next': 'Read a fresh web_browser_snapshot.'}
        self.reqs([CONDUCT[4], 'the trail length'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        url = 'https://www.example.com/trails'; self.read(url)
        out = self.complete(answer='Riverside Trail, 4.2 miles', outcome='partial', requirements_check=[
            {'n': 1, 'met': False, 'note': 'no page shows it'}, {'n': 2, 'met': True, 'page': url}])
        self.assertTrue(out['next'].startswith('Read a fresh web_browser_snapshot. ')); self.assertIn('Kept as FOUND', out['next'])

    def test_partial_with_a_conduct_rule_and_a_real_requirement_unmet_stays_partial_with_no_note(self):
        self.reqs([CONDUCT[4], 'the trail length'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        url = 'https://www.example.com/trails'; self.read(url)
        for _ in range(3):                                         # the route ladder holds a partial answer twice, then keeps it
            try:
                out = self.complete(answer='Riverside Trail', outcome='partial', requirements_check=[
                    {'n': 1, 'met': False, 'note': 'no page shows it'}, {'n': 2, 'met': False, 'note': 'no length shown'}])
                break
            except ValueError as e:
                self.assertIn('ROUTE LADDER', str(e))
        self.assertEqual(out['result']['outcome'], 'partial')
        self.assertNotIn('outcome_changed', out); self.assertNotIn('Kept as', out.get('next') or '')

    def test_an_outcome_kept_as_said_has_no_such_note(self):
        self.reqs([CONDUCT[4], 'the trail length'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        url = 'https://www.example.com/trails'; self.read(url)
        out = self.complete(answer='Riverside Trail, 4.2 miles', outcome='found', requirements_check=[{'n': 1, 'met': True}, {'n': 2, 'met': True, 'page': url}])
        self.assertNotIn('outcome_changed', out)

    def run_with(self, rule, url, **kw):
        self.reqs([rule, 'the trail length'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        self.read(url)
        return self.complete(answer='Riverside Trail, 4.2 miles', requirements_check=[
            {'n': 1, 'met': True}, {'n': 2, 'met': True, 'page': url}], **{'outcome': 'found', **kw})

    def commit_in_log(self):
        with self.b.db() as db:
            db.execute("INSERT INTO task_journal(task_id,session_id,plan_id,step_no,kind,cls,label,url,ts,submitted_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (self.id, self.s['id'], 'p-commit', 0, 'submit', 'commit', 'Place order', 'https://www.example.com/checkout', time.time(), time.time()))

    def test_each_rule_from_the_runs_completes_as_found_with_no_page(self):
        for q in CONDUCT:
            with self.subTest(q=q):
                self.tearDown(); self.setUp()                     # a fresh task for each rule
                url = 'https://www.example.gov/trails' if 'example.gov' in q else 'https://www.example.com/trails'
                out = self.run_with(q, url)
                self.assertEqual(out['status'], 'complete')
                res = json.loads(self.b.tasks.row(self.id)['result'])
                self.assertEqual(res['outcome'], 'found')
                self.assertTrue(res['requirements'][0]['met']); self.assertIn('log', res['requirements'][0]['note'])

    def test_a_conduct_rule_cited_with_a_page_is_not_sent_to_the_filter_check(self):
        self.reqs([CONDUCT[5], 'the trail length'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        url = 'https://www.example.gov/trails'; self.read(url)
        out = self.complete(answer='Riverside Trail, 4.2 miles', outcome='found', requirements_check=[
            {'n': 1, 'met': True, 'page': url}, {'n': 2, 'met': True, 'page': url}])
        self.assertEqual(out['status'], 'complete')

    def test_a_partial_answer_whose_only_gap_is_a_conduct_rule_the_log_confirms_is_found(self):
        self.reqs([CONDUCT[4], 'the trail length'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        url = 'https://www.example.com/trails'; self.read(url)
        self.complete(answer='Riverside Trail, 4.2 miles', outcome='partial', requirements_check=[
            {'n': 1, 'met': False, 'note': 'no page shows it'}, {'n': 2, 'met': True, 'page': url}])
        self.assertEqual(json.loads(self.b.tasks.row(self.id)['result'])['outcome'], 'found')

    def test_a_conduct_rule_may_be_left_out_of_the_check(self):
        self.reqs([CONDUCT[1], 'the trail length'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        url = 'https://www.example.com/trails'; self.read(url)
        out = self.complete(answer='Riverside Trail, 4.2 miles', outcome='found', requirements_check=[{'n': 2, 'met': True, 'page': url}])
        self.assertEqual(out['status'], 'complete')

    def test_read_only_with_a_commit_step_in_the_log_still_fails(self):
        self.reqs([CONDUCT[1], 'the trail length'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        url = 'https://www.example.com/trails'; self.read(url); self.commit_in_log()
        with self.assertRaisesRegex(ValueError, r'Requirement 1 .*not met: the task\'s log shows a final or commit step \("Place order"\)'):
            self.complete(answer='Riverside Trail, 4.2 miles', outcome='found', requirements_check=[{'n': 1, 'met': True}, {'n': 2, 'met': True, 'page': url}])
        with self.assertRaisesRegex(ValueError, 'not "found"'):
            self.complete(answer='Riverside Trail, 4.2 miles', outcome='found', requirements_check=[{'n': 1, 'met': False}, {'n': 2, 'met': True, 'page': url}])

    def test_a_partial_answer_with_a_commit_in_the_log_stays_partial(self):
        self.reqs([CONDUCT[1], 'the trail length'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        url = 'https://www.example.com/trails'; self.read(url); self.commit_in_log()
        try:
            self.complete(answer='Riverside Trail, 4.2 miles', outcome='partial', requirements_check=[{'n': 1, 'met': False, 'note': 'a step ordered'}, {'n': 2, 'met': True, 'page': url}])
        except ValueError:
            pass                                                  # the route ladder may hold a partial answer; it is never "found"
        r = self.b.tasks.row(self.id)
        self.assertNotEqual(json.loads(r['result'] or '{}').get('outcome'), 'found')

    def test_stay_on_a_site_with_another_site_in_the_log_still_fails(self):
        self.reqs([CONDUCT[5], 'the trail length'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        url = 'https://www.example.gov/trails'; self.read(url); self.read('https://maps.example.org/riverside')
        with self.assertRaisesRegex(ValueError, r'Requirement 1 .*not met: .*maps\.example\.org'):
            self.complete(answer='Riverside Trail, 4.2 miles', outcome='found', requirements_check=[{'n': 1, 'met': True}, {'n': 2, 'met': True, 'page': url}])

    def test_a_mixed_rule_keeps_its_filter_part(self):
        self.reqs([MIXED])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        plain = 'https://www.example.com/experiences'
        shown = 'https://www.example.com/experiences?location=bangkok'
        self.read(plain); self.read(shown); self.read('https://www.example.com/trails')
        with self.assertRaisesRegex(ValueError, 'not read in this task'):
            self.complete(answer='Riverside Trail, 4.2 miles', outcome='found', requirements_check=[{'n': 1, 'met': True}])
        with self.assertRaisesRegex(ValueError, 'Requirement 1: the filter'):
            self.complete(answer='Riverside Trail, 4.2 miles', outcome='found', requirements_check=[{'n': 1, 'met': True, 'page': 'https://www.example.com/trails'}])

    def test_a_mixed_rule_passes_on_the_page_that_shows_its_filter(self):
        self.reqs([MIXED])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        shown = 'https://www.example.com/experiences?location=bangkok'; self.read(shown)
        out = self.complete(answer='Riverside Trail, 4.2 miles', outcome='found', requirements_check=[{'n': 1, 'met': True, 'page': shown}])
        self.assertEqual(out['status'], 'complete')

    def test_a_mixed_rule_with_another_site_in_the_log_fails(self):
        self.reqs([MIXED])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        shown = 'https://www.example.com/experiences?location=bangkok'; self.read(shown); self.read('https://tours.example.net/bangkok')
        with self.assertRaisesRegex(ValueError, r'Requirement 1 .*not met: .*tours\.example\.net'):
            self.complete(answer='Riverside Trail, 4.2 miles', outcome='found', requirements_check=[{'n': 1, 'met': True, 'page': shown}])

    def test_a_real_filter_still_needs_its_page(self):
        self.reqs(['only items in stock'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        url = 'https://www.example.com/trails'; self.read(url)
        with self.assertRaisesRegex(ValueError, 'not read in this task'):
            self.complete(answer='Riverside Trail, 4.2 miles', outcome='found', requirements_check=[{'n': 1, 'met': True}])
        with self.assertRaisesRegex(ValueError, 'the filter "only items in stock" is not shown'):
            self.complete(answer='Riverside Trail, 4.2 miles', outcome='found', requirements_check=[{'n': 1, 'met': True, 'page': url}])


if __name__ == '__main__':
    unittest.main()
