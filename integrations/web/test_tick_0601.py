"""0.60.1 (Jan 1 2027, an insurer's e-signature page). A tick box was pressed on the link in its words, stayed empty, and the step said done. The
second press needed a PRESS AGAIN card, and a third was refused. And twice that evening the line "I ended that reply without an answer" came
right after a card. The press itself is in web-plugin/runner.tick.test.cjs."""
import json, tempfile, time, unittest
from pathlib import Path
import broker
from broker import Broker
from journal import idempotency_key, step_kind, tick_box

BOX = {'ref': 'e4', 'tag': 'input', 'type': 'checkbox', 'role': '', 'label': 'I have read and agree to the Consent', 'form_action': ''}
GO = {'ref': 'e5', 'tag': 'button', 'type': 'submit', 'role': '', 'label': 'Continue', 'form_action': ''}
def click(c, cls='commit', **more): return {'kind': 'click', 'ref': c['ref'], 'control': c, 'target_class': {'class': cls, 'reasons': []}, **more}


class Provider:
    def __init__(self): self.calls = []
    def telegram(self, m, *a): pass
    def telegram_delete(self, n): self.calls.append(('delete', n)); return True
    def telegram_status(self, text, n=None): self.calls.append(('edit', n, text)); return n


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.p = Provider(); self.b = Broker(Path(t.name) / 'b.sqlite3', self.p)


class Tick(Base):
    def test_a_tick_is_never_a_submission_a_button_still_is(self):
        self.assertEqual(step_kind(click(BOX), {}), 'click')
        self.assertEqual(step_kind(click({**BOX, 'tag': 'div', 'type': '', 'role': 'checkbox'}), {}), 'click')
        self.assertEqual(step_kind(click(GO), {}), 'submit')
        for other in ({**BOX, 'type': 'radio'}, {**BOX, 'tag': 'button', 'type': '', 'role': 'switch'}): self.assertFalse(tick_box(click(other)), other)
        self.assertFalse(tick_box({'kind': 'key', 'key': 'Enter', 'control': BOX, 'submits': GO}), 'Enter in a form sends the form')

    def test_a_box_pressed_before_the_update_is_offered_again_a_button_is_not(self):
        url = 'https://sign.example.com/doc'
        for c, free in ((BOX, True), (GO, False)):
            with self.b.db() as db:
                db.execute("INSERT INTO task_journal(task_id,session_id,plan_id,step_no,kind,cls,label,url,idempotency_key,ts,submitted_at) VALUES('s1','s1','p1',0,'submit','commit',?,?,?,?,?)",
                           (c['label'], url, idempotency_key('s1', 0, click(c), {'url': url}), time.time(), time.time()))
            found = self.b.journal.offer('s1', click(c), url, {'id': 's1'})
            self.assertEqual(found is None, free, c['label'])

    def test_what_the_assistant_is_told(self):
        plan = {'steps': [click(BOX), click(GO, 'final')]}
        r = {'ok': True, 'ticks': [{'ref': 'e4', 'ok': True, 'checked': True}]}; self.b.tick_note(r, plan)
        self.assertEqual(r['note'], '"I have read and agree to the Consent" is ticked now.')
        r = {'ok': False, 'note': 'Before.', 'ticks': [{'ref': 'e4', 'ok': False, 'checked': False}]}; self.b.tick_note(r, plan)
        self.assertTrue(r['note'].startswith('Before. "I have read and agree to the Consent" did not change: it is still empty. Nothing after it was pressed.'), r['note'])
        r = {'ok': True, 'ticks': [{'ref': 'e4', 'ok': True, 'checked': None}]}; self.b.tick_note(r, plan); self.assertNotIn('note', r, 'the page does not say')
        r = {'ok': True}; self.b.tick_note(r, plan); self.assertEqual(r, {'ok': True})


class TheLineAfterACard(Base):
    TEXT = {'text': 'I ended that reply without an answer. Please send it again.', 'unless_card': True}

    def test_a_card_just_before_takes_the_line_out_whatever_the_plugin_remembers(self):
        self.b.card_at = time.time() - 20
        self.assertEqual(self.b.call('chat_line', {'message_id': '7', **self.TEXT}, True), {'deleted': True})
        self.b.card_at = time.time() - broker.CARD_ANSWERS_S - 1
        self.assertEqual(self.b.call('chat_line', {'message_id': '8', **self.TEXT}, True), {'changed': True, 'message_id': '8'})
        self.b.card_at = time.time()
        self.assertEqual(self.b.call('chat_line', {'message_id': '9', 'text': 'What ran: 1 read.'}, True), {'changed': True, 'message_id': '9'}, 'not asked to look')
        self.assertEqual([c[0] for c in self.p.calls], ['delete', 'edit', 'edit'])

    def test_the_answer_that_says_a_card_went_out_is_what_counts(self):
        answers = iter([{'review_delivered_to_owner': False}, {'review_delivered_to_owner': True}])
        self.b._call = lambda *a: next(answers)
        self.b.call('x', {}); self.assertFalse(hasattr(self.b, 'card_at'))
        self.b.call('x', {}); self.assertLess(time.time() - self.b.card_at, 5)


if __name__ == '__main__': unittest.main()
