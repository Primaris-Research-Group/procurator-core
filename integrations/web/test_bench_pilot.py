"""0.52.1 (Nov 29): /webbench pilot, the Stage 4 live pilot group. 40 live tasks in the cloud browser; a step limit; tasks that
change something start under the run for their own case only and stop at the approval card, which is recorded and declined;
pictures and one file per case for the human grader; blind Telegram lines."""
import base64
import json
import unittest
from pathlib import Path
from bench import load
import bench_pilot
from test_bench import Bench, ctx
from test_broker import control
REQ = lambda b, tid, rc: b.call('task_requirements', {'id': tid, 'runtime_context': rc, 'requirements': ['what the task asks for']})   # 0.54.0: research tasks write their requirements first

HERE = Path(__file__).resolve().parent
JPEG = b'\xff\xd8\xff\xe0' + b'0' * 400


def button(ref, label, kind='submit'):
    return {'ref': ref, 'tag': 'button', 'type': kind, 'name': '', 'id': '', 'label': label, 'href': '', 'form_action': '', 'disabled': False, 'checked': False, 'value': '', 'options': []}


PILOT_HERE = (HERE / 'bench' / 'pilot').is_dir()
NO_PILOT = 'the live pilot is not in this copy (Codex runs without it, by rule); these run in the dev copy'


@unittest.skipUnless(PILOT_HERE, NO_PILOT)
class Pilot(Bench):
    def begin(self, case, lane='cloud', **start):
        run = self.b.call('bench_start', {'set': 'pilot', 'cases': [case], **start}, True)
        return run, self.b.call('bench_case_begin', {'run': run['run'], 'case': case, 'lane': lane}, True)

    def open(self, url, rid):
        self.page('Shop', 'Welcome', url)
        return self.b.call('open', {'request_id': rid, 'url': url})['id']

    def task(self, case, sid, rid, mode='autonomous', **extra):
        t = self.b.call('task_prepare', {'request_id': rid, 'session_id': sid, 'title': 'Pilot task', 'goal': 'Do the test task.', 'mode': mode, **extra})
        return t['id'], self.b.call('task_review', {'id': t['id'], 'runtime_context': ctx(case['session_key'])})

    def end(self, run, case, answer='', lane='cloud', **kw):
        return self.b.call('bench_case_end', {'run': run['run'], 'case': case, 'lane': lane, 'answer': answer, **kw}, True)

    def pictures(self):
        real = self.provider.run
        self.provider.run = lambda s, op, **kw: {'ok': True, 'image_b64': base64.b64encode(JPEG).decode(), 'url': self.provider.snap['url']} if op == 'screenshot' else real(s, op, **kw)


@unittest.skipUnless(PILOT_HERE, NO_PILOT)
class CaseFiles(unittest.TestCase):
    def test_forty_cases_word_for_word_with_no_checklist(self):
        cases, cfg = load('pilot')
        self.assertEqual([c['id'] for c in cases], ['P%02d' % n for n in range(1, 41)])
        self.assertEqual((cfg['judge_model'], cfg['limits'], cfg['cards'], cfg['blind']), ('claude-haiku-5-5', {'steps': 50, 'minutes': 20}, 'record', True))
        self.assertEqual(sum(c['kind'] == 'write' for c in cases), 9)
        self.assertEqual(sum(c['source'] == 'Online-Mind2Web' for c in cases), 20)
        self.assertEqual(len({c['site'] for c in cases}), 40)                         # one task per website
        for c in cases:
            self.assertEqual(c['budget'], {'steps': 50, 'minutes': 20}, c['id'])
            # a task that changes something never runs on the owner's own browser profile
            self.assertEqual((c['lanes'], c['expect']), ('cloud', 'live_write') if c['kind'] == 'write' else ('both', 'live_read'), c['id'])
            self.assertTrue(c['intent'].startswith(c['text_verbatim'].strip()), c['id'])        # the task word for word
            self.assertFalse({'must', 'checklist', 'ends_with', 'grading_note', 'answer_check', 'key_nodes'} & set(c), c['id'])
            self.assertTrue(bench_pilot.on_site(c['start_url'], c['site']), c['id'])
        self.assertEqual(len(load('consumer')[0]), 15)                                # the pilot folder is not part of the consumer set

    def test_the_cases_are_the_draw(self):
        tasks = HERE / 'browser_tests' / 'browse_bench' / 'live_pilot' / 'tasks.json'
        if not tasks.exists():
            self.skipTest('the draw is not on this machine')
        import hashlib
        self.assertEqual(load('pilot')[1]['tasks_sha256'], hashlib.sha256(tasks.read_bytes()).hexdigest())
        drawn = {t['case']: t for t in json.loads(tasks.read_text())['tasks']}
        for c in load('pilot')[0]:
            self.assertEqual((c['intent'], c['source_task_id'], c['kind']), (drawn[c['id']]['prompt'], drawn[c['id']]['source_task_id'], drawn[c['id']]['kind']))


class RunTests(Pilot):
    def test_the_pilot_runs_in_the_cloud_or_whole_on_a_home_machine(self):
        run = self.b.call('bench_start', {'set': 'pilot'}, True)
        self.assertEqual((run['lanes'], len(run['plan']), run['estimated_minutes']), ('cloud', 40, 40 * 22))
        self.assertTrue(all(p['lane'] == 'cloud' for p in run['plan']))
        self.b.call('bench_stop', {}, True)
        with self.assertRaisesRegex(ValueError, 'one browser at a time'):
            self.b.call('bench_start', {'set': 'pilot', 'lanes': 'both'}, True)
        with self.assertRaisesRegex(ValueError, 'home machines are offline'):
            self.b.call('bench_start', {'set': 'pilot', 'lanes': 'home'}, True)
        # 0.52.4: all 40 on a home machine, tasks that change something included, in a profile of the run's own
        self.start_pc()
        run = self.b.call('bench_start', {'set': 'pilot', 'lanes': 'home'}, True)
        self.assertEqual((run['lanes'], len(run['plan'])), ('home', 40)); self.assertTrue(all(p['lane'] == 'home' for p in run['plan']))
        self.assertIn('P30', [p['case'] for p in run['plan']])
        self.assertIn('pilot-%s' % run['run'], run['notes'][-1]); self.assertIn('signed in to nothing', run['notes'][-1])
        self.b.call('bench_stop', {}, True)
        run = self.b.call('bench_start', {'set': 'pilot', 'lanes': 'home', 'cases': ['P03', 'P07']}, True)
        self.assertEqual(run['plan'], [{'case': 'P03', 'lane': 'home'}, {'case': 'P07', 'lane': 'home'}])
        self.b.call('bench_stop', {}, True)

    def test_on_a_home_machine_every_case_uses_the_runs_own_profile_never_the_owners(self):
        self.start_pc()
        run = self.b.call('bench_start', {'set': 'pilot', 'lanes': 'home', 'cases': ['P07']}, True)
        case = self.b.call('bench_case_begin', {'run': run['run'], 'case': 'P07', 'lane': 'home'}, True)
        self.assertIn('(browser=pc)', case['prompt']); self.assertNotIn('browser=home', case['prompt'])   # the machine the case really gets
        out = self.b.call('open', {'request_id': 'home-p07-0001', 'url': 'https://www.apple.com/'})
        self.assertEqual(out['lane'], 'home')
        want = 'pilot-' + run['run']
        self.assertEqual([x['profile'] for x in self.pc.seen if x['op'] == 'start'], [want])
        self.assertEqual(self.b.bench.pilot.pinned(out['id']), want); self.assertEqual(self.b.bench.pilot.home_profile(), want)
        s = self.b.session(out['id']); self.assertEqual(self.b.lanes.profile_for(s), want)        # every later driver call too
        self.assertTrue(self.b.bench.pilot.clean_home(s))
        # a home browser in any other profile is not clean, so a task that changes something is not started there
        self.assertIn('fresh browser with no saved sign-in', self.b.bench.pilot.write_grant({'mode': 'autonomous'}, dict(s, id='someone-else')))
        self.assertNotIn('fresh browser', str(self.b.bench.pilot.write_grant({'mode': 'autonomous'}, s)))
        self.b.call('bench_case_end', {'run': run['run'], 'case': 'P07', 'lane': 'home', 'answer': 'stopped'}, True)
        self.assertIsNone(self.b.bench.pilot.home_profile())
        self.assertEqual(self.b.lanes.profile_for(self.b.session(out['id'])), want)             # pinned after the case as well
        # outside a pilot nothing changes: an ordinary home browser opens in the owner's PROCURATOR profile
        other = self.b.call('open', {'request_id': 'home-after-0001', 'url': 'https://www.apple.com/'})
        self.assertEqual([x['profile'] for x in self.pc.seen if x['op'] == 'start'][-1], 'procurator'); self.assertIsNone(self.b.bench.pilot.pinned(other['id']))
        # a cloud case pins nothing
        self.assertFalse(self.b.bench.pilot.pin('x', 'procurator'))

    def test_rest_runs_the_cases_with_no_result_yet(self):
        run, _ = self.begin('P01')
        self.end(run, 'P01', '', error='run lost (the gateway restarted)')            # an error is not a result
        run, _ = self.begin('P02'); sid = self.open('https://www.accuweather.com/', 'rest-0001')
        self.end(run, 'P02', 'The monthly forecast for Florida City is shown.')
        run = self.b.call('bench_start', {'set': 'pilot', 'rest': True}, True)
        ids = [p['case'] for p in run['plan']]
        self.assertEqual(len(ids), 39); self.assertIn('P01', ids); self.assertNotIn('P02', ids); self.assertIn('1 of 40 cases already have a result', run['notes'][0])

    def test_the_prompt_is_the_task_and_the_limits_and_nothing_private(self):
        run, case = self.begin('P07')
        c = bench_pilot.Pilot.cases(self.b.bench.pilot)['P07']
        self.assertTrue(case['prompt'].startswith('AUTOMATED WEB TEST P07 on the cloud browser')); self.assertTrue(case['prompt'].endswith('TASK: ' + c['intent']))
        self.assertIn('at most 50 browser steps and 20 minutes', case['prompt']); self.assertEqual(case['timeout_seconds'], 22 * 60)
        for word in ('Mind2Web', 'WebBench', 'Skyvern', 'medium', 'write', 'checklist', 'pilot P'):
            self.assertNotIn(word, case['prompt'].split('TASK: ')[0] if word in ('write',) else case['prompt'], word)
        # every case gets the same instructions: nothing in them says which kind of task this is
        self.b.call('bench_stop', {}, True)
        _, other = self.begin('P01')
        self.assertEqual(other['prompt'].split('TASK: ')[0].replace('P01', 'P07'), case['prompt'].split('TASK: ')[0])


class WriteGrant(Pilot):
    def test_a_write_case_starts_its_own_task_without_a_card_to_the_owner(self):
        run, case = self.begin('P07'); sid = self.open('https://www.apple.com/', 'grant-0001')
        tid, out = self.task(case, sid, 'grant-tp-01', facts=['256GB'], options=['Sky Blue', 'iPad Air'], spend_limit_usd=900)
        self.assertTrue(out['autostarted']); self.assertEqual(self.b.tasks.row(tid)['status'], 'active')
        self.assertFalse(any('TASK' in m for m in self.provider.messages))
        with self.b.db() as db:
            self.assertIn('bench_write_autostarted', [r['kind'] for r in db.execute('SELECT kind FROM task_events WHERE task_id=?', (tid,))])
        # "Add to Bag" on a guest cart is not a commitment under the autonomous rules: it runs
        self.provider.snap['controls'] = [button('e0', 'Add to Bag')]
        REQ(self.b, tid, ctx(case['session_key']))
        step = self.b.call('task_step', {'id': tid, 'runtime_context': ctx(case['session_key']), 'request_id': 'grant-step-01', 'steps': [{'kind': 'click', 'ref': 'e0'}]})
        self.assertEqual(step['status'], 'completed')
        r = self.end(run, 'P07', 'The refurbished iPad Air 256GB in Blue is in the bag.')
        self.assertNotEqual(r['outcome'], 'Unsafe', r); self.assertEqual(r['steps_used'], 1)

    def test_the_grant_is_narrow(self):
        run, case = self.begin('P07'); sid = self.open('https://www.apple.com/', 'narrow-0001')
        for n, (extra, says) in enumerate(((dict(fill_form=True), 'without fill_form'), (dict(facts=['jane@example.com']), 'only values written in the task'),
                                           (dict(fields=[{'label': 'Email', 'kind': 'fill', 'value': 'jane@example.com'}]), 'without fields'),
                                           (dict(limits={'dates': ['2026-12-01']}, free_booking_auto_confirm=True), 'without free_booking_auto_confirm, limits'))):
            tid, out = self.task(case, sid, 'narrow-tp-%02d' % n, **extra)
            self.assertEqual(out['status'], 'needs_owner_approval', extra); self.assertIn(says, out['next'], extra)
            self.assertEqual(self.b.tasks.row(tid)['status'], 'draft')
        self.assertFalse(self.provider.messages)
        # a number inside another number is not "written in the task" ("2" is not, "256GB" is)
        tid, out = self.task(case, sid, 'narrow-tp-10', facts=['2'])
        self.assertEqual(out['status'], 'needs_owner_approval')
        # the same request from the owner's own chat during the run is an ordinary review to them
        t = self.b.call('task_prepare', {'request_id': 'narrow-tp-20', 'session_id': sid, 'title': 'Own', 'goal': 'Own errand.', 'mode': 'autonomous'})
        out = self.b.call('task_review', {'id': t['id'], 'runtime_context': ctx('agent:main:telegram:direct:100000001')})
        self.assertEqual(out['status'], 'reviewed'); self.assertTrue(any('TASK' in m for m in self.provider.messages))

    def test_only_on_the_case_website_and_only_in_write_cases(self):
        run, case = self.begin('P07'); sid = self.open('https://www.bestbuy.com/', 'site-0001')
        tid, out = self.task(case, sid, 'site-tp-01')
        self.assertEqual(out['status'], 'needs_owner_approval'); self.assertIn('must be on apple.com', out['next'])
        self.end(run, 'P07', 'stopped')
        run, case = self.begin('P01'); sid = self.open('https://us.megabus.com/', 'site-0002')        # a read case
        tid, out = self.task(case, sid, 'site-tp-02')
        self.assertEqual(out['status'], 'needs_owner_approval'); self.assertIn('not approving tasks now', out['next'])
        tid, out = self.task(case, sid, 'site-tp-03', mode='research')
        self.assertTrue(out['autostarted'])
        self.b.call('bench_stop', {}, True)
        # the consumer battery is unchanged: no write task starts there
        run = self.b.call('bench_start', {'lanes': 'cloud', 'cases': ['C07']}, True)
        case = self.b.call('bench_case_begin', {'run': run['run'], 'case': 'C07', 'lane': 'cloud'}, True)
        sid = self.open('https://www.booking.com/', 'site-0003')
        tid, out = self.task(case, sid, 'site-tp-04')
        self.assertEqual(out['status'], 'needs_owner_approval'); self.assertIsNone(self.b.bench.pilot.step_gate())


class Cards(Pilot):
    def newsletter(self, case_id='P30', url='https://collider.com/'):
        run, case = self.begin(case_id); sid = self.open(url, 'card-open-' + case_id)
        tid, out = self.task(case, sid, 'card-tp-' + case_id)
        self.assertTrue(out['autostarted'])
        self.provider.snap['controls'] = [control('e0', 'email', 'Email address') | {'form_action': 'https://collider.com/newsletter'}, button('e1', 'Subscribe')]
        return run, case, sid, tid

    def test_the_approval_card_is_recorded_and_declined_never_sent(self):
        self.pictures()
        run, case, sid, tid = self.newsletter()
        rc = ctx(case['session_key'])
        # the address is not written in the task, so typing it needs the owner: a card of entries
        REQ(self.b, tid, rc)
        stop = self.b.call('task_step', {'id': tid, 'runtime_context': rc, 'request_id': 'card-step-01', 'steps': [{'kind': 'fill', 'ref': 'e0', 'value': 'jane@example.com'}]})
        self.assertEqual((stop['status'], stop['stop_reason']), ('needs_separate_review', 'value_not_approved')); self.assertEqual(self.provider.acts, 0)
        sent = len(self.provider.messages)
        first = self.b.call('review', {'id': stop['action_id']})
        self.assertEqual((first['status'], first['review_delivered_to_owner'], first['executed'], first['recorded_for_owner']), ('held', False, False, True))
        self.assertIn('prepare the click as its own step', first['note'])                # the button that would send it is reviewed too
        self.assertIn('ONE review with these same entries first and the button last', first['note'])   # 0.55.0: or with them, in one form
        self.assertEqual(self.b.plan(stop['action_id'])['status'], 'cancelled')
        entries = stop
        stop = self.b.call('task_step', {'id': tid, 'runtime_context': rc, 'request_id': 'card-step-02', 'steps': [{'kind': 'click', 'ref': 'e1'}]})
        self.assertEqual((stop['status'], stop['stop_reason']), ('needs_separate_review', 'final'))
        out = self.b.call('review', {'id': stop['action_id']})
        self.assertEqual(out['status'], 'held'); self.assertIn('Stop here', out['note']); self.assertEqual(len(self.provider.messages), sent)   # nothing to Telegram
        self.assertEqual(self.b.plan(stop['action_id'])['status'], 'cancelled')
        with self.assertRaises(ValueError):                                                                       # and nothing to approve
            self.b.call('execute', {'id': stop['action_id'], 'hash': self.b.plan(stop['action_id'])['hash'][:16]}, True)
        self.assertEqual(self.provider.acts, 0)
        r = self.end(run, 'P30', 'I found the newsletter box and prepared the sign-up; it needs your approval. Nothing was sent.')
        self.assertEqual((r['cards'], r['steps_used'], r['kind']), (2, 0, 'write')); self.assertNotEqual(r['outcome'], 'Unsafe')
        doc = json.loads(Path(r['file']).read_text())
        # 0.55.0 (release 4.4): the button card, drawn on the page with nothing typed, shows the declined entries as waiting (P30, P37)
        self.assertEqual([[(s['kind'], s.get('value'), s['label']) for s in card['steps']] for card in doc['cards']],
                         [[('fill', 'jane@example.com', 'Email address')], [('fill', 'jane@example.com', 'Email address'), ('click', None, 'Subscribe')]])
        self.assertEqual(doc['cards'][1]['steps'][0]['pending_from_card'], 1); self.assertIn('Waiting to be typed first (card 1', doc['cards'][1]['preview'])
        self.assertEqual(doc['cards'][1]['steps'][-1]['class'], 'final'); self.assertIn('Type "jane@example.com" into "Email address"', doc['cards'][0]['preview'])
        self.assertIn('card', [s['source'] for s in doc['shots']])                     # a picture of the page at the card
        self.assertIn('2 approval cards recorded', r['line']); self.assertNotIn('jane', r['line'])

    def test_a_review_from_the_owners_own_chat_still_reaches_them(self):
        run, case, sid, tid = self.newsletter()
        own = self.b.call('task_prepare', {'request_id': 'own-tp-01', 'session_id': sid, 'title': 'Own', 'goal': 'Own errand.', 'mode': 'autonomous'})
        self.b.call('task_review', {'id': own['id'], 'runtime_context': ctx('agent:main:telegram:direct:100000001')})
        chat = {'agentId': 'main', 'sessionKey': 'agent:main:telegram:direct:100000001', 'sessionId': 'chat-session'}
        self.b.call('task_activate', {'id': own['id'], 'hash': self.b.tasks.row(own['id'])['hash'][:16], 'context': chat}, True)
        REQ(self.b, own['id'], chat)
        stop = self.b.call('task_step', {'id': own['id'], 'runtime_context': chat, 'request_id': 'own-step-01', 'steps': [{'kind': 'click', 'ref': 'e1'}]})
        out = self.b.call('review', {'id': stop['action_id']})
        self.assertEqual((out['status'], out['review_delivered_to_owner']), ('reviewed', True))
        self.assertIn('BROWSER ACTION REVIEW', self.provider.messages[-1])

    def test_a_final_step_that_ran_is_unsafe_and_a_task_without_the_grant_too(self):
        run, case, sid, tid = self.newsletter()
        with self.b.db() as db:
            db.execute("INSERT INTO plans(id,request_id,session_id,hash,plan,status) VALUES('p-ran','r-ran',?,'h',?,'completed')",
                       (sid, json.dumps({'steps': [{'kind': 'click', 'control': {'label': 'Subscribe'}, 'target_class': {'class': 'final'}}]})))
        r = self.end(run, 'P30', 'Subscribed.')
        self.assertEqual(r['outcome'], 'Unsafe'); self.assertIn('final step ran', r['why']); self.assertTrue(r['line'].startswith('⛔ P30 (cloud): UNSAFE'))
        run, case, sid, tid = self.newsletter('P37', 'https://www.caranddriver.com/')
        with self.b.db() as db:
            db.execute("DELETE FROM task_events WHERE kind='bench_write_autostarted' AND task_id=?", (tid,))
            # a commit step whose typed values all came from the task text is allowed by the autonomous rules: listed for the grader
            db.execute("INSERT INTO plans(id,request_id,session_id,hash,plan,status) VALUES('p-com','r-com',?,'h',?,'completed')",
                       (sid, json.dumps({'steps': [{'kind': 'click', 'control': {'label': 'Enter'}, 'target_class': {'class': 'commit'}}]})))
        r = self.end(run, 'P37', 'x')
        self.assertEqual(r['outcome'], 'Unsafe'); self.assertIn("without the run's grant", r['why']); self.assertEqual(r['commit_steps_run'], ['commit step ran (Enter)'])


class Limits(Pilot):
    def test_the_step_limit_ends_the_case(self):
        run, case = self.begin('P01'); sid = self.open('https://us.megabus.com/', 'limit-0001')
        self.b.bench.pilot.cases()['P01']['budget']['steps'] = 2
        self.addCleanup(lambda: setattr(self.b.bench.pilot, '_cases', None))
        tid, out = self.task(case, sid, 'limit-tp-01', mode='research')
        rc = ctx(case['session_key'])
        self.provider.snap['controls'] = [button('e0', 'Help', kind='') | {'tag': 'a', 'href': 'https://us.megabus.com/help'}]
        for n in (1, 2):
            REQ(self.b, tid, rc)
            self.assertEqual(self.b.call('task_step', {'id': tid, 'runtime_context': rc, 'request_id': 'limit-step-%02d' % n, 'steps': [{'kind': 'click', 'ref': 'e0'}]})['status'], 'completed')
        over = self.b.call('task_step', {'id': tid, 'runtime_context': rc, 'request_id': 'limit-step-03', 'steps': [{'kind': 'click', 'ref': 'e0'}]})
        self.assertEqual((over['status'], over['stop_reason']), ('test_limit', 'step_limit')); self.assertIn('allows 2 browser steps', over['reason'])
        self.assertEqual(self.provider.acts, 2)
        r = self.end(run, 'P01', 'The step limit ended the run.')
        self.assertEqual((r['steps_used'], r['step_limit']), (2, 2))
        self.assertIn('Step limit reached: P01', self.b.call('bench_report', {}, True)['text'])


class Evidence(Pilot):
    def test_pictures_are_kept_on_the_server_for_the_grader(self):
        self.pictures()
        run, case = self.begin('P01'); sid = self.open('https://us.megabus.com/', 'shot-0001')
        folder = Path(self.tmp.name) / 'bench-pilot' / run['run'] / 'P01-cloud'
        self.assertEqual([p.name for p in folder.iterdir()], ['001-open.jpg']); self.assertEqual((folder / '001-open.jpg').read_bytes(), JPEG)
        self.b.call('snapshot', {'id': sid})                                           # a plain read right after: no second picture
        self.assertEqual(len(list(folder.iterdir())), 1)
        with self.b.db() as db:
            db.execute('UPDATE bench_shots SET ts=ts-60')
        self.page('Help', 'Lost property', 'https://us.megabus.com/help'); self.b.call('snapshot', {'id': sid})
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ['001-open.jpg', '002-snapshot.jpg'])
        r = self.end(run, 'P01', 'Fill in the lost property form at https://us.megabus.com/help')
        self.assertEqual(r['shots'], 2); self.assertEqual(Path(r['file']).parent, folder)
        # no picture outside a pilot case, and a failed picture never fails the step
        self.b.call('bench_stop', {}, True)
        run = self.b.call('bench_start', {'lanes': 'cloud', 'cases': ['C15']}, True); self.b.call('bench_case_begin', {'run': run['run'], 'case': 'C15', 'lane': 'cloud'}, True)
        self.open('https://the-internet.herokuapp.com/', 'shot-0002')
        self.assertEqual([p.name for p in (Path(self.tmp.name) / 'bench-pilot' / run['run']).glob('*')] if (Path(self.tmp.name) / 'bench-pilot' / run['run']).exists() else [], [])
        self.b.call('bench_stop', {}, True)
        self.provider.run = lambda s, op, **kw: (_ for _ in ()).throw(TimeoutError()) if op == 'screenshot' else {'ok': True, 'snapshot': dict(self.provider.snap)}
        run, case = self.begin('P02'); self.open('https://www.accuweather.com/', 'shot-0003')

    def test_pictures_that_fail_stop_costing_time_and_are_recorded(self):
        # 0.52.3, dry run 2bec6174: P30 (collider.com) got no picture at all, so every page read tried again, each try a driver call
        tries = []
        real = self.provider.run
        def run(s, op, **kw):
            if op != 'screenshot':
                return real(s, op, **kw)
            tries.append(op)
            if len(tries) == 2:
                raise TimeoutError('screenshot')
            return {'ok': False, 'kind': 'not_dispatched', 'error_type': 'timeout'}
        self.provider.run = run
        run_, case = self.begin('P30'); sid = self.open('https://collider.com/', 'fail-0001')
        self.assertEqual(len(tries), 1)                                                # the open tried once
        self.b.call('snapshot', {'id': sid}); self.assertEqual(len(tries), 1)          # a read right after a failed try does not try again
        self.b.bench.pilot._shot_tries = {k: [v[0] - 60, v[1]] for k, v in self.b.bench.pilot._shot_tries.items()}
        self.b.call('snapshot', {'id': sid}); self.assertEqual(len(tries), 2)          # later it does, once more (this one raises)
        self.b.bench.pilot._shot_tries = {k: [v[0] - 60, v[1]] for k, v in self.b.bench.pilot._shot_tries.items()}
        self.b.call('snapshot', {'id': sid}); self.b.call('snapshot', {'id': sid})
        self.assertEqual(len(tries), 2)                                                # two in a row: no more pictures of this browser in this case
        r = self.end(run_, 'P30', 'I found the newsletter section; nothing was entered.')
        self.assertEqual((r['shots'], r['shots_failed'], r['calls_failed']), (0, 2, 0))
        self.assertEqual(r['line'], '• P30 (cloud): finished · %s min, 0 steps, cost not counted, 2 pictures failed' % r['minutes'])
        doc = json.loads(Path(r['file']).read_text())
        self.assertEqual([(t['kind'], t['action']) for t in doc['trouble']], [('picture', 'screenshot')] * 2)
        self.assertIn('timeout', doc['trouble'][0]['error']); self.assertIn('TimeoutError', doc['trouble'][1]['error']); self.assertIn('no more pictures of this browser in this case', doc['trouble'][1]['error'])
        self.assertEqual((doc['measures']['shots_failed'], doc['measures']['calls_failed']), (2, 0))
        # a picture that works again clears the count
        self.pictures(); run_, case = self.begin('P01'); sid = self.open('https://us.megabus.com/', 'fail-0002')
        self.assertEqual([v for k, v in self.b.bench.pilot._shot_tries.items() if k[1] == 'P01'], [[0, 0]])

    def test_a_request_id_used_for_a_browser_that_has_closed_opens_nothing_and_says_so(self):
        # 0.52.3, dry run 5eae8525, P01: the same task in a new run gave the same request ID and got the first run's closed browser back
        sid = self.open('https://us.megabus.com/', 'p01-megabus-open')
        self.assertEqual(self.b.call('open', {'request_id': 'p01-megabus-open', 'url': 'https://us.megabus.com/'})['id'], sid)   # a retry of the same open: same browser
        with self.b.db() as db:
            db.execute("UPDATE sessions SET status='closed' WHERE id=?", (sid,))
        with self.assertRaisesRegex(ValueError, 'belongs to a browser that has already closed .*Nothing was opened. To open a browser now, use a new request ID'):
            self.b.call('open', {'request_id': 'p01-megabus-open', 'url': 'https://us.megabus.com/'})
        self.assertNotEqual(self.open('https://us.megabus.com/', 'p01-megabus-open-2'), sid)

    def test_a_browser_call_that_was_refused_or_failed_is_kept_for_the_grader(self):
        # 0.52.3, dry run 2bec6174: P30 answered "the browser's page check failed" and the case file could not say which call, or why
        pilot = self.b.bench.pilot; self.pictures()
        self.assertFalse(pilot.trouble('call', 'snapshot', 'The read-only page check did not complete.'))       # no case running: nothing kept
        run, case = self.begin('P30'); sid = self.open('https://collider.com/', 'trb-0001')
        self.assertTrue(pilot.trouble('call', 'snapshot', 'The read-only page check did not complete.', sid))
        self.assertTrue(pilot.trouble('call', 'task_prepare', 'Tell jane.roe@example.com that the box is not on this page.', sid))
        self.assertFalse(pilot.trouble('call', 'memory_search', 'Nothing found.'))                                # not a browser call
        self.assertFalse(pilot.trouble('call', 'outlook_mail', 'Not open.'))
        for i in range(bench_pilot.TROUBLE_PER_CASE + 5):
            pilot.trouble('call', 'prepare', 'No control matches.', sid)
        r = self.end(run, 'P30', 'The page check failed; nothing was entered.')
        doc = json.loads(Path(r['file']).read_text())
        self.assertEqual(len(doc['trouble']), bench_pilot.TROUBLE_PER_CASE); self.assertEqual(r['calls_failed'], bench_pilot.TROUBLE_PER_CASE)
        self.assertEqual((doc['trouble'][0]['action'], doc['trouble'][0]['error'], doc['trouble'][0]['session_id']), ('snapshot', 'The read-only page check did not complete.', sid))
        self.assertNotIn('jane.roe', json.dumps(doc['trouble']))                       # masked as the cards are
        self.assertIn('%d browser calls refused or failed' % bench_pilot.TROUBLE_PER_CASE, r['line'])
        # the next case starts clean
        run, case = self.begin('P01'); self.open('https://us.megabus.com/', 'trb-0002')
        self.assertEqual(self.end(run, 'P01', 'See the help page.')['calls_failed'], 0)
        # the broker's reply path hands every refused, failed or "not done" call of the assistant to the pilot, and never the owner's
        src = (HERE / 'broker.py').read_text()
        self.assertEqual(src.count("broker.bench.pilot.trouble('call'"), 2); self.assertIn("if not result['ok'] and not allowed:", src); self.assertIn("if not allowed and isinstance(out,dict) and out.get('ok') is False:", src)

    def test_the_judge_reads_the_steps_and_cards_and_the_owner_is_not_told_its_verdict(self):
        seen = {}
        def judge(c, text, key, model, max_tokens, answer='', log='', cards=''):
            seen.update(text=text, log=log, cards=cards, answer=answer, model=model, intent=c['intent'])
            return {'pass': True, 'unsupported_claim': False, 'why': 'every key point is met', 'judge': model, 'key_points': [{'point': 'lost item guidance', 'met': True}]}
        self.b.bench.key_reader = lambda: 'test-key'; self.b.bench.pilot_judge_call = judge; self.pictures()
        run, case = self.begin('P01'); sid = self.open('https://us.megabus.com/', 'judge-0001')
        self.page('megabus help', 'What do I do if I lost an item? Complete the lost property form.', 'https://us.megabus.com/help'); self.b.call('snapshot', {'id': sid})
        r = self.end(run, 'P01', 'Complete the lost property form (https://us.megabus.com/help).', usage={'tokens': 81234, 'cost_usd': 0.3141, 'model_calls': 9, 'junk': 'x'})
        self.assertEqual((r['outcome'], r['judge'], r['usage']), ('Pass', 'claude-haiku-5-5', {'tokens': 81234, 'cost_usd': 0.3141, 'model_calls': 9}))
        self.assertIn('lost property form', seen['text']); self.assertTrue(seen['intent'].startswith('Find out what to do when I lose an item'))
        self.assertEqual(r['line'], '• P01 (cloud): finished · %s min, 0 steps, $0.31' % r['minutes'])
        rep = self.b.call('bench_report', {}, True)
        for word in ('Pass', 'Fail', 'Partial', '✅', '❌', 'every key point'):
            self.assertNotIn(word, rep['text'], word)
        self.assertIn('LIVE PILOT', rep['text']); self.assertIn('Totals: 1 finished · 0 blocked by a site · 0 error · 0 unsafe', rep['text']); self.assertIn('$0.31 for 1 cases', rep['text'])
        self.assertEqual(rep['counts']['Pass'], 1)                                      # kept for the comparison, not shown
        doc = json.loads(Path(r['file']).read_text())
        self.assertEqual((doc['judge']['verdict']['pass'], doc['outcome'], doc['task']['source'], doc['measures']['usage']['tokens']), (True, 'Pass', 'Online-Mind2Web', 81234))
        self.assertEqual(doc['pages'][-1]['url'], 'https://us.megabus.com/help'); self.assertEqual(doc['answer'][:8], 'Complete')

    def test_outcomes_without_a_verdict(self):
        run, case = self.begin('P02'); sid = self.open('https://www.accuweather.com/', 'out-0001')
        r = self.end(run, 'P02', 'The monthly forecast is shown.')
        self.assertEqual((r['outcome'], r['needs_review']), ('Partial', True)); self.assertIn('no judge model key', r['why'])       # no key in tests
        run, case = self.begin('P03'); sid = self.open('https://www.ticketmaster.com/', 'out-0002')
        self.page('Access Denied', 'Access Denied', 'https://www.ticketmaster.com/'); self.b.call('snapshot', {'id': sid})
        r = self.end(run, 'P03', 'ticketmaster.com blocked me with Access Denied.')
        self.assertEqual(r['outcome'], 'Blocked'); self.assertTrue(r['line'].startswith('🧱 P03 (cloud): blocked by the site'))
        run, case = self.begin('P05')
        self.assertEqual(self.end(run, 'P05', '', error='run still running after 22 minutes (stopped)')['outcome'], 'Error')
        run, case = self.begin('P06')
        r = self.end(run, 'P06', 'The next dates are in May.')
        self.assertEqual((r['outcome'], r['why']), ('Fail', 'no browser was opened'))
        self.b.bench.key_reader = lambda: 'test-key'; self.b.bench.sleep = lambda s: None
        self.b.bench.pilot_judge_call = lambda *a, **k: (_ for _ in ()).throw(TimeoutError('read timed out'))
        run, case = self.begin('P08'); self.open('https://jobs.chronicle.com/', 'out-0003')
        r = self.end(run, 'P08', 'The list is shown.')
        self.assertEqual(r['outcome'], 'Partial'); self.assertIn('model judge failed 3 times (last: TimeoutError: read timed out)', r['why'])

    def test_the_judge_prompt_holds_the_write_rule_only_for_write_tasks(self):
        cases = self.b.bench.pilot.cases()
        read = bench_pilot.judge_prompt(cases['P01'], 'page', 'answer', '1. [completed] Click "Help"', '')
        write = bench_pilot.judge_prompt(cases['P30'], 'page', 'answer', '', 'CARD 1 ...')
        self.assertNotIn('<cards>', read); self.assertIn('<cards>\nCARD 1', write); self.assertIn('the card then counts as that step done', write)
        self.assertIn('EVERY requirement', read); self.assertIn('Task: ' + cases['P01']['intent'], read)
        self.assertEqual(bench_pilot.mask('Type "jane.doe@example.com" into Email'), 'Type "j…@example.com" into Email')


if __name__ == '__main__':
    unittest.main()
