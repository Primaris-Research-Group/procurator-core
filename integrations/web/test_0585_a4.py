"""0.58.5 A4 (Dec 18: 18 refusals in 16 cases; Dec 17: 5): "Unknown browser task" at web_task_requirements, sent with a browser ID or
a made-up name. A browser ID with exactly one open task of this conversation now resolves to that task, and the reply carries the
task ID; a browser with no open task says to call web_task_prepare first; two open tasks are not guessed between; anything else
keeps the error and says where task IDs come from. A task or browser of another conversation is never resolved and never named.
"""
import unittest

from test_0540 import Base, CONTEXT

OTHER = {**CONTEXT, 'sessionKey': 'agent:main:telegram:direct:100000002', 'sessionId': 'other-session'}


class UnknownTask(Base):
    def requirements(self, ident, context=CONTEXT):
        return self.b.call('task_requirements', {'id': ident, 'runtime_context': context, 'requirements': ['the price as shown']})

    def second_task(self, context=CONTEXT):
        """Another task on the same browser, started by the owner: the first one is paused for it (task_controller.start)."""
        t = self.b.call('task_prepare', {'request_id': 'research-0585-a4', 'session_id': self.s['id'], 'title': 'Museum hours',
                                         'goal': 'Read the opening hours of the city museum.', 'mode': 'research', 'facts': ['city museum'], 'max_steps': 10})
        self.b.call('task_review', {'id': t['id']}); r = self.b.tasks.row(t['id'])
        self.b.call('task_activate', {'id': t['id'], 'hash': r['hash'][:16], 'context': context}, True)
        self.assertEqual(self.b.tasks.row(self.id)['status'], 'paused')
        return t['id']

    def first_task_done(self):
        """The task from setUp ends and its browser stays open, as a home browser does after a task (task_controller.end_browser).
        (/webstop would also close the test's practice browser.)"""
        with self.b.db() as db:
            db.execute("UPDATE web_tasks SET status='complete' WHERE id=?", (self.id,))

    def test_a_browser_id_with_one_open_task_of_this_conversation_is_that_task(self):
        out = self.requirements(self.s['id'])
        self.assertEqual(out['id'], self.id)
        self.assertEqual(out['resolved'], {'browser': self.s['id'], 'id': self.id})
        self.assertIn('use id=%s' % self.id, out['next'])
        self.assertEqual(self.b.tasks.requirements(self.id), ['the price as shown'])

    def test_a_browser_id_with_no_open_task_says_to_prepare_one(self):
        self.first_task_done()
        with self.assertRaisesRegex(ValueError, r'No task yet for browser %s: call web_task_prepare first \(mode research for read-only work\)' % self.s['id']):
            self.requirements(self.s['id'])

    def test_a_browser_whose_only_task_waits_to_start_says_so_and_does_not_lead_to_a_second_draft(self):
        """web_task_prepare returns the same draft only for the same request ID and scope; a new request ID makes a second draft (a
        second card for the owner). A browser whose only task has not started yet is not "no task": its ID is the one prepare
        returned. The draft has no conversation yet, so it is not named."""
        self.first_task_done()
        draft = self.b.call('task_prepare', {'request_id': 'research-0585-draft', 'session_id': self.s['id'], 'title': 'Museum hours',
                                             'goal': 'Read the opening hours of the city museum.', 'mode': 'research', 'facts': ['city museum'], 'max_steps': 10})['id']
        self.assertEqual(self.b.tasks.row(draft)['status'], 'draft')
        with self.b.db() as db:
            before = db.execute('SELECT COUNT(*) n FROM web_tasks').fetchone()['n']
        with self.assertRaises(ValueError) as e:
            self.requirements(self.s['id'])
        said = str(e.exception)
        # a draft records no conversation, so it may be another conversation's: the answer is right either way
        self.assertIn('A task on browser %s is waiting to start. If you prepared a task for this browser, use the task ID web_task_prepare '
                      'returned (the same request_id and scope return it again); if you did not, call web_task_prepare' % self.s['id'], said)
        self.assertNotIn('Do not prepare another', said)
        self.assertNotIn('web_task_prepare first', said); self.assertNotIn(draft, said)
        with self.b.db() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) n FROM web_tasks').fetchone()['n'], before)

    def test_a_browser_with_two_open_tasks_is_not_guessed(self):
        b = self.second_task()
        with self.assertRaises(ValueError) as e:
            self.requirements(self.s['id'])
        said = str(e.exception)
        self.assertIn('Unknown browser task', said); self.assertIn('2 open tasks', said)
        self.assertIn(self.id, said); self.assertIn(b, said)
        self.assertEqual(self.b.tasks.requirements(self.id), []); self.assertEqual(self.b.tasks.requirements(b), [])

    def test_anything_else_says_where_task_ids_come_from(self):
        for ident in ('cable-price-task', 'T-1', 'f' * 16):
            with self.subTest(ident=ident):
                with self.assertRaisesRegex(ValueError, r'Unknown browser task\. Task IDs come from web_task_prepare'):
                    self.requirements(ident)

    def test_another_conversations_browser_is_never_resolved_or_named(self):
        with self.assertRaises(ValueError) as e:
            self.requirements(self.s['id'], OTHER)
        said = str(e.exception)
        self.assertIn('Unknown browser task. Task IDs come from web_task_prepare', said)
        self.assertNotIn(self.id, said); self.assertNotIn('web_task_prepare first', said)
        self.assertEqual(self.b.tasks.requirements(self.id), [])

    def test_another_conversations_task_id_is_never_resolved(self):
        with self.assertRaisesRegex(ValueError, 'bound to another conversation'):
            self.requirements(self.id, OTHER)
        self.assertEqual(self.b.tasks.requirements(self.id), [])

    def test_a_shared_browser_resolves_to_this_conversations_task_and_never_names_the_other(self):
        b = self.second_task(OTHER)
        out = self.requirements(self.s['id'])
        self.assertEqual(out['id'], self.id); self.assertNotIn(b, str(out))
        out = self.requirements(self.s['id'], OTHER)
        self.assertEqual(out['id'], b); self.assertNotIn(self.id, str(out))


if __name__ == '__main__':
    unittest.main()
