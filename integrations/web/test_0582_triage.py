"""0.58.2 (Dec 16, 2026): fixes from the triage of the owner's job-site, onboarding, profile picture and contracting-site afternoon
(the Dec 16 triage notes): H2 one errand no longer cancels
another's task on the same browser; M1 no shopping wording or "Total on page" on an errand that can spend nothing; M2 a file field
named by the text next to it; H3 task words do not find a matter."""
import json
import unittest

import task_policy as TP
from broker import Broker
from task_controller import same_errand
from test_0561 import Base
from test_tasks import CONTEXT

CHAT = CONTEXT
TASK_SESSION = {**CONTEXT, 'sessionKey': 'agent:main:deepwork-132-l1'}


class OneErrandDoesNotCancelAnother(Base):
    def make(self, rid, title, context=CHAT, activate=True):
        t = self.b.call('task_prepare', {'request_id': rid, 'session_id': self.sid, 'title': title, 'mode': 'autonomous',
                                         'goal': title + '. Stop before anything final.'})
        sent = len(self.p.messages); self.b.call('task_review', {'id': t['id'], 'runtime_context': context})
        card = self.p.messages[sent]
        if activate:
            self.b.call('task_activate', {'id': t['id'], 'hash': self.b.tasks.row(t['id'])['hash'][:16], 'context': context}, True)
        return t['id'], card

    def status(self, t): return self.b.tasks.row(t)['status']

    def test_a_task_waiting_for_the_owner_is_kept_and_the_card_says_so(self):
        told = []; self.b.telegram = told.append
        atlas, _ = self.make('r582-h2-0001', 'Project Atlas onboarding', TASK_SESSION)
        with self.b.db() as db: db.execute("UPDATE web_tasks SET status='needs_attention' WHERE id=?", (atlas,))
        photo, card = self.make('r582-h2-0002', 'Set the jobs-site profile picture', CHAT, activate=False)
        self.assertIn('Kept as it is: "Project Atlas onboarding" (%s) (waiting for you).' % atlas, card)
        self.assertNotIn('Approving replaces any older task', card)
        self.b.call('task_activate', {'id': photo, 'hash': self.b.tasks.row(photo)['hash'][:16], 'context': CHAT}, True)
        self.assertEqual((self.status(atlas), self.status(photo)), ('needs_attention', 'active'))
        self.assertEqual(told, [])
        self.assertEqual(self.b.task_spec_for(self.b.session(self.sid))['title'], 'Set the jobs-site profile picture', 'the running task is the browser\'s task')

    def test_another_errands_running_task_is_paused_by_name_and_resumes(self):
        told = []; self.b.telegram = told.append
        interests, _ = self.make('r582-h2-0003', 'the job site job interests', TASK_SESSION)
        photo, card = self.make('r582-h2-0004', 'Set the jobs-site profile picture', CHAT, activate=False)
        self.assertIn('Approving PAUSES "the job site job interests" (%s), running on this browser; /webcontinue %s resumes it afterwards.' % (interests, interests), card)
        self.b.call('task_activate', {'id': photo, 'hash': self.b.tasks.row(photo)['hash'][:16], 'context': CHAT}, True)
        self.assertEqual((self.status(interests), self.status(photo)), ('paused', 'active'))
        note = json.loads(self.b.tasks.row(interests)['result'])
        self.assertEqual(note['paused_for'], photo); self.assertIn('Paused, not failed', note['note'])
        self.assertEqual(len(told), 1); self.assertIn('Paused browser task %s ("the job site job interests")' % interests, told[0])
        with self.assertRaisesRegex(ValueError, 'PAUSED, not cancelled'):
            self.b.tasks.active(interests)                                   # what its own session is told when it steps
        out = self.b.call('task_resume', {'id': interests, 'context': CHAT}, True)  # the owner's /webcontinue, from the chat
        self.assertEqual((out['status'], out.get('resumed_elsewhere')), ('active', True))
        with self.assertRaises(ValueError):                                  # nothing else crosses conversations
            self.b.call('task_pause', {'id': interests, 'context': CHAT}, True)

    def test_a_revision_of_the_same_errand_still_replaces_the_older_one(self):
        first, _ = self.make('r582-h2-0005', 'Set pickup at Main St', CHAT)
        second, card = self.make('r582-h2-0006', 'Set pickup at Main St for 5 PM', CHAT, activate=False)
        self.assertIn('Approving replaces "Set pickup at Main St" (%s) (an earlier version of this errand).' % first, card)
        self.b.call('task_activate', {'id': second, 'hash': self.b.tasks.row(second)['hash'][:16], 'context': CHAT}, True)
        self.assertEqual(self.status(first), 'cancelled')
        self.assertEqual(json.loads(self.b.tasks.row(first)['result']), {'superseded_by': second})

    def test_same_errand(self):
        a = {'origin': 'https://app.jobs.example.com', 'title': 'the job site job interests'}
        self.assertTrue(same_errand(a, {**a, 'title': 'Update the job site job interests (roles only)'}, CHAT, CHAT))
        self.assertFalse(same_errand(a, {**a, 'title': 'Set the profile picture'}, CHAT, CHAT))
        self.assertFalse(same_errand(a, dict(a), CHAT, TASK_SESSION), 'another conversation is another errand')
        self.assertFalse(same_errand(a, {**a, 'origin': 'https://ai.jobs.example.com'}, CHAT, CHAT))


class AnErrandThatCannotSpendHasNoShoppingWords(unittest.TestCase):
    def spec(self, title, goal, **extra):
        session = {'id': 's1', 'origin': 'https://app.jobs.example.com', 'practice': 0, 'timeout_seconds': 900}
        args = {'request_id': 'r-0582-m1', 'session_id': 's1', 'title': title, 'goal': goal, 'mode': 'autonomous', **extra}
        return TP.normalize_task(args, session, lambda u: (u, u), lambda t, n: str(t or '')[:n])

    def test_signed_in_through_the_owners_chrome(self):
        s = self.spec('the job site job interests', 'Set job interests from my resume; do not invent preferences.')
        self.assertEqual((s['never'], s.get('never_auto')), (['cart', 'checkout'], True))
        card = TP.preview(s)
        self.assertIn('Money: none.', card); self.assertNotIn('delivery/pickup', card); self.assertNotIn('add to cart', card)
        self.assertNotIn('Spending limit', card)

    def test_paying_or_shopping_keeps_the_money_lines(self):
        for title in ('Pay the the job site event fee', 'Order the the job site hoodie'):
            self.assertNotIn('never', self.spec(title, title))

    def test_the_step_card_has_no_total_to_look_for(self):
        base = {'steps': [{'kind': 'navigate', 'url': 'https://app.jobs.example.com/profiles/me'}], 'title': 'Profile', 'url': 'https://app.jobs.example.com/profiles/me',
                'detected_total': None, 'price_lines': [], 'spend_limit_usd': None}
        self.assertNotIn('Total on page', Broker.preview_text({**base, 'no_money': True}))
        self.assertIn('Total on page: not found, check the screenshot', Broker.preview_text(base))
        self.assertIn('Total on page: $12.00', Broker.preview_text({**base, 'no_money': True, 'detected_total': 12.0}))


class AFileFieldIsNamedByItsText(unittest.TestCase):
    def test_upload_line(self):
        f = {'name': 'jobs-photo.jpg', 'bytes': 40960, 'sha256': 'ab' * 32}
        plan = lambda c: {'steps': [{'kind': 'upload', 'file': f, 'control': c}], 'title': 'Profile', 'url': 'https://ai.jobs.example.com/profile'}
        text = Broker.preview_text(plan({'label': '', 'name': '', 'ref': 'e147', 'near': 'Profile photo'}))
        self.assertIn('Upload the file "jobs-photo.jpg" (40 KB, sha256 abababababab…) into the file field next to "Profile photo"', text)
        self.assertNotIn('"e147"', text)
        self.assertIn('into "Photo" (in "Profile")', Broker.preview_text(plan({'label': 'Photo', 'name': '', 'ref': 'e9', 'near': 'Profile'})))


class TaskWordsDoNotFindAMatter(unittest.TestCase):
    def test_generic(self):
        import matters
        for w in ('onboarding', 'profile', 'interests', 'picture', 'photo', 'preferences', 'verification'):
            self.assertIn(w, matters.GENERIC_WORDS)


class AnIdleOwnersBrowserIsLentToABackgroundTask(Base):
    """H1 and C1 (T-128 waited 2 hours for a PC browser nobody used; T-132 started two work sessions that could only wait)."""
    def setUp(self):
        super().setUp()
        with self.b.db() as db: db.execute("UPDATE sessions SET provider_id='home:home:x1',tab='OWNERTAB1' WHERE id=?", (self.sid,))
        self.b.started_at = 0; self.b.touched_at.clear()
        self.tabs = []
        def tab(a):
            self.tabs.append((a['op'], a.get('tab') or a.get('url')))
            if a['op'] == 'open':
                with self.b.db() as db: db.execute("UPDATE sessions SET tab='TASKTAB01' WHERE id=?", (self.sid,))
            return {'id': self.sid, 'tabs': []}
        self.b.browser_tab = tab
        self.told = []; self.b.telegram = self.told.append

    def test_idle_means_nothing_of_procurators_for_five_minutes_and_nothing_open(self):
        self.assertTrue(self.b.browser_idle(self.sid))
        self.b.touched_at[self.sid] = __import__('time').time()
        self.assertFalse(self.b.browser_idle(self.sid), 'used a minute ago')
        self.b.touched_at.clear()
        t = self.b.call('task_prepare', {'request_id': 'r582-h1-0001', 'session_id': self.sid, 'title': 'Atlas onboarding', 'mode': 'autonomous', 'goal': 'Open the invite.'})
        with self.b.db() as db: db.execute("UPDATE web_tasks SET status='needs_attention' WHERE id=?", (t['id'],))
        self.assertFalse(self.b.browser_idle(self.sid), 'a browser task waits for the owner there')
        locks = self.b.call('work_locks', {}, True)
        x = next(b for b in locks['browsers'] if b['session_id'] == self.sid)
        self.assertEqual((x['web_task']['id'], x['web_task']['status']), (t['id'], 'needs_attention'))

    def test_a_cloud_or_health_browser_is_never_lent(self):
        with self.b.db() as db: db.execute("UPDATE sessions SET provider_id='bb-1' WHERE id=?", (self.sid,))
        self.assertFalse(self.b.browser_idle(self.sid))
        with self.b.db() as db: db.execute("UPDATE sessions SET provider_id='home:home:x1',health='mychart' WHERE id=?", (self.sid,))
        self.assertFalse(self.b.browser_idle(self.sid))

    def test_borrowed_in_a_new_tab_then_given_back_open(self):
        work = {'holder': 'T-128', 'title': 'the contracting site profile'}
        self.assertEqual(self.b.borrowable(work, 'home'), self.sid)
        self.assertIsNone(self.b.borrowable({'holder': 'packet:bg'}, 'home'), 'tasks only')
        self.assertIsNone(self.b.borrowable(work, 'cloud'))
        out = self.b.borrow_browser(self.sid, work, 'https://work.gigs.example.com/profile', 'home')
        self.assertTrue(out['borrowed_owner_browser']); self.assertIn('NEW TAB', out['note'])
        self.assertEqual(self.tabs, [('open', 'https://work.gigs.example.com/profile')])
        self.assertIn('T-128 is using your PC browser in a NEW TAB for work.gigs.example.com', self.told[0])
        self.assertEqual(self.b.work.holder_of(self.sid)['holder'], 'T-128')
        self.assertFalse(self.b.browser_idle(self.sid), 'lent once')
        with self.assertRaisesRegex(ValueError, "owner's own browser, lent"):
            self.b.call('close', {'id': self.sid, '_work': {'holder': 'T-128'}})
        out = self.b.call('work_release', {'holder': 'T-128', 'close': True}, True)
        self.assertEqual(out['closed'], [])
        self.assertEqual(self.tabs[1:], [('close', 'TASKTAB01'), ('switch', 'OWNERTAB1')])
        self.assertEqual(self.b.session(self.sid)['status'], 'open')
        self.assertIsNone(self.b.work.adopted(self.sid)); self.assertEqual(self.b.work.locks(), [])

    def test_a_parked_task_wakes_for_an_idle_browser_and_checks_its_own_machine(self):
        self.b.work.last_busy['T-128'] = 'home'                          # the PC answered RESOURCE BUSY to T-128
        out = self.b.call('work_resource_free', {'resource': 'browser', 'task': 'T-128'}, True)
        self.assertEqual(out, {'free': True, 'borrow': self.sid})
        self.b.touched_at[self.sid] = __import__('time').time()
        self.b.work.last_busy['T-132'] = 'home'
        self.assertFalse(self.b.call('work_resource_free', {'resource': 'browser', 'task': 'T-132'}, True)['free'],
                         'the PC answered RESOURCE BUSY to T-132: the cloud having room does not wake it')

    def test_a_task_opening_a_website_on_that_machine_borrows_it(self):
        from unittest.mock import patch as _patch
        with _patch.object(self.b.lanes, 'choose', return_value=('home', 'home', 'test')):
            out = self.b.call('open', {'request_id': 'r582-h1-open1', 'url': 'https://work.gigs.example.com/profile', '_work': {'holder': 'T-128', 'title': 'the contracting site'}})
        self.assertTrue(out.get('borrowed_owner_browser'), out)
        self.assertEqual(self.b.work.adopted(self.sid)['task_tab'], 'TASKTAB01')
        self.b.touched_at.clear(); self.b.work.unadopt(self.sid); self.b.work.drop(self.sid)
        self.b.touched_at[self.sid] = __import__('time').time()        # used a minute ago: the old answer
        with _patch.object(self.b.lanes, 'choose', return_value=('home', 'home', 'test')):
            with self.assertRaisesRegex(ValueError, 'RESOURCE BUSY'):
                self.b.call('open', {'request_id': 'r582-h1-open2', 'url': 'https://work.gigs.example.com/profile', '_work': {'holder': 'T-128', 'title': 'the contracting site'}})

    def test_a_worker_without_tabs_leaves_the_old_answer_and_is_not_offered_again(self):
        from unittest.mock import patch as _patch
        def old_worker(a): raise ValueError("This machine's browser worker is too old to open tabs")
        self.b.browser_tab = old_worker
        with _patch.object(self.b.lanes, 'choose', return_value=('home', 'home', 'test')):
            with self.assertRaisesRegex(ValueError, 'RESOURCE BUSY'):
                self.b.call('open', {'request_id': 'r582-h1-open3', 'url': 'https://work.gigs.example.com/profile', '_work': {'holder': 'T-128', 'title': 'the contracting site'}})
        self.assertFalse(self.b.browser_idle(self.sid))
        self.assertIsNone(self.b.work.adopted(self.sid)); self.assertEqual(self.b.work.locks(), [])


class TheCardShowsWhatTheOwnerApproves(unittest.TestCase):
    """H4 (the job site job interests: 'Roles: "1903"', 'Majors: "87"'; Part-time added unnoticed)."""
    def card(self, vals, changed=()):
        return Broker.preview_text({'steps': [{'kind': 'navigate', 'url': 'https://app.jobs.example.com/x'}], 'title': 'Job interests',
                                    'url': 'https://app.jobs.example.com/x', 'visible_form_values': vals, 'task_changed': list(changed)})

    def test_codes_are_counted_not_printed_and_changes_are_marked(self):
        vals = [{'label': 'Roles', 'value': '1903', 'type': 'hidden'}, {'label': 'Roles', 'value': '2694', 'type': 'hidden'},
                {'label': 'Majors', 'value': '87', 'type': 'hidden'}, {'label': 'authenticity_token', 'value': 'a' * 40, 'type': 'hidden'},
                {'label': 'Full-time', 'value': 'on', 'type': 'checkbox', 'checked': True},
                {'label': 'Part-time', 'value': 'on', 'type': 'checkbox', 'checked': True}]
        text = self.card(vals, changed=['Part-time'])
        self.assertNotIn('1903', text); self.assertNotIn('"87"', text); self.assertNotIn('authenticity', text)
        self.assertIn('Chosen in lists the page stores as codes (names on the page; see the screenshot): Roles (2), Majors (1).', text)
        self.assertIn('☑ Part-time — changed by this task', text)
        self.assertIn('☑ Full-time\n', text + '\n')

    def test_the_fields_a_task_changed_come_from_its_steps(self):
        import tempfile
        from pathlib import Path
        from test_broker import Provider
        with tempfile.TemporaryDirectory() as d:
            b = Broker(Path(d) / 'b.sqlite3', Provider())
            with b.db() as db:
                db.execute("INSERT INTO plans(id,request_id,session_id,hash,plan,status) VALUES('p1','r1','s1','h',?,'completed')",
                           (json.dumps({'steps': [{'kind': 'click', 'control': {'label': 'Part-time', 'type': 'checkbox'}},
                                                  {'kind': 'fill', 'control': {'label': 'Headline'}, 'value': 'x'},
                                                  {'kind': 'click', 'control': {'label': 'Next', 'type': 'submit'}}]}),))
            b.event('t1', 'step', {'plan': 'p1', 'status': 'executed'})
            self.assertEqual(b.task_changed_labels('t1'), ['Part-time', 'Headline'])


class AnEditorIsNotLeftOpen(unittest.TestCase):
    def test_editor_open(self):
        from task_controller import editor_open
        b = lambda label: {'tag': 'button', 'label': label}
        self.assertTrue(editor_open({'url': 'https://app.jobs.example.com/profiles/me?update_preferences=1', 'controls': [b('Save')]}))
        self.assertTrue(editor_open({'url': 'https://x.org/profile', 'controls': [b('Save changes'), b('Cancel')]}))
        self.assertFalse(editor_open({'url': 'https://x.org/profile', 'controls': [b('Edit'), b('Share')]}))
        self.assertFalse(editor_open({'url': 'https://x.org/profile?edit=1', 'controls': [b('Close')]}))


class TheAssistantIsToldNotToAddALateLine(unittest.TestCase):
    def test_reply_guidance(self):
        from broker import CARD_SENT_REPLY
        self.assertIn('NO_REPLY', CARD_SENT_REPLY); self.assertIn('never that it waits for him', CARD_SENT_REPLY)
        import inspect, task_controller
        self.assertIn("'your_reply':CARD_SENT_REPLY", inspect.getsource(task_controller))


if __name__ == '__main__':
    unittest.main()
