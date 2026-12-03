"""0.52.0 (Stage 3, ShiftLog work hours): hour grids at the broker.

The driver reads a page's hour grid from the page's own data and lists it as one entry (grids) instead of 168 unnamed boxes.
Here: entering a range (grid_fill) is free inside an approved task that may fill forms and refused everywhere else; it never
saves; and the review of the page's Save prints exactly the entries that would be saved. The owner, Nov 27: "the agent can
click all the hours in the grid ... what should require approval is the final save operation"."""
import json
import tempfile
import unittest
from pathlib import Path
from broker import Broker
from test_broker import Provider, control

CONTEXT = {'agentId': 'main', 'sessionKey': 'agent:main:telegram:direct:100000001', 'sessionId': 'test-session', 'accountId': 'default'}
NEW = 'Mon Oct 12, 8:00 AM to 11:00 AM, Clinic (Inpatient/OutPatient, Continuity Clinic), 3.0 h (new)'
SAVED = 'Mon Oct 12, 1:00 PM to 3:00 PM, Shift (Floors, ICU, Nights), 2.0 h (saved)'


class GridProvider(Provider):
    def __init__(self):
        super().__init__(); self.calls = []; self.answer = None; self.entries = [SAVED]; self.new_entries = []
        save = control('e9', 'link', 'Save') | {'tag': 'a', 'role': 'link', 'href': 'javascript:void(0)', 'type': '', 'name': '', 'id': 'lnkSave'}
        self.snap = {'url': 'https://example.com/practice', 'title': 'Work Hours', 'text': 'My Work Hours: Log Hours', 'controls': [save], 'frame_count': 0, 'form_errors': []}

    def grid(self):
        new = sum(float(x.split(', ')[-1].split(' h')[0]) for x in self.entries if x.endswith('(new)'))
        return {'kind': 'hours', 'days': [{'date': '2026-10-12', 'label': 'Mon10/12'}], 'slot_minutes': 60, 'work_types': ['Clinic (Inpatient/OutPatient, Continuity Clinic)', 'Night Float'],
                'entries': list(self.entries), 'new_entries': list(self.new_entries), 'saved_hours': 2.0, 'new_hours': new, 'page_total': 2.0, 'dates_verified': True}

    def run(self, s, operation, **kwargs):
        if operation == 'grid':
            self.calls.append(kwargs)
            if self.answer:
                return self.answer
            self.entries.append(NEW)
            self.new_entries.append({'date': kwargs['date'], 'from': 480, 'to': 660, 'work_type': 'Clinic (Inpatient/OutPatient, Continuity Clinic)'})
            return {'ok': True, 'result': {'status': 'ok', 'entered': {'date': kwargs['date'], 'from': '8:00 AM', 'to': '11:00 AM', 'hours': 3, 'type': 'Clinic (Inpatient/OutPatient, Continuity Clinic)'},
                                           'lines': [NEW], 'grid': self.grid()}}
        if operation in ('snapshot', 'init'):
            out = super().run(s, operation, **kwargs)
            if isinstance(out.get('snapshot'), dict):
                out['snapshot'] = {**out['snapshot'], 'grids': [self.grid()]}
            return out
        return super().run(s, operation, **kwargs)


class GridTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.provider = GridProvider()
        self.b = Broker(Path(self.tmp.name) / 'test.sqlite3', self.provider)
        self.s = self.b.call('open', {'request_id': 'practice-start', 'url': 'practice'})
        self.fill = {'id': self.s['id'], 'date': '2026-10-12', 'from': '8', 'to': '11', 'work_type': 'Clinic'}

    ENTRIES = [{'date': '2026-10-12', 'from': '8', 'to': '11', 'work_type': 'Clinic'}, {'date': '2026-10-13', 'from': '1 pm', 'to': '5 pm', 'work_type': 'Night Float'}]

    def task(self, mode=None, entries=ENTRIES):
        args = {'request_id': 'grid-task-1', 'session_id': self.s['id'], 'title': 'Log work hours', 'goal': 'Enter Clinic on Monday Oct 12 from 8 to 11, then stop at Save for approval.',
                'fields': [{'label': 'Name', 'kind': 'fill', 'value': 'Practice Visitor'}], 'max_steps': 6, 'completion_text': 'PRACTICE CONFIRMED'}
        if mode:
            args['mode'] = mode
        if entries:
            args['grid_entries'] = entries
        t = self.b.call('task_prepare', args)
        self.b.call('task_review', {'id': t['id']}); r = self.b.tasks.row(t['id'])
        self.b.call('task_activate', {'id': t['id'], 'hash': r['hash'][:16], 'context': CONTEXT}, True)
        return t['id']

    def test_a_range_is_entered_inside_an_approved_task_with_no_card_and_nothing_is_saved(self):
        tid = self.task()
        out = self.b.call('grid_fill', {**self.fill, 'task_id': tid})
        self.assertEqual(out['status'], 'entered')
        self.assertEqual(out['unsaved_entries'], [NEW]); self.assertEqual(out['unsaved_hours'], 3.0)
        self.assertIn('NOT saved', out['note']); self.assertIn('web_browser_prepare', out['note'])
        self.assertEqual(self.provider.calls, [{'grid_action': 'fill', 'date': '2026-10-12', 'from': '8', 'to': '11', 'work_type': 'Clinic'}])
        self.assertEqual(self.provider.acts, 0, 'no step was pressed through the ordinary path, and nothing was saved')
        with self.b.db() as db:
            ev = [json.loads(r['detail']) for r in db.execute("SELECT detail FROM task_events WHERE task_id=? AND kind='grid_fill'", (tid,))]
        self.assertEqual([(e['date'], e['ok']) for e in ev], [('2026-10-12', True)])

    def test_refused_without_a_task_and_with_bad_arguments(self):
        with self.assertRaisesRegex(ValueError, 'inside an approved browser task'):
            self.b.call('grid_fill', self.fill)
        tid = self.task()
        for bad, words in (({'date': 'Monday'}, 'YYYY-MM-DD'), ({'from': 'morning'}, 'from is a time'), ({'to': '8; rm'}, 'to is a time'), ({'work_type': ''}, 'work_type')):
            with self.assertRaisesRegex(ValueError, words):
                self.b.call('grid_fill', {**self.fill, 'task_id': tid, **bad})
        self.assertEqual(self.provider.calls, [])

    def test_the_drivers_refusal_reaches_the_assistant_in_words(self):
        tid = self.task()
        self.provider.answer = {'ok': False, 'kind': 'grid_refused', 'result': {'status': 'refused', 'reason': 'overlaps_a_saved_entry', 'lines': [SAVED]}}
        with self.assertRaisesRegex(ValueError, 'GRID NOT FILLED: A saved entry is already in that range.*In the way: Mon Oct 12, 1:00 PM'):
            self.b.call('grid_fill', {**self.fill, 'task_id': tid})
        self.provider.answer = {'ok': False, 'kind': 'grid_refused', 'result': {'status': 'refused', 'reason': 'work_type_ambiguous', 'types': ['EM Shift', 'Shift (Floors, ICU, Nights)']}}
        with self.assertRaisesRegex(ValueError, 'use the full name. Work types on this grid: EM Shift; Shift'):
            self.b.call('grid_fill', {**self.fill, 'task_id': tid})
        self.provider.answer = {'ok': False, 'kind': 'grid_failed', 'result': {'status': 'failed', 'reason': 'grid_changed_differently', 'lines': [NEW]}}
        with self.assertRaisesRegex(ValueError, 'not exactly as asked.*unsaved entries: Mon Oct 12, 8:00 AM.*do not press Save'):
            self.b.call('grid_fill', {**self.fill, 'task_id': tid})

    def test_the_review_of_save_prints_the_entries_that_would_be_saved(self):
        tid = self.task()
        self.b.call('grid_fill', {**self.fill, 'task_id': tid})
        p = self.b.call('prepare', {'id': self.s['id'], 'request_id': 'save-0001', 'steps': [{'kind': 'click', 'ref': 'e9'}], 'task_id': tid})
        self.assertNotEqual(p.get('status'), 'completed', 'Save is never pressed without the owner')
        plan = json.loads(self.b.plan(p['id'])['plan'])
        self.assertEqual(plan['grids'], [{'unsaved': [NEW], 'unsaved_hours': 3.0, 'saved_hours': 2.0, 'page_total': 2.0,
                                          'not_entered': ['Tue Oct 13, 1:00 PM to 5:00 PM, Night Float, 4.0 h']}])
        review = self.b.preview(plan)
        self.assertIn('Hour grid, entered and NOT yet saved (3.0 h):\n  + ' + NEW, review)
        self.assertIn('Already saved on this week: 2.0 h (the page says 2.0 h)', review)
        self.assertIn('⚠ Named by the task and NOT entered: Tue Oct 13, 1:00 PM to 5:00 PM, Night Float, 4.0 h', review)
        self.assertNotIn('NOT among this task', review)
        # something on the page that the task never named (the owner's own click, or the site's) is called out on the Save card
        self.provider.new_entries.append({'date': '2026-10-14', 'from': 780, 'to': 840, 'work_type': 'Moonlighting'})
        p2 = self.b.call('prepare', {'id': self.s['id'], 'request_id': 'save-0002', 'steps': [{'kind': 'click', 'ref': 'e9'}], 'task_id': tid, 'fresh_read': True})
        review2 = self.b.preview(json.loads(self.b.plan(p2['id'])['plan']))
        self.assertIn("⚠ NOT among this task's entries, and would be saved too: Wed Oct 14, 1:00 PM to 2:00 PM, Moonlighting, 1.0 h", review2)
        self.assertNotIn('(saved)', review.split('Already saved')[0].split('Hour grid')[1], 'only what is new is listed as to be saved')


    def test_the_task_card_lists_the_entries_and_only_those_can_be_entered(self):
        tid = self.task()
        card = self.b.tasks.row(tid)
        from task_policy import preview
        words = preview(json.loads(card['spec']))
        self.assertIn('Hour grid: it will enter exactly these 2 entries (7.0 h) without asking for each, and nothing else in the grid:', words)
        self.assertIn('  + Mon Oct 12, 8:00 AM to 11:00 AM, Clinic, 3.0 h', words)
        self.assertIn('  + Tue Oct 13, 1:00 PM to 5:00 PM, Night Float, 4.0 h', words)
        self.assertIn("The page's Save is one separate approval", words)
        with self.assertRaisesRegex(ValueError, 'not one of the entries the owner approved.*Approved: Mon Oct 12, 8:00 AM to 11:00 AM, Clinic'):
            self.b.call('grid_fill', {**self.fill, 'task_id': tid, 'to': '12'})
        with self.assertRaisesRegex(ValueError, 'not one of the entries'):
            self.b.call('grid_fill', {**self.fill, 'task_id': tid, 'work_type': 'Moonlighting'})
        self.assertEqual(self.provider.calls, [])
        # the same entry written another way is the same entry
        self.assertEqual(self.b.call('grid_fill', {**self.fill, 'task_id': tid, 'from': '8:00 AM', 'to': '11 am', 'work_type': 'clinic'})['status'], 'entered')

    def test_a_task_that_names_no_entries_cannot_fill_and_bad_entries_are_refused_at_the_start(self):
        tid = self.task(entries=None)
        with self.assertRaisesRegex(ValueError, 'does not name its hour-grid entries'):
            self.b.call('grid_fill', {**self.fill, 'task_id': tid})
        from task_policy import normalize_grid_entries
        for bad, words in (([{'date': '2026-10-12', 'from': '11', 'to': '8', 'work_type': 'Clinic'}], 'end after the start'),
                           ([{'date': 'Monday', 'from': '8', 'to': '9', 'work_type': 'Clinic'}], 'YYYY-MM-DD'),
                           ([{'date': '2026-10-12', 'from': '8', 'to': '10', 'work_type': 'A'}, {'date': '2026-10-12', 'from': '9', 'to': '11', 'work_type': 'B'}], 'overlap'),
                           ([{'date': '2026-10-12', 'from': '8', 'to': '9'}], 'exactly date, from, to and work_type')):
            with self.assertRaisesRegex(ValueError, words):
                normalize_grid_entries(bad)

    def test_the_tripwire_a_site_that_saves_while_hours_are_entered_stops_the_task_and_is_remembered(self):
        tid = self.task()
        self.provider.answer = {'ok': False, 'kind': 'grid_wrote', 'result': {'status': 'failed', 'reason': 'site_saved_during_entry', 'wrote': ['POST /DutyHours/Save']}}
        with self.assertRaisesRegex(ValueError, r'STOPPED: while that range was entered the site sent data to its server \(POST /DutyHours/Save\).*may have SAVED.*task is paused.*Do not retry'):
            self.b.call('grid_fill', {**self.fill, 'task_id': tid})
        self.assertEqual(self.b.tasks.row(tid)['status'], 'paused')
        with self.b.db() as db:
            kinds = [r['kind'] for r in db.execute('SELECT kind FROM task_events WHERE task_id=?', (tid,))]
        self.assertIn('write_tripwire', kinds)
        self.provider.answer = None
        with self.b.db() as db:
            db.execute("UPDATE web_tasks SET status='active' WHERE id=?", (tid,))
        with self.assertRaisesRegex(ValueError, 'saves each change as it is made'):
            self.b.call('grid_fill', {**self.fill, 'task_id': tid})
        self.assertEqual(len(self.provider.calls), 1, 'no second attempt reached the page')

    def test_a_state_governments_domain_is_not_one_website(self):
        from site_logins import site_domain
        self.assertEqual(site_domain('https://gateway.medicalboard.georgia.gov/x'), 'medicalboard.georgia.gov')
        self.assertEqual(site_domain('https://dph.georgia.gov'), 'dph.georgia.gov')
        self.assertEqual(site_domain('https://www.dmv.ca.gov'), 'dmv.ca.gov')
        for origin, want in (('https://www.irs.gov', 'irs.gov'), ('https://eauth.va.gov', 'va.gov'), ('https://secure.verizon.com', 'verizon.com'), ('https://services.leaveco.example', 'leaveco.example'), ('https://www.bbc.co.uk', 'bbc.co.uk')):
            self.assertEqual(site_domain(origin), want)


if __name__ == '__main__':
    unittest.main()
