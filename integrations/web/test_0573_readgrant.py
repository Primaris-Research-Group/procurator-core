"""0.57.3 (B11, Dec 10 Leaveco leave): five /webtask approvals in one morning for read-only reads of the same website, across two
browser sessions. The owner's own approval of a read-only task now covers the next read-only tasks on the same website, browser and
saved login for 4 hours; anything that may type a form, buy, book or submit still gets its own card.

Since 0.58.4 a read-only task starts by itself on every browser unless the owner set /cards all; this approval still counts then,
so these tests run under /cards all."""
import json
import time
import unittest
import test_research as R
CONTEXT = R.CONTEXT


class AnApprovalCoversTheNextReadOnlyTask(unittest.TestCase):
    tearDown = R.ResearchTests.tearDown

    def setUp(self):
        R.ResearchTests.setUp(self)
        self.b.call('cards_mode', {'mode': 'all'}, True)

    def prepare(self, rid, **kw):
        args = {'request_id': rid, 'session_id': self.s['id'], 'title': 'Cable length', 'goal': 'Read the length of the USB-C cable.', 'mode': 'research', **kw}
        return self.b.call('task_prepare', args)['id']

    def review(self, tid):
        sent = len(self.p.messages)
        out = self.b.call('task_review', {'id': tid, 'runtime_context': CONTEXT})
        return out, self.p.messages[sent:]

    def test_a_second_read_only_task_starts_at_once_and_says_under_which_approval(self):
        tid = self.prepare('research-0573-2')
        out, told = self.review(tid)
        self.assertTrue(out['autostarted']); self.assertEqual(self.b.tasks.row(tid)['status'], 'active')
        self.assertTrue(told[0].startswith('READ-ONLY TASK STARTED — ' + tid + '\nUnder your approval of read-only task ' + self.id + ' at '))
        self.assertIn('Nothing to approve.', told[0]); self.assertIn('Stop: /webstop ' + tid, told[0])
        self.assertNotIn('/webtask', told[0])
        with self.b.db() as db:
            kinds = [r['kind'] for r in db.execute('SELECT kind FROM task_events WHERE task_id=?', (tid,))]
        self.assertIn('read_grant_reused', kinds); self.assertNotIn('activated', kinds)
        # a task started that way is not itself an approval: the window stays anchored at the owner's own /webtask
        with self.b.db() as db:
            db.execute("UPDATE task_events SET ts=? WHERE task_id=? AND kind='activated'", (time.time() - 4 * 3600 - 60, self.id))
        third = self.prepare('research-0573-3')
        out, told = self.review(third)
        self.assertEqual(out['status'], 'reviewed'); self.assertTrue(told[0].startswith('BROWSER TASK REVIEW — ' + third))

    def test_a_task_that_may_do_more_or_another_website_gets_its_card(self):
        tid = self.prepare('research-0573-4', mode='autonomous')
        out, told = self.review(tid)
        self.assertEqual(out['status'], 'reviewed'); self.assertIn('/webtask ' + tid, told[0])
        with self.b.db() as db:
            spec = json.loads(db.execute('SELECT spec FROM web_tasks WHERE id=?', (self.id,)).fetchone()['spec'])
            db.execute('UPDATE web_tasks SET spec=? WHERE id=?', (json.dumps({**spec, 'site_domain': 'other.example'}), self.id))
        other = self.prepare('research-0573-5')
        out, told = self.review(other)
        self.assertEqual(out['status'], 'reviewed'); self.assertIn('/webtask ' + other, told[0])


if __name__ == '__main__':
    unittest.main()
