"""0.57.2: research trail, ledger and search guard (research.py). Fixtures are invented (matter lease-dispute)."""
import json
import os
import tempfile
import time
import unittest

import research as R


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.clock = Clock()
        self.tasks = {}
        self.matters = {'acme law group': 'lease-dispute'}
        health = lambda text: 'LDL cholesterol' in text or 'raise' == text
        self.r = R.Research(os.path.join(self.dir, 'research.sqlite3'), health=health, scrub=lambda s: s.replace('hunter2', '[secret]'),
                            task_info=lambda t: self.tasks.get(t), matter_of=self.matter_of, now=self.clock)

    def matter_of(self, text):
        t = text.lower()
        for k, v in self.matters.items():
            if k in t:
                return v
        return None

    def task(self, tid, matter='lease-dispute', request='Research the venue question', notes=()):
        self.tasks[tid] = {'matter': matter, 'request': request, 'notes': list(notes), 'status': 'running'}


class Keys(Base):
    def test_shapes(self):
        k = R.keys_of('Ohio HB 123 2026 Act 45 enrolled text 44-7-14 $25,000')
        self.assertEqual(k[:3], ['bill:hb123', 'act:45', 'code:44-7-14'])
        self.assertEqual(R.keys_of('O.C.G.A. § 44-7-14 venue')[0], 'code:44-7-14')
        self.assertIn('code:2a:14-1', R.keys_of('N.J.S.A. 2A:14-1 six years'))
        self.assertIn('code:1:20a-3', R.keys_of('Rule 1:20A-3 fee committee'))
        self.assertIn('rpc:1.16', R.keys_of('RPC 1.16(d) refund'))
        both = R.keys_of('"Smith v. Jones" 123 Ga. App. 456 opinion')
        self.assertIn('cite:123 gaapp 456', both)
        self.assertIn('case:smith v jones', both)
        self.assertEqual(R.keys_of('123 Ga App 456')[0], 'cite:123 gaapp 456')
        self.assertIn('docket:a19a0123', R.keys_of('"A19A0123" opinion'))
        self.assertIn('docket:12 db 2021', R.keys_of('attorney 12 DB 2021 order'))
        self.assertIn('std:abc.01.02.03', R.keys_of('standard ABC.01.02.03 element'))
        self.assertIn('org:acme law group', R.keys_of('Acme Law Group, LLC registration'))
        self.assertIn('org:acme law group', R.keys_of('"Acme Law Group, P.C." incorporation'))
        self.assertIn('cfr:29:825.220', R.keys_of('29 CFR 825.220 interference'))
        self.assertIn('usc:42:2000e', R.keys_of('42 U.S.C. § 2000e definitions'))

    def test_dates_are_not_sections(self):
        self.assertEqual([k for k in R.keys_of('filed 12-10-2026 and 3-4-2025') if k.startswith('code:')], [])

    def test_variants_share_a_key(self):
        qs = ['Ohio HB 123 Act 45 2026 magistrate 25000', 'site:legis.example.gov H.B. 123 2026 signed', '"House Bill 123" enrolled text',
              'Ohio HB 123 2026 magistrate court jurisdiction $25,000']
        self.assertEqual({R.strong(R.keys_of(q))[0] for q in qs}, {'bill:hb123'})


class Trail(Base):
    def test_record_and_groups(self):
        self.task('T-5')
        for q in ('Ohio HB 123 enrolled', 'HB 123 Act 45 signed', 'O.C.G.A. 44-7-14 text'):
            self.r.record('google_search', q, 'T-5', session_kind='job', card='g#1')
        rows = self.r.trail(task='T-5')
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(r['matter'] == 'lease-dispute' for r in rows))
        g = {x['key']: x for x in self.r.groups(matter='lease-dispute')}
        self.assertEqual(g['bill:hb123']['n'], 2)
        self.assertEqual(g['bill:hb123']['tasks'], ['T-5'])

    def test_health_refused_and_scrubbed(self):
        self.assertIsNone(self.r.record('google_search', 'my LDL cholesterol 190 meaning', 'T-5'))
        self.r.record('google_search', 'login hunter2 site', None)
        self.assertIn('[secret]', self.r.trail()[0]['query'])

    def test_health_check_missing_fails_closed(self):
        r = R.Research(os.path.join(self.dir, 'x.sqlite3'), health=None)
        self.assertIsNone(r.record('google_search', 'anything at all', None))

    def test_chat_matter_from_text(self):
        self.r.record('google_search', 'Acme Law Group LLC registration', None, session_kind='chat')
        self.assertEqual(self.r.trail()[0]['matter'], 'lease-dispute')

    def test_backfill_once_queries_only(self):
        cards = [{'id': 7, 'ts': self.clock() - 86400, 'query': 'Ohio HB 123 signed', 'task': 'T-5', 'session_kind': 'job'}]
        self.task('T-5')
        self.assertEqual(self.r.backfill_cards(cards)['added'], 1)
        self.assertTrue(self.r.backfill_cards(cards).get('already'))
        row = self.r.trail()[0]
        self.assertEqual((row['card'], row['query']), ('g#7', 'Ohio HB 123 signed'))
        with self.r.db() as db:
            cols = [r[1] for r in db.execute('PRAGMA table_info(trail)')]
        self.assertNotIn('answer', cols)

    def test_prune(self):
        self.r.record('web_read', 'https://example.org/a', None)
        self.clock.t += (R.TRAIL_DAYS + 1) * 86400
        self.assertEqual(self.r.prune()['trail_deleted'], 1)


class Ledger(Base):
    def resolve(self, q='Ohio HB 123 (Act 45): magistrate limit', a='Raised to $25,000 from Jan 1 2027; amends 44-7-14.', task='T-5'):
        self.task(task)
        return self.r.findings(task, [{'question': q, 'answer': a, 'status': 'resolved', 'label': 'established', 'sources': ['https://legis.example.gov/hb123']}])

    def test_findings_make_rows(self):
        out = self.resolve()
        self.assertEqual(out['matter'], 'lease-dispute')
        e = self.r.ledger('lease-dispute')[0]
        self.assertEqual((e['key'], e['status'], e['tasks']), ('bill:hb123', 'resolved', ['T-5']))
        self.assertIn('code:44-7-14', e['keys'])
        self.assertAlmostEqual(e['recheck'] - e['checked'], R.RECHECK_DAYS['bill'] * 86400)

    def test_update_not_duplicate_and_tasks_accumulate(self):
        self.resolve()
        self.resolve(task='T-6')
        rows = self.r.ledger('lease-dispute')
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['tasks'], ['T-5', 'T-6'])

    def test_dead_end_keeps_routes(self):
        self.task('T-5')
        self.r.findings('T-5', [{'question': 'Enrolled text of Ohio HB 123', 'status': 'dead_end', 'tried': 'site:legis.example.gov HB 123 enrolled pdf'}])
        self.r.findings('T-5', [{'question': 'Enrolled text of Ohio HB 123', 'status': 'dead_end', 'tried': 'governor signing statements page'}])
        e = self.r.ledger('lease-dispute')[0]
        self.assertEqual(e['status'], 'dead_end')
        self.assertEqual(len(e['tried']), 2)

    def test_resolved_is_not_undone_by_open(self):
        self.resolve()
        self.task('T-7')
        self.r.findings('T-7', [{'question': 'Ohio HB 123 magistrate limit', 'status': 'open'}])
        self.assertEqual(self.r.ledger('lease-dispute')[0]['status'], 'resolved')

    def test_health_finding_refused(self):
        self.task('T-5')
        out = self.r.findings('T-5', [{'question': 'What does my LDL cholesterol mean', 'answer': 'high', 'status': 'resolved'}])
        self.assertEqual((out['saved'], out['refused']), ([], 1))

    def test_owner_edits(self):
        self.resolve()
        lid = self.r.ledger('lease-dispute')[0]['id']
        self.r.owner_set({'verb': 'reopen', 'id': lid})
        self.assertEqual(self.r.entry(lid)['status'], 'open')
        self.r.owner_set({'verb': 'resolve', 'id': lid, 'answer': 'Signed May 12; limit $25,000.'})
        self.assertEqual(self.r.entry(lid)['by'], 'owner')
        self.task('T-9')
        self.r.findings('T-9', [{'question': 'Ohio HB 123 limit', 'status': 'dead_end', 'tried': 'x'}])
        self.assertEqual(self.r.entry(lid)['status'], 'resolved')        # the owner's answer stands
        self.r.owner_set({'verb': 'forget', 'id': lid})
        self.assertEqual(self.r.ledger('lease-dispute'), [])

    def test_owner_actions_need_owner_socket(self):
        for a in R.Research.OWNER_ACTIONS + ('research_findings', 'research_pack', 'research_record'):
            with self.assertRaises(ValueError):
                self.r.call(a, {}, False)


class Guard(Ledger):
    def test_resolved_blocks_search(self):
        self.resolve()
        self.task('T-8')
        out = self.r.guard('google_search', 'Ohio HB 123 2026 Act 45 magistrate 25000', 'T-8', 'job')
        self.assertEqual(out['reason'], 'already_researched')
        self.assertIn('25,000', out['ledger'][0]['answer'])
        self.assertEqual(self.r.trail(task='T-8')[0]['outcome'], 'blocked')

    def test_partly_covered_query_runs(self):
        self.resolve()
        self.task('T-8')
        self.assertIsNone(self.r.guard('google_search', 'Ohio HB 123 and RPC 1.16 refund', 'T-8', 'job'))
        self.assertEqual(self.r.known('Ohio HB 123 and RPC 1.16 refund', 'T-8')[0]['question'][:11], 'Ohio HB 123')

    def test_due_recheck_runs(self):
        self.resolve()
        self.task('T-8')
        self.clock.t += (R.RECHECK_DAYS['bill'] + 1) * 86400
        self.assertIsNone(self.r.guard('google_search', 'Ohio HB 123 signed', 'T-8', 'job'))

    def test_request_asking_recheck_runs(self):
        self.resolve()
        self.task('T-8', request='Recheck Ohio HB 123: is it still pending?')
        self.assertIsNone(self.r.guard('google_search', 'Ohio HB 123 status', 'T-8', 'job'))

    def test_bypass_needs_reason_and_is_recorded(self):
        self.resolve()
        self.task('T-8')
        self.assertIsNotNone(self.r.guard('google_search', 'Ohio HB 123 effective date', 'T-8', 'job', recheck=True, reason='x'))
        self.assertIsNone(self.r.guard('google_search', 'Ohio HB 123 effective date', 'T-8', 'job', recheck=True, reason='need the effective date, not the limit'))
        self.assertEqual(self.r.trail(task='T-8')[0]['outcome'], 'bypass')

    def test_other_matter_not_blocked(self):
        self.resolve()
        self.task('T-8', matter='other-matter')
        self.assertIsNone(self.r.guard('google_search', 'Ohio HB 123 signed', 'T-8', 'job'))

    def test_org_needs_a_topic_word(self):
        self.task('T-5')
        self.r.findings('T-5', [{'question': 'Acme Law Group LLC foreign registration in Georgia', 'answer': 'Not registered (searched Dec 9).',
                                 'status': 'resolved', 'sources': ['ecorp search']}])
        self.task('T-8')
        self.assertIsNotNone(self.r.guard('google_search', 'Acme Law Group registered foreign corporation', 'T-8', 'job'))
        self.assertIsNone(self.r.guard('google_search', 'Acme Law Group office street address', 'T-8', 'job'))

    def test_dead_end_route_blocked_other_route_runs(self):
        self.task('T-5')
        self.r.findings('T-5', [{'question': 'Enrolled text of Ohio HB 123', 'status': 'dead_end', 'tried': 'site:legis.example.gov HB 123 enrolled pdf'}])
        self.task('T-8')
        out = self.r.guard('google_search', 'site:legis.example.gov HB 123 enrolled pdf', 'T-8', 'job')
        self.assertEqual(out['reason'], 'dead_end')
        self.assertIsNone(self.r.guard('google_search', 'HB 123 governor veto list 2026 signed bills', 'T-8', 'job'))

    def test_fourth_search_in_task_needs_a_note(self):
        self.task('T-8')
        for i in range(3):
            self.assertIsNone(self.r.guard('google_search', 'Ohio HB 123 enrolled %d' % i, 'T-8', 'job'))
            self.r.record('google_search', 'Ohio HB 123 enrolled %d' % i, 'T-8')
            self.clock.t += 60
        out = self.r.guard('google_search', 'Ohio HB 123 enrolled again', 'T-8', 'job')
        self.assertEqual(out['reason'], 'repeat_in_task')
        self.tasks['T-8']['notes'].append((self.clock() * 1000, 'HB 123: enrolled text not on legis.example.gov'))
        self.assertIsNone(self.r.guard('google_search', 'Ohio HB 123 enrolled again', 'T-8', 'job'))

    def test_keyless_repeats_in_task(self):
        self.task('T-8')
        for i in range(3):
            self.r.record('google_search', 'magistrate court filing fee small claims county', 'T-8')
        out = self.r.guard('google_search', 'county magistrate court small claims filing fee', 'T-8', 'job')
        self.assertEqual(out['reason'], 'repeat_in_task')


class Pack(Ledger):
    def test_pack_lists_ledger_and_history(self):
        self.resolve()
        self.task('T-5')
        self.r.findings('T-5', [{'question': 'Enrolled text of Ohio HB 123', 'status': 'dead_end', 'tried': 'legis site search', 'next_route': 'clerk of the house'}])
        for q in ('Ohio HB 123 signed', 'HB 123 enrolled', 'O.C.G.A. 44-7-14 text'):
            self.r.record('google_search', q, 'T-5')
        p = self.r.pack('lease-dispute', 'what is the magistrate limit under HB 123', 'T-9')
        t = p['text']
        self.assertIn('RESOLVED', t)
        self.assertIn('DEAD ENDS', t)
        self.assertIn('clerk of the house', t)
        self.assertIn('SEARCHES ALREADY RUN', t)
        self.assertIn('bill:hb123: 2 searches', t)
        self.assertLessEqual(len(t), R.PACK_CHARS)

    def test_empty_pack(self):
        self.assertEqual(self.r.pack('lease-dispute', 'x')['text'], '')

    def test_last_task(self):
        now = self.clock()
        tasks = [{'id': 'T-3', 'matter': 'lease-dispute', 'status': 'done', 'finished_ms': (now - 20 * 86400) * 1000},
                 {'id': 'T-4', 'matter': 'lease-dispute', 'status': 'done', 'finished_ms': (now - 2 * 86400) * 1000},
                 {'id': 'T-6', 'matter': 'lease-dispute', 'status': 'running', 'finished_ms': None},
                 {'id': 'T-5', 'matter': 'other', 'status': 'done', 'finished_ms': (now - 3600) * 1000}]
        self.assertEqual(self.r.last_task('lease-dispute', tasks), 'T-4')
        self.assertIsNone(self.r.last_task('nothing', tasks))


class Seed(Base):
    def test_seed_from_reports(self):
        seen = {}

        def caller(key, prompt):
            seen['prompt'] = prompt
            return {'findings': [{'question': 'Ohio HB 123 magistrate limit', 'answer': '$25,000 from 2027', 'status': 'resolved', 'label': 'established',
                                  'sources': ['legis.example.gov'], 'tasks': ['T-3', 'T-4']},
                                 {'question': 'Enrolled text of HB 123', 'status': 'dead_end', 'tried': 'legis site', 'tasks': ['T-4']}]}
        self.r.caller, self.r.key_reader = caller, lambda: 'k'
        out = self.r.seed('lease-dispute', [{'id': 'T-3', 'title': 'Venue', 'result': 'HB 123 raised the limit to $25,000.'},
                                            {'id': 'T-4', 'title': 'Health', 'result': 'LDL cholesterol 190'}])
        self.assertEqual(len(out['saved']), 2)
        self.assertEqual(out['read'], 1)                          # the health report is not sent
        self.assertNotIn('cholesterol', seen['prompt'])
        rows = {r['status']: r for r in self.r.ledger('lease-dispute')}
        self.assertEqual(rows['resolved']['tasks'], ['T-4', 'T-3'])
        self.assertEqual(rows['resolved']['by'], 'seed')


class Replay(Base):
    """The Dec 8-10 shape, invented: a ledger seeded after the second task stops most later repeats."""
    def test_replay_saving(self):
        self.task('T-1'); self.task('T-2')
        early = ['Ohio HB 123 magistrate limit 2026', 'O.C.G.A. 44-7-14 venue corporation', '"Smith v. Jones" 123 Ga. App. 456']
        for q in early:
            self.r.record('google_search', q, 'T-1')
        self.r.findings('T-2', [{'question': 'Ohio HB 123 (Act 45) magistrate limit', 'answer': '$25,000 from Jan 1 2027', 'status': 'resolved', 'sources': ['a']},
                                {'question': 'O.C.G.A. 44-7-14 venue for a foreign corporation', 'answer': 'county of the registered office', 'status': 'resolved', 'sources': ['b']},
                                {'question': 'Smith v. Jones, 123 Ga. App. 456 holding', 'answer': 'long-arm reaches the attorney', 'status': 'resolved', 'sources': ['c']}])
        later = ['Ohio HB 123 2026 Act 45 enrolled', 'HB 123 magistrate $25,000 signed', 'O.C.G.A. § 44-7-14 text registered office',
                 'Smith v. Jones 123 Ga App 456 opinion', 'county magistrate filing fee', 'RPC 1.16(d) refund unearned']
        blocked = 0
        for i, q in enumerate(later):
            self.task('T-%d' % (3 + i))
            if self.r.guard('google_search', q, 'T-%d' % (3 + i), 'job'):
                blocked += 1
        self.assertEqual(blocked, 4)
        st = self.r.stats('lease-dispute')
        self.assertEqual(st['searches_avoided'], 4)


if __name__ == '__main__':
    unittest.main()
