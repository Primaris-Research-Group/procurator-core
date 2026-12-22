"""0.58.5 hotfix 10 (Dec 22): a new Outlook draft. The owner's subject and body (3,429 characters, 19 lines) took five requests: the
assistant used New mail beside the message list, did not find the boxes, and said Outlook would not take the text; inside a task
the same text was refused as "ask the owner for the value". Neutral text here. The driver's part runs in a real Chrome
(web-plugin/runner.outlook.compose.test.cjs)."""
import json
import tempfile
import unittest
from pathlib import Path

import broker as B
from broker import Broker, compose_boxes, text_sha
from task_policy import free_value_ok, long_entry
from test_outlook_tasks import Provider, OUTLOOK, MAIL
from test_tasks import CONTEXT

FULL = OUTLOOK + '/mail/deeplink/compose'
SUBJECT = 'Questions about the repair schedule for the lift'
BODY = 'Hello everyone,\n' + ''.join('%d. Point %d: which floor comes first, on what date, and who has the keys? “Quoted” words – and a dash.\n' % (i, i) for i in range(1, 25)) + 'Thank you,\nThe tenant'
TOOL_CONTEXT = {k: v for k, v in CONTEXT.items() if k != 'accountId'}


def ctl(ref, tag, label, **kw):
    return {'ref': ref, 'tag': tag, 'type': 'text' if tag == 'input' else '', 'role': '' if tag == 'input' else 'textbox', 'name': '', 'id': '', 'label': label, 'href': '',
            'form_action': '', 'disabled': False, 'checked': False, 'value': '', 'options': [], **({} if tag == 'input' else {'editable': True}), **kw}


def form(url=FULL, **kw):
    return {'url': url, 'title': 'Mail - Outlook', 'text': 'Send\nTo\nCc', 'frame_count': 0, 'page_errors': [], 'form_errors': [],
            'controls': [ctl('e0', 'button', 'Send', role='', editable=False), ctl('e1', 'div', 'To'), ctl('e2', 'div', 'Cc'),
                         ctl('e3', 'input', 'Subject', placeholder='Add a subject'), ctl('e4', 'div', 'Message body, press Alt+F10 to exit')], **kw}


class Desk(Provider):
    """An Outlook browser: a navigation opens the full-page form, which is drawn `late` page reads after it."""
    def __init__(self):
        super().__init__(); self.files = []; self.ops = []; self.late = 0; self.after = form()

    def run(self, s, operation, **kw):
        self.ops.append((operation, kw))
        if operation == 'act' and kw['steps'][0]['kind'] == 'navigate':
            self.snap = {**self.after, 'controls': []} if self.late else self.after
            return {'ok': True, 'snapshot': json.loads(json.dumps(self.snap))}
        if operation == 'snapshot' and self.snap.get('url') == self.after['url'] and self.late:
            self.late -= 1
            if not self.late: self.snap = self.after
        return super().run(s, operation, **kw)

    def telegram_file(self, data, filename, caption): self.files.append((filename, bytes(data)))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.p = Desk(); self.b = Broker(Path(self.tmp.name) / 't.sqlite3', self.p)
        self.s = self.b.call('open', {'request_id': 'compose-open-1', 'url': 'practice'})
        with self.b.db() as db: db.execute('UPDATE sessions SET origin=?,url=?,practice=0 WHERE id=?', (OUTLOOK, MAIL, self.s['id']))
        self.p.ops.clear(); self.b.COMPOSE_EVERY = 0; self.b.COMPOSE_WAIT = 0.4

    def compose(self, rid='draft-0001', **kw): return self.b.call('outlook_compose', {'request_id': rid, 'subject': SUBJECT, 'body': BODY, **kw})
    def steps(self, plan_id): return json.loads(self.b.plan(plan_id)['plan'])['steps']
    def acts(self): return [kw['steps'] for op, kw in self.p.ops if op == 'act']


class OneCard(Base):
    def test_one_call_opens_the_full_page_form_and_sends_one_card_with_the_whole_text(self):
        n = len(self.p.messages); out = self.compose()
        self.assertEqual(self.acts(), [[{'kind': 'navigate', 'url': FULL}]])                      # opened; nothing typed or pressed
        self.assertEqual([(x['kind'], x['control']['ref'], x['value']) for x in self.steps(out['id'])], [('fill', 'e3', SUBJECT), ('fill', 'e4', BODY)])
        cards = [m for m in self.p.messages[n:] if 'BROWSER ACTION REVIEW' in m]
        self.assertEqual(len(cards), 1); self.assertIn(SUBJECT, cards[0]); self.assertIn(text_sha(BODY)[:12], cards[0]); self.assertIn('/webapprove ' + out['id'], cards[0])
        self.assertEqual([d.decode() for _, d in self.p.files], [BODY])                            # every character, every line
        self.assertEqual((out['typed'], out['sent'], out['executed']), (False, False, False)); self.assertIn('Send is its own card', out['next'])

    def test_only_the_owners_approval_types_it_and_only_the_two_boxes(self):
        out = self.compose(); p = self.b.plan(out['id'])
        with self.assertRaises(ValueError): self.b.call('execute', {'id': p['id'], 'hash': p['hash'][:16]})      # the model's socket
        self.assertEqual(len(self.acts()), 1)
        self.assertEqual(self.b.call('execute', {'id': p['id'], 'hash': p['hash'][:16]}, True)['status'], 'completed')
        self.assertEqual([(x['kind'], x['control']['label']) for x in self.acts()[-1]], [('fill', 'Subject'), ('fill', 'Message body, press Alt+F10 to exit')])

    def test_the_same_call_again_keeps_its_card_and_a_changed_text_needs_a_new_id(self):
        first = self.compose(); n = len(self.p.messages); ops = len(self.p.ops)
        again = self.compose()
        self.assertEqual((again['id'], again['already_prepared']), (first['id'], True)); self.assertEqual((len(self.p.messages), len(self.p.ops)), (n, ops))
        with self.assertRaisesRegex(ValueError, 'another text'): self.compose(body=BODY + ' More.')

    def test_a_form_that_is_drawn_late_is_waited_for(self):
        self.b.COMPOSE_WAIT = 20; self.p.late = 9                                                  # Outlook counts as loaded long before the form is there
        self.assertEqual(self.compose()['status'], 'reviewed'); self.assertGreaterEqual(len([op for op, _ in self.p.ops if op == 'snapshot']), 9)

    def test_a_form_that_never_comes_ends_the_wait(self):
        self.p.late = 10**6
        with self.assertRaisesRegex(ValueError, 'its subject and body box was not recognised.*Text boxes on the page: none'): self.compose()


class NothingTyped(Base):
    def refused(self, words, **kw):
        n = len(self.p.messages)
        with self.assertRaisesRegex(ValueError, words) as e: self.compose(**kw)
        self.assertEqual(len(self.p.messages), n); self.assertFalse([x for st in self.acts() for x in st if x['kind'] != 'navigate'])
        return str(e.exception)

    def test_a_box_that_is_missing_or_twice_is_not_guessed(self):
        self.p.after = form(); self.p.after['controls'][4]['label'] = 'Write something'
        why = self.refused('compose_form_not_found: .*its body box was not recognised')
        self.assertIn('"Write something"', why); self.assertIn('ONE web_browser_prepare', why); self.assertIn('do not tell the owner that Outlook refuses', why)
        self.p.after = form(); self.p.after['controls'].append(ctl('e9', 'input', 'Subject'))
        self.refused('its subject box was not recognised', rid='draft-0002')

    def test_a_sign_in_page_is_named(self):
        self.p.after = form(url='https://login.microsoftonline.com/common/oauth2/authorize', controls=[ctl('e1', 'input', 'Enter your email')])
        self.refused('asking to sign in, so nothing was typed')

    def test_bad_requests_never_reach_the_browser(self):
        for kw in ({'rid': 'short'}, {'subject': ''}, {'body': '  \n '}, {'subject': 'Two\nlines'}, {'subject': 'x' * 256}, {'body': None}, {'body': 'x' * (B.FILL_MAX + 1)}, {'body': 'a\u202eb'}):
            with self.assertRaises(ValueError, msg=str(kw)[:60]): self.compose(**kw)
        self.assertEqual(self.p.ops, [])

    def test_only_in_an_open_outlook_browser(self):
        with self.b.db() as db: db.execute('UPDATE sessions SET origin=? WHERE id=?', ('https://example.org', self.s['id']))
        self.refused('No browser is open on Outlook.*call outlook_compose again'); self.refused('not on Outlook', id=self.s['id'])

    def test_an_unconfirmed_step_holds_it(self):
        out = self.compose()
        with self.b.db() as db: db.execute("UPDATE plans SET status='uncertain' WHERE id=?", (out['id'],))
        with self.assertRaisesRegex(ValueError, 'unconfirmed'): self.compose(rid='draft-0003')


class TheBoxes(unittest.TestCase):
    def find(self, *controls): return tuple(c and c['ref'] for c in compose_boxes({'controls': list(controls)}))

    def test_by_their_own_labels_in_english_and_spanish(self):
        for subject, body in (('Subject', 'Message body, press Alt+F10 to exit'), ('Add a subject', 'Message body'), ('Agregar un asunto', 'Cuerpo del mensaje'), ('Asunto', 'Cuerpo del mensaje, presione Alt+F10')):
            self.assertEqual(self.find(ctl('e1', 'input', subject), ctl('e2', 'div', body)), ('e1', 'e2'), subject)
        self.assertEqual(self.find(ctl('e1', 'input', '', placeholder='Add a subject'), ctl('e2', 'div', 'Message body')), ('e1', 'e2'))

    def test_never_a_look_alike(self):
        self.assertEqual(self.find(ctl('e1', 'input', 'Search by subject'), ctl('e2', 'div', 'Message body', editable=False, role='document'), ctl('e3', 'div', 'To')), (None, None))
        self.assertEqual(self.find(ctl('e1', 'input', 'Subject', disabled=True), ctl('e2', 'div', 'Message body', frame={'origin': 'https://ads.example.org'})), (None, None))


class ALongTextInATask(Base):
    ARGS = {'title': 'Outlook draft', 'goal': 'Create a new Outlook draft with the subject and body the owner gave. Do not send it.', 'mode': 'autonomous'}
    def prepare(self, rid, **kw): return self.b.call('task_prepare', {**self.ARGS, 'session_id': self.s['id'], 'request_id': rid, **kw})

    def test_preparing_a_task_with_it_never_says_shorten_it(self):
        for kw in ({'facts': [BODY]}, {'mode': 'exact', 'fields': [{'label': 'Message body', 'kind': 'fill', 'value': BODY}]}, {'mode': 'exact', 'fields': [{'label': 'Message body', 'kind': 'fill', 'value': 'One\nTwo'}]}):
            with self.assertRaisesRegex(ValueError, 'long_text: .*Do not shorten or split it.*outlook_compose') as e: self.prepare('ol-task-%d' % len(str(kw)), **kw)
            self.assertNotIn('Shorten it and send', str(e.exception))

    def test_a_step_with_it_asks_for_one_card_and_is_typed_after_it(self):
        self.p.snap = form(); t = self.prepare('ol-task-1', facts=['Subject: ' + SUBJECT])
        self.b.call('task_review', {'id': t['id'], 'runtime_context': TOOL_CONTEXT})
        self.b.call('task_activate', {'id': t['id'], 'hash': self.b.tasks.row(t['id'])['hash'][:16], 'context': CONTEXT}, True)
        step = lambda rid, v, ref='e4': self.b.call('task_step', {'id': t['id'], 'runtime_context': TOOL_CONTEXT, 'request_id': rid, 'steps': [{'kind': 'fill', 'ref': ref, 'value': v}]})
        self.assertEqual(step('ol-step-1', SUBJECT, 'e3')['status'], 'completed')                    # an approved fact: as before
        out = step('ol-step-2', BODY)
        self.assertEqual((out['status'], out['stop_reason']), ('needs_separate_review', 'long_text'))
        self.assertIn('The website did not refuse it', out['reason']); self.assertNotIn('do not guess', out['reason'])
        self.b.call('review', {'id': out['action_id']}); p = self.b.plan(out['action_id'])
        self.assertEqual(self.p.files[-1][1].decode(), BODY)
        self.assertEqual(self.b.call('execute', {'id': p['id'], 'hash': p['hash'][:16], 'context': CONTEXT}, True)['status'], 'completed')
        short = step('ol-step-3', 'Something the owner never gave')                                   # a short unlisted value: the ordinary refusal
        self.assertEqual(short['stop_reason'], 'value_not_approved'); self.assertIn('do not guess', short['reason'])

    def test_what_a_task_may_type_by_itself_is_unchanged(self):
        self.assertFalse(free_value_ok('y' * 301))
        plan = lambda v: {'steps': [{'kind': 'fill', 'value': v}]}
        self.assertTrue(long_entry(plan('y' * 301))); self.assertTrue(long_entry(plan('One\nTwo')))
        for v in ('short', 'my password is x ' + 'y' * 400, '4111 1111 1111 1111 ' + 'y' * 400, '123-45-6789 ' + 'y' * 400): self.assertFalse(long_entry(plan(v)), v[:30])


if __name__ == '__main__':
    unittest.main()
