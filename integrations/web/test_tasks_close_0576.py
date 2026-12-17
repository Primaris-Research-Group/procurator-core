"""0.57.6 (Dec 12): tasks that waited for the owner looked stuck forever (T-100, T-109, T-111; the dashboard's "Needs your
attention"). The broker now lists the browser tasks a background task prepared (work_job_browser_tasks), the dashboard can
close a waiting task (POST /api/tasks/T-N/close, taken by the plugin from the override queue), and a task closed a moment ago
is not listed again before the plugin has saved it.
"""
import json
import time
import unittest

from test_dashboard_0560 import Base


class BrowserTasksOfAJob(Base):
    def web_task(self, tid, session, status, activated=None, result=None):
        with self.b.db() as db:
            db.execute('INSERT INTO web_tasks(id,request_id,spec,hash,status,reviewed,activated,expires,steps_used,pending_action,context,result,no_progress,failures) '
                       'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,0,0)', (tid, 'req-' + tid, json.dumps({'session_id': session}), 'h', status, time.time(), activated, None, 0, None, None, result))

    def test_lists_the_tasks_its_browsers_prepared_with_approval_time(self):
        self.b.note_session_job('aaaa1111aaaa1111', 'T-111')
        self.b.note_session_job('bbbb2222bbbb2222', 'T-111/p2')          # a helper's browser counts for its task
        self.b.note_session_job('cccc3333cccc3333', 'T-109')
        t = time.time()
        self.web_task('1111111111111111', 'aaaa1111aaaa1111', 'complete', activated=t, result=json.dumps({'answer': 'Claim submitted, reference C-77'}))
        self.web_task('2222222222222222', 'bbbb2222bbbb2222', 'reviewed')
        self.web_task('3333333333333333', 'cccc3333cccc3333', 'stopped', activated=t)
        r = self.b.call('work_job_browser_tasks', {'job': 'T-111'}, True)
        got = {x['id']: x for x in r['tasks']}
        self.assertEqual(set(got), {'1111111111111111', '2222222222222222'})
        self.assertEqual((got['1111111111111111']['status'], got['1111111111111111']['final']), ('complete', True))
        self.assertAlmostEqual(got['1111111111111111']['activated'], t, places=3)
        self.assertEqual((got['2222222222222222']['final'], got['2222222222222222']['activated']), (False, None))
        self.assertNotIn('result', got['1111111111111111'], 'page content does not travel with the closing rule')
        self.assertEqual(self.b.call('work_job_browser_tasks', {'job': 'T-5'}, True), {'tasks': []})

    def test_owner_socket_only_and_task_ids_checked(self):
        with self.assertRaises(ValueError):
            self.b.call('work_job_browser_tasks', {'job': 'T-111'}, False)
        with self.assertRaises(ValueError):
            self.b.call('work_job_browser_tasks', {'job': "T-1' OR 1"}, True)


class CloseFromTheDashboard(Base):
    def put(self, tid, n, status, **kw):
        self.b.work.put({'id': tid, 'n': n, 'kind': 'job', 'status': status, 'title': 'Task ' + tid, 'created_ms': (time.time() - 3600) * 1000,
                         'finished_ms': (time.time() - 1800) * 1000, **kw})

    def test_close_button_posts_to_the_queue_the_plugin_takes(self):
        self.put('T-111', 111, 'needs_owner', blocked='needs_approval')
        self.put('T-112', 112, 'running')
        items = [i for i in self.dash.attention_items() if i['kind'] == 'task']
        self.assertEqual([i['id'] for i in items], ['task:T-111'])
        self.assertEqual(items[0]['close'], '/tasks/T-111/close')
        self.assertIn('It needs your approval. Answer it in Telegram, or close it here once it is handled.', items[0]['detail'])
        html = self.dash.attention_html()
        self.assertIn('data-post="/tasks/T-111/close"', html)
        self.assertNotIn('/jobcancel', html, 'no pointer to a command that refused these tasks')
        self.assertIn('data-post="/tasks/T-111/close"', self.dash.page_agent_list(), 'Agents › Tasks now has the same Close')
        self.assertNotIn('data-post="/tasks/T-112/close"', self.dash.page_agent_list(), 'a running task is stopped with /jobcancel, not closed')
        r = self.dash.api('POST', 'tasks/T-111/close', {}, None)
        self.assertTrue(r['ok']); self.assertIn('T-111 closed', r['message'])
        # listed no more while the plugin closes it (it saves the task as done within about 20 s)
        self.assertNotIn('task:T-111', [i['id'] for i in self.dash.attention_items()])
        self.assertEqual(self.b.call('agent_close_requests', {}, True)['tasks'][0]['task'], 'T-111')
        self.assertEqual(self.b.call('agent_close_requests', {}, True)['tasks'], [], 'taken once')
        self.assertEqual(self.b.call('agent_task_overrides', {'task': 'T-111'}, True)['overrides'], [], 'never applied at a work session')

    def test_bad_requests_are_refused(self):
        with self.assertRaises(ValueError):
            self.dash.api('POST', 'tasks/T-1x/close', {}, None)
        with self.assertRaises(Exception):
            self.b.call('agent_override', {'task': 'T-1', 'field': 'close', 'value': 'everything'}, True)
        with self.assertRaises(Exception):
            self.b.call('agent_close_requests', {}, False)

    def test_a_closed_task_shows_again_only_if_the_plugin_did_not_close_it(self):
        self.put('T-90', 90, 'needs_owner')
        self.dash.api('POST', 'tasks/T-90/close', {}, None)
        later = time.time() + 400
        self.b.agents.now = lambda: later
        self.assertIn('task:T-90', [i['id'] for i in self.dash.attention_items()], 'after 5 minutes the store decides again')


if __name__ == '__main__':
    unittest.main()
