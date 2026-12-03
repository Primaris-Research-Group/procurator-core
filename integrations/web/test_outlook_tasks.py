"""0.39.1 (Nov 19, Outlook on the Mac). A read-only search of the owner's mailbox took two approval cards and a
/webcontinue: (1) Outlook's search box is labelled "Search for email, meetings, files and more", and "email" made the
policy treat it as a personal field, so no search word could be typed unless the card listed it word for word; the card
listed them as one line; (2) the task paused on its fifth miss although steps in between had worked."""
import json
import tempfile
import unittest
from pathlib import Path
from broker import Broker
from task_policy import fact_values, research_decision, search_box
from test_broker import Provider, control
from test_tasks import CONTEXT
REQ = lambda b, tid, rc: b.call('task_requirements', {'id': tid, 'runtime_context': rc, 'requirements': ['what the task asks for']})   # 0.54.0: research tasks write their requirements first

OUTLOOK = 'https://outlook.cloud.microsoft'
MAIL = OUTLOOK + '/mail/'
SEARCH_LABEL = 'Search for email, meetings, files and more.'
GOAL = "Read-only: search the owner's Outlook mailbox for emails in which he asked GME to sign his Alabama medical license paperwork."


def spec(**extra):
    return {'mode': 'research', 'title': 'Search Outlook for Alabama license requests', 'goal': GOAL, 'facts': [], 'fields': [],
            'options': [], 'spend_limit_usd': None, 'fill_form': False, 'site_login': 'outlook'} | extra


def field(label, role='combobox', kind='text', **extra):
    return control('e1', kind, label) | {'role': role, 'form_action': '', 'href': ''} | extra


def plan(kind, ctl, value):
    return {'url': MAIL, 'steps': [{'kind': kind, 'control': ctl, 'value': value}], 'page_errors': [], 'detected_total': None}


class SearchBoxTests(unittest.TestCase):
    def test_outlooks_search_box_takes_words_about_the_task_without_listing_them(self):
        self.assertTrue(search_box(field(SEARCH_LABEL)))
        for words in ['Alabama', 'Alabama medical license', 'license GME', 'Alabama Board of Medical Examiners']:
            self.assertEqual(research_decision(spec(), plan('fill', field(SEARCH_LABEL), words)), (True, None), words)
        # As the Nov 19 report recorded it: a combobox labelled just "Search", its long text only in the hint.
        real = field('Search') | {'placeholder': SEARCH_LABEL}
        self.assertEqual(research_decision(spec(), plan('fill', real, 'Alabama')), (True, None))
        # Also when the page marks it only by type, role or its hint.
        for ctl in [field('Mail', role='searchbox'), field('Mail', role='', kind='search'), field('', role='') | {'placeholder': 'Search mail'}]:
            self.assertEqual(research_decision(spec(), plan('fill', ctl, 'Alabama')), (True, None), ctl)

    def test_it_is_still_a_search_about_this_task_and_never_an_address_the_owner_did_not_give(self):
        for words in ['pizza near me', 'someone@example.com', 'Alabama someone@example.com', 'https://evil.example/alabama', '4111 1111 1111 1111']:
            self.assertEqual(research_decision(spec(), plan('fill', field(SEARCH_LABEL), words))[0], False, words)

    def test_a_personal_field_is_not_a_search_box(self):
        for label in ['Email address', 'Message', 'Your name', 'Find us by your email', 'Comments', 'Research notes']:
            self.assertFalse(search_box(field(label, role='')), label)
            self.assertEqual(research_decision(spec(), plan('fill', field(label, role=''), 'Alabama'))[1], 'value_not_approved', label)

    def test_a_list_on_the_card_gives_each_of_its_items(self):
        card = ['Search words to type into the Outlook search box one at a time: Alabama; Alabama medical license; Board of Medical Examiners; licensure; license verification; affidavit',
                'Date range of interest: Oct 2025 through Jan 2026']
        got = fact_values(card)
        for item in ['Alabama', 'Board of Medical Examiners', 'licensure', 'affidavit']:
            self.assertIn(item, got)
        self.assertIn('Oct 2025 through Jan 2026', got)
        # "licensure" and "affidavit" are in neither the title nor the goal: only the list allows them.
        for word in ['licensure', 'affidavit']:
            self.assertEqual(research_decision(spec(facts=card), plan('fill', field(SEARCH_LABEL), word)), (True, None), word)
        self.assertEqual(research_decision(spec(facts=card), plan('fill', field(SEARCH_LABEL), 'severance'))[1], 'value_not_approved')

    def test_typing_through_a_combobox_follows_the_typing_rules(self):
        # "select" on anything that is not a real <select> makes the driver type the value and press Enter.
        to = field('To', role='combobox')
        self.assertEqual(research_decision(spec(), plan('select', to, 'someone@example.com'))[1], 'value_not_approved')
        self.assertEqual(research_decision(spec(), plan('select', to, 'x' * 301))[1], 'value_not_approved')
        self.assertEqual(research_decision(spec(facts=['Reply address: gme@example.org']), plan('select', to, 'gme@example.org')), (True, None))
        # Picking a listed choice from a dropdown is browsing, as before.
        self.assertEqual(research_decision(spec(), plan('select', field('Sort by', role='combobox'), 'Newest on top')), (True, None))
        real = field('Folder', role='') | {'tag': 'select', 'options': [{'value': 'sent', 'label': 'Sent Items'}]}
        self.assertEqual(research_decision(spec(), plan('select', real, 'sent')), (True, None))


def row(ref, label):
    return control(ref, 'button', label) | {'tag': 'div', 'role': 'option', 'form_action': '', 'name': '', 'id': '', 'href': ''}


class PauseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.provider = Provider(); self.b = Broker(Path(self.tmp.name) / 't.sqlite3', self.provider)
        self.s = self.b.call('open', {'request_id': 'outlook-open-1', 'url': 'practice'})
        with self.b.db() as db: db.execute('UPDATE sessions SET origin=?,url=?,practice=0 WHERE id=?', (OUTLOOK, MAIL, self.s['id']))
        self.provider.snap.update({'url': MAIL, 'title': 'Mail', 'text': 'Inbox', 'controls': [row('e%d' % i, 'Message %d from GME' % i) for i in range(1, 4)]})
        t = self.b.call('task_prepare', {'request_id': 'outlook-task-1', 'session_id': self.s['id'], 'title': 'Read GME mail', 'goal': 'Read the GME messages.', 'mode': 'research', 'facts': []})
        self.b.call('task_review', {'id': t['id']})
        r = self.b.tasks.row(t['id']); self.b.call('task_activate', {'id': t['id'], 'hash': r['hash'][:16], 'context': CONTEXT}, True)
        self.t, self.n, self.real = t['id'], 0, self.provider.run
    def tearDown(self): self.tmp.cleanup()
    def step(self, works):
        self.n += 1
        def run(s, op, **kw):
            if op == 'act' and not works:
                return {'ok': False, 'kind': 'not_dispatched', 'reason': 'page_changed', 'error_stage': 'action', 'error_type': 'driver_error'}
            return self.real(s, op, **kw)
        self.provider.run = run
        try: REQ(self.b, self.t, CONTEXT); return self.b.call('task_step', {'id': self.t, 'runtime_context': CONTEXT, 'request_id': 'outlook-step-%d' % self.n, 'steps': [{'kind': 'click', 'ref': 'e1'}]})
        finally: self.provider.run = self.real
    def status(self): return self.b.tasks.row(self.t)['status']

    def test_misses_with_good_steps_between_them_do_not_pause_a_task(self):
        for works in [False] * 4 + [True] + [False] * 4 + [True] + [False] * 4:      # 12 misses, never 5 in a row
            self.step(works)
            self.assertEqual(self.status(), 'active')
        self.assertFalse(any('PAUSED' in m for m in self.provider.messages))

    def test_five_misses_in_a_row_still_pause_it(self):
        for _ in range(4):
            self.step(False); self.assertEqual(self.status(), 'active')
        out = self.step(False)
        self.assertEqual(self.status(), 'needs_attention'); self.assertEqual(out.get('stop_reason'), 'budget')
        self.assertTrue(any('5 actions in a row could not be performed' in m for m in self.provider.messages))


if __name__ == '__main__':
    unittest.main()


class ReportTests(PauseTests):
    """0.39.1: what bin/web-task-report.sh needs to say where a task's time went and why a run failed."""
    def events(self, kind):
        with self.b.db() as db: return [json.loads(r['detail']) for r in db.execute('SELECT detail FROM task_events WHERE task_id=? AND kind=?', (self.t, kind))]

    def test_each_step_records_how_long_the_browser_part_took(self):
        self.step(True); self.step(False)
        took = [e.get('browser_s') for e in self.events('step')]
        self.assertEqual(len(took), 2)
        self.assertTrue(all(isinstance(x, float) and 0 <= x < 30 for x in took), took)

    def test_a_failed_run_keeps_its_reason_without_links(self):
        args = {'id': self.t, 'event_id': 'continue:x:1', 'context': CONTEXT}
        self.assertTrue(self.b.call('task_resume_claim', args, True)['claimed'])
        self.b.call('task_resume_receipt', args | {'status': 'failed', 'reason': 'failed: timed out   waiting (left running) https://example.com/a?token=1 ' + 'x' * 400}, True)
        got = self.events('run_failed')
        self.assertEqual(len(got), 1)
        self.assertIn('timed out waiting (left running) <link>', got[0]['reason'])
        self.assertNotIn('token', got[0]['reason']); self.assertLessEqual(len(got[0]['reason']), 200)
        # A completed run records nothing extra, and the model's own socket still cannot write receipts.
        self.b.call('task_resume_receipt', args | {'status': 'completed', 'reason': 'ignored'}, True)
        self.assertEqual(len(self.events('run_failed')), 1)
        with self.assertRaises(ValueError): self.b.call('task_resume_receipt', args | {'status': 'failed', 'reason': 'x'})
