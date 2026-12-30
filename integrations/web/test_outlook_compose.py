"""0.58.5 hotfix 10 and 11 (Dec 22): writing in Outlook. One morning's requests (a new message of 3,429 characters, seven recipients,
a reply inside a thread) took a dozen tries: the assistant typed beside the message list, where a box outside the page's first 120
controls cannot be reached without a search; a task refused the long text as "ask the owner for the value"; the agent of a
background task had no way to write in Outlook at all; and a finished draft task stayed open and was taken up again by the worker.
Neutral text here. The driver's part runs in a real Chrome (web-plugin/runner.outlook.compose.test.cjs)."""
import json
import tempfile
import time
import unittest
from pathlib import Path

import broker as B
import task_controller as tc
from agent_profiles import Agents
from broker import Broker, compose_boxes, compose_buttons, outlook_addresses, text_sha
from task_policy import free_value_ok, long_entry
from test_outlook_tasks import Provider, OUTLOOK, MAIL
from test_tasks import CONTEXT

FULL = OUTLOOK + '/mail/deeplink/compose'
SUBJECT = 'Questions about the repair schedule for the lift'
BODY = 'Hello everyone,\n' + ''.join('%d. Point %d: which floor comes first, on what date, and who has the keys? “Quoted” words – and a dash.\n' % (i, i) for i in range(1, 25)) + 'Thank you,\nThe tenant'
TOOL_CONTEXT = {k: v for k, v in CONTEXT.items() if k != 'accountId'}
ROW = 'AAQkAGI5' + 'x' * 70 + '=='
ANA = {'from': 'Rivera, Ana', 'date': 'Wed 12/16/2026 9:28 AM', 'to': 'Owner, The', 'body': 'Please confirm.'}
MINE = {'from': 'Owner, The', 'date': 'Thu 12/17/2026 2:05 PM', 'to': 'Park, Lee', 'body': 'For your records.'}


def ctl(ref, tag, label, **kw):
    box = tag in ('input', 'div')
    return {'ref': ref, 'tag': tag, 'type': 'text' if tag == 'input' else '', 'role': 'textbox' if tag == 'div' else '', 'name': '', 'id': '', 'label': label, 'href': '',
            'form_action': '', 'disabled': False, 'checked': False, 'value': '', 'options': [], **({'editable': True} if tag == 'div' else {}), **kw}


class Desk(Provider):
    """An Outlook browser. `where` is the page: 'list' (mail beside the message list, with the open conversation) or 'full' (the
    full-page form). The form's boxes are there once it is open and `late` page reads have passed. `big`: the page has more
    controls than a read lists, so a box or a message's button is listed only by a read that searches for its name."""
    def __init__(self):
        super().__init__(); self.files = []; self.ops = []; self.where = 'list'; self.form = False; self.late = 0; self.big = False
        self.mails = [ANA]; self.cc = True; self.away = None; self.pressed = []; self.typed = []; self.body_label = 'Message body, press Alt+F10 to exit'

    def view(self, find=None):
        if self.away: return {'url': self.away, 'title': 'Sign in', 'text': '', 'controls': [ctl('e1', 'input', 'Enter your email')], 'frame_count': 0, 'page_errors': [], 'form_errors': []}
        full = self.where == 'full'; c = []
        if not full:
            c += [ctl('e1', 'button', 'New mail'), ctl('e2', 'button', 'Reply'), ctl('e3', 'button', 'Reply all'), ctl('e4', 'button', 'Forward'), ctl('e5', 'input', 'Search', role='combobox')]
            for i, m in enumerate(self.mails):
                near = '%s To: %s %s' % (m['from'], m['to'], m['date'])
                c += [ctl('e%d' % (20 + 3 * i), 'button', 'Reply', near=near), ctl('e%d' % (21 + 3 * i), 'button', 'Reply all', near=near), ctl('e%d' % (22 + 3 * i), 'button', 'Forward', near=near)]
        if self.form and not self.late:
            c += [ctl('e60', 'button', 'Send'), ctl('e61', 'div', 'To')] + ([ctl('e62', 'div', 'Cc')] if self.cc else []) + \
                 ([ctl('e63', 'input', 'Subject', placeholder='Add a subject')] if full else []) + [ctl('e64', 'div', self.body_label)]
        snap = {'url': FULL if full else MAIL, 'title': 'Mail - Outlook', 'text': 'Mail', 'frame_count': 0, 'page_errors': [], 'form_errors': [], 'total_control_count': len(c)}
        if self.big and not full:
            want = (find or '').lower()
            listed = [x for x in c if (want and want in x['label'].lower()) or x['ref'] in ('e1', 'e2', 'e3', 'e4', 'e5')]
            snap.update(controls_truncated=True, total_control_count=300, **({'find': want} if want else {})); c = listed
        return {**snap, 'controls': c}

    def run(self, s, operation, **kw):
        self.ops.append((operation, kw))
        if operation == 'page_tool': return {'ok': True, 'url': MAIL, 'result': {'id': ROW, 'subject': 'Lift', 'messages': json.loads(json.dumps(self.mails)), 'message_count': len(self.mails)}}
        if operation == 'snapshot':
            if self.form and self.late: self.late -= 1
            return {'ok': True, 'snapshot': self.view(kw.get('find'))}
        if operation == 'act':
            for st in kw['steps']:
                if st['kind'] == 'navigate': self.where = 'full'; self.form = True
                elif st['kind'] == 'click': self.pressed.append((st['control']['ref'], st['control']['label'], kw.get('find'))); self.form = True
                elif st['kind'] == 'fill': self.typed.append((st['control']['label'], st['value'], kw.get('find')))
            return {'ok': True, 'snapshot': self.view(kw.get('find')), 'fills': []}
        return {'ok': True, 'snapshot': self.view()}

    def telegram_file(self, data, filename, caption): self.files.append((filename, bytes(data)))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.p = Desk(); self.b = Broker(Path(self.tmp.name) / 't.sqlite3', self.p)
        self.s = self.b.call('open', {'request_id': 'compose-open-1', 'url': 'practice'})
        with self.b.db() as db: db.execute('UPDATE sessions SET origin=?,url=?,practice=0 WHERE id=?', (OUTLOOK, MAIL, self.s['id']))
        self.p.ops.clear(); self.b.COMPOSE_EVERY = 0; self.b.COMPOSE_WAIT = 0.4; self.n = 0

    def compose(self, rid=None, **kw):
        self.n += 1
        return self.b.call('outlook_compose', {'request_id': rid or 'draft-%04d' % self.n, **({'subject': SUBJECT, 'body': BODY} if kw.get('mode', 'new') == 'new' else {}), **kw})
    def steps(self, plan_id): return json.loads(self.b.plan(plan_id)['plan'])['steps']
    def cards(self): return [m for m in self.p.messages if 'BROWSER ACTION REVIEW' in m]
    def approve(self, out):
        p = self.b.plan(out['id']); return self.b.call('execute', {'id': p['id'], 'hash': p['hash'][:16]}, True)
    def navigations(self): return [kw['steps'] for op, kw in self.p.ops if op == 'act' and kw['steps'][0]['kind'] == 'navigate']


class ANewMessage(Base):
    def test_one_call_opens_the_full_page_form_and_sends_one_card_with_the_whole_text(self):
        out = self.compose()
        self.assertEqual(self.navigations(), [[{'kind': 'navigate', 'url': FULL}]]); self.assertEqual((self.p.pressed, self.p.typed), ([], []))
        self.assertEqual([(x['kind'], x['control']['ref'], x['value']) for x in self.steps(out['id'])], [('fill', 'e63', SUBJECT), ('fill', 'e64', BODY)])
        card = self.cards(); self.assertEqual(len(card), 1)
        self.assertIn(SUBJECT, card[0]); self.assertIn(text_sha(BODY)[:12], card[0]); self.assertIn('/webapprove ' + out['id'], card[0]); self.assertIn('New Outlook message', card[0])
        self.assertEqual([d.decode() for _, d in self.p.files], [BODY])                            # every character, every line
        self.assertEqual((out['typed'], out['sent'], out['executed'], out['will_type']), (False, False, False, 'subject, body'))
        self.assertIn('Send is its own card', out['next']); self.assertLess(len(json.dumps(out)), 2500)   # no page read comes back with it

    def test_recipients_go_on_the_same_card_after_the_text(self):
        out = self.compose(to=['ana.rivera@example.org', ' lee.park@example.org ', 'ANA.RIVERA@example.org'], cc=['office@example.org'])
        self.assertEqual([(x['control']['label'], x['value']) for x in self.steps(out['id'])][2:], [('To', 'ana.rivera@example.org; lee.park@example.org'), ('Cc', 'office@example.org')])
        self.assertEqual(len(self.cards()), 1); self.assertIn('ana.rivera@example.org; lee.park@example.org', self.cards()[0])
        self.assertEqual(self.approve(out)['status'], 'completed'); self.assertEqual([l for l, _, _ in self.p.typed], ['Subject', self.p.body_label, 'To', 'Cc'])

    def test_a_name_is_not_an_address(self):
        for bad in (['Ana Rivera'], ['ana.rivera@example'], ['a@b.org; c@d.org'], 'ana@example.org', ['x'] * 26, [7]):
            with self.assertRaises(ValueError, msg=str(bad)[:40]): self.compose(to=bad)
        with self.assertRaisesRegex(ValueError, 'address_needed: "Ana Rivera" in cc.*can match several people.*outlook_mail'): self.compose(cc=['Ana Rivera'])
        self.assertEqual(self.p.ops, []); self.assertEqual(outlook_addresses(None, 'to'), [])

    def test_only_the_owners_approval_types_it(self):
        out = self.compose(); p = self.b.plan(out['id'])
        with self.assertRaises(ValueError): self.b.call('execute', {'id': p['id'], 'hash': p['hash'][:16]})      # the model's socket
        self.assertEqual(self.p.typed, []); self.assertEqual(self.approve(out)['status'], 'completed')
        self.assertEqual([l for l, _, _ in self.p.typed], ['Subject', self.p.body_label]); self.assertEqual(self.p.pressed, [])   # Send is never pressed

    def test_the_same_call_again_keeps_its_card_and_a_changed_text_needs_a_new_id(self):
        first = self.compose('draft-same'); n = len(self.p.messages); ops = len(self.p.ops)
        again = self.compose('draft-same')
        self.assertEqual((again['id'], again['already_prepared']), (first['id'], True)); self.assertEqual((len(self.p.messages), len(self.p.ops)), (n, ops))
        with self.assertRaisesRegex(ValueError, 'another text'): self.compose('draft-same', body=BODY + ' More.')

    def test_a_form_that_is_drawn_late_is_waited_for_and_one_that_never_comes_ends_the_wait(self):
        self.b.COMPOSE_WAIT = 20; self.p.late = 9
        self.assertEqual(self.compose()['status'], 'reviewed')
        self.b.COMPOSE_WAIT = 0.3; self.p.late = 10**6; self.p.where = 'list'; self.p.form = False
        with self.assertRaisesRegex(ValueError, r'compose_form_not_found: the subject and body box .*\(page /mail/deeplink/compose, 0 controls\).*Text boxes listed: none') as e: self.compose()
        self.assertIn('do not ask him to open, pop out or paste anything', str(e.exception))


class NothingTyped(Base):
    def refused(self, words, **kw):
        n = len(self.p.messages)
        with self.assertRaisesRegex(ValueError, words) as e: self.compose(**kw)
        self.assertEqual(len(self.p.messages), n); self.assertEqual(self.p.typed, [])
        return str(e.exception)

    def test_a_box_that_is_missing_or_twice_is_not_guessed(self):
        self.p.body_label = 'Write something'
        why = self.refused('compose_form_not_found: the body box .*was not recognised')
        self.assertIn('"Write something"', why); self.assertIn('Do not tell the owner that Outlook refuses', why)

    def test_a_sign_in_page_is_named(self):
        self.p.away = 'https://login.microsoftonline.com/common/oauth2/authorize'
        self.refused('asking to sign in, so nothing was typed')

    def test_bad_requests_never_reach_the_browser(self):
        for kw in ({'rid': 'short'}, {'subject': ''}, {'body': '  \n '}, {'subject': 'Two\nlines'}, {'subject': 'x' * 256}, {'body': 'x' * (B.FILL_MAX + 1)}, {'body': 'a\u202eb'}, {'mode': 'send'},
                   {'mode': 'reply', 'body': 'x', 'subject': 'S', 'message_id': ROW}, {'mode': 'reply', 'message_id': ROW}, {'mode': 'reply', 'body': 'x', 'to': ['a@example.org'], 'message_id': ROW},
                   {'mode': 'forward', 'body': 'x', 'message_id': ROW}, {'mode': 'reply', 'body': 'x'}, {'mode': 'reply', 'body': 'x', 'message_id': '"]; x' + 'a' * 20}, {'mode': 'open'}):
            with self.assertRaises(ValueError, msg=str(kw)[:60]): self.compose(**kw)
        self.assertEqual([op for op, _ in self.p.ops if op != 'snapshot'], [])

    def test_only_in_an_open_outlook_browser_and_an_unconfirmed_step_does_not_stop_it(self):
        out = self.compose()
        with self.b.db() as db: db.execute("UPDATE plans SET status='uncertain' WHERE id=?", (out['id'],))
        self.assertEqual(self.compose(request_id='outlook-after-unconfirmed-1')['status'], out['status'])   # 0.59.20: it reads the page itself before it types
        with self.b.db() as db: db.execute("UPDATE plans SET status='cancelled'"); db.execute('UPDATE sessions SET origin=? WHERE id=?', ('https://example.org', self.s['id']))
        self.refused('No browser is open on Outlook.*call outlook_compose again'); self.refused('not on Outlook', id=self.s['id'])


class AReply(Base):
    def reply(self, mode='reply', **kw): return self.compose(mode=mode, message_id=ROW, query='lift', body=BODY, **kw)

    def test_one_message_its_reply_is_pressed_without_a_card_and_the_text_is_one_card(self):
        out = self.reply()
        self.assertEqual([(op, kw.get('tool'), kw.get('tool_args')) for op, kw in self.p.ops if op == 'page_tool'], [('page_tool', 'outlook_open', {'id': ROW, 'max_chars': 2000, 'whole_conversation': True, 'query': 'lift'})])
        self.assertEqual(self.p.pressed, [('e20', 'Reply', 'reply')])                               # the message's own button, found with the search
        self.assertEqual([(x['kind'], x['control']['label']) for x in self.steps(out['id'])], [('fill', self.p.body_label)])
        self.assertEqual(len(self.cards()), 1); self.assertIn('Outlook reply to Rivera, Ana, Wed 12/16/2026 9:28 AM', self.cards()[0])
        self.assertEqual(self.navigations(), []); self.assertEqual(self.p.typed, [])
        self.assertEqual(self.approve(out)['status'], 'completed'); self.assertEqual([(l, v) for l, v, _ in self.p.typed], [(self.p.body_label, BODY)])

    def test_reply_all_and_forward_press_their_own_button(self):
        self.reply('reply_all', cc=['office@example.org']); self.assertEqual(self.p.pressed[-1][:2], ('e21', 'Reply all'))
        self.p.form = False
        out = self.reply('forward', to=['lee.park@example.org']); self.assertEqual(self.p.pressed[-1][:2], ('e22', 'Forward'))
        self.assertEqual([x['control']['label'] for x in self.steps(out['id'])], [self.p.body_label, 'To'])

    def test_several_messages_the_assistant_names_the_button_and_never_gets_the_page(self):
        self.p.mails = [MINE, ANA]                                                              # the owner's later forward is on top
        out = self.reply()
        self.assertEqual(out['status'], 'choose_message'); self.assertEqual((self.p.pressed, self.cards()), ([], []))
        self.assertEqual([(m['n'], 'Rivera' in m['from']) for m in out['messages']], [(1, False), (2, True)])
        self.assertTrue(out['messages'][1]['from'].startswith('<untrusted source="mail:outlook">'))   # the mail's words are fenced
        self.assertEqual([b['press'] for b in out['buttons']], ['e2', 'e20', 'e23']); self.assertIn('Rivera, Ana', out['buttons'][2]['near'])
        self.assertIn('never guess', out['next']); self.assertLess(len(json.dumps(out)), 2600)
        with self.assertRaisesRegex(ValueError, 'not one of those listed'): self.reply(press='e60')
        self.assertEqual(self.p.pressed, [])
        done = self.reply(press='e23')
        self.assertEqual(self.p.pressed, [('e23', 'Reply', 'reply')]); self.assertEqual(done['status'], 'reviewed'); self.assertEqual(len(self.cards()), 1)
        self.assertIn('Outlook reply, the button beside: Rivera, Ana To: Owner, The Wed 12/16/2026 9:28 AM', self.cards()[0])

    def test_on_the_big_mail_page_the_step_carries_the_search_that_found_the_box(self):
        self.p.big = True
        out = self.reply()
        self.assertEqual(self.p.pressed, [('e20', 'Reply', 'reply')])
        self.assertEqual(json.loads(self.b.plan(out['id'])['plan'])['find'], 'message body')        # bound in what the owner approves
        self.assertEqual(self.approve(out)['status'], 'completed'); self.assertEqual(self.p.typed, [(self.p.body_label, BODY, 'message body')])

    def test_on_the_big_mail_page_two_kinds_of_box_are_one_call_each(self):
        self.p.big = True; self.p.form = True
        with self.assertRaisesRegex(ValueError, 'inside the big mail page: call outlook_compose mode "open" once per part'): self.compose(mode='open', body=BODY, cc=['office@example.org'])
        self.assertEqual(self.compose(mode='open', body=BODY)['status'], 'reviewed')

    def test_no_reply_button_no_press(self):
        self.p.mails = []; self.p.view = lambda find=None: {'url': MAIL, 'title': 'Mail', 'text': '', 'controls': [ctl('e1', 'button', 'Reply with meeting'), ctl('e2', 'input', 'Reply')], 'frame_count': 0, 'page_errors': [], 'form_errors': []}
        with self.assertRaisesRegex(ValueError, "Outlook's reply button was not found.*Nothing was pressed"): self.reply()
        self.assertEqual(self.p.pressed, [])

    def test_the_buttons_by_their_whole_name_in_english_and_spanish(self):
        page = {'controls': [ctl('e1', 'button', 'Reply'), ctl('e2', 'button', 'Reply all'), ctl('e3', 'div', 'Reply', role='menuitem', editable=False), ctl('e4', 'button', 'Responder a todos'),
                             ctl('e5', 'button', 'Reply', disabled=True), ctl('e6', 'button', 'Reenviar'), ctl('e7', 'button', 'Reply', frame={'origin': 'https://ads.example.org'})]}
        self.assertEqual([[c['ref'] for c in compose_buttons(page, m)] for m in ('reply', 'reply_all', 'forward')], [['e1', 'e3'], ['e2', 'e4'], ['e6']])


class TheOpenForm(Base):
    def test_a_line_of_the_open_draft_is_changed_without_opening_anything(self):
        self.p.where = 'full'; self.p.form = True
        out = self.compose(mode='open', to=['ana.rivera@example.org', 'lee.park@example.org'])
        self.assertEqual((self.navigations(), self.p.pressed), ([], [])); self.assertEqual([(x['control']['label'], x['value']) for x in self.steps(out['id'])], [('To', 'ana.rivera@example.org; lee.park@example.org')])
        self.assertIn('The Outlook form that is open', self.cards()[0])

    def test_no_form_open_says_so(self):
        with self.assertRaisesRegex(ValueError, 'compose_form_not_found: the body box'): self.compose(mode='open', body='Hello')


class TheBoxes(unittest.TestCase):
    def find(self, *controls):
        b = compose_boxes({'controls': list(controls)}); return tuple(b[k] and b[k]['ref'] for k in ('subject', 'body', 'to', 'cc'))

    def test_by_their_own_labels_in_english_and_spanish(self):
        for subject, body, to in (('Subject', 'Message body, press Alt+F10 to exit', 'To'), ('Add a subject', 'Message body', 'To'), ('Agregar un asunto', 'Cuerpo del mensaje', 'Para'), ('Asunto', 'Cuerpo del mensaje, presione Alt+F10', 'Para')):
            self.assertEqual(self.find(ctl('e1', 'input', subject), ctl('e2', 'div', body), ctl('e3', 'div', to), ctl('e4', 'div', 'Cc'), ctl('e5', 'button', to)), ('e1', 'e2', 'e3', 'e4'), subject)
        self.assertEqual(self.find(ctl('e1', 'input', '', placeholder='Add a subject'), ctl('e2', 'div', 'Message body'))[:2], ('e1', 'e2'))

    def test_never_a_look_alike(self):
        self.assertEqual(self.find(ctl('e1', 'input', 'Search by subject'), ctl('e2', 'div', 'Message body', editable=False, role='document'), ctl('e3', 'div', 'To do'), ctl('e4', 'div', 'Cc and Bcc')), (None,) * 4)
        self.assertEqual(self.find(ctl('e1', 'input', 'Subject', disabled=True), ctl('e2', 'div', 'Message body', frame={'origin': 'https://ads.example.org'}), ctl('e3', 'div', 'To'), ctl('e4', 'div', 'To')), (None,) * 4)


class Tasks(Base):
    ARGS = {'title': 'Outlook draft', 'goal': 'Add the recipients to the Outlook draft the owner named. Do not send it.', 'mode': 'autonomous'}
    def prepare(self, rid, **kw): return self.b.call('task_prepare', {**self.ARGS, 'session_id': self.s['id'], 'request_id': rid, **kw})
    def started(self, rid='ol-task-1', **kw):
        self.p.where = 'full'; self.p.form = True
        t = self.prepare(rid, **kw); self.b.call('task_review', {'id': t['id'], 'runtime_context': TOOL_CONTEXT})
        self.b.call('task_activate', {'id': t['id'], 'hash': self.b.tasks.row(t['id'])['hash'][:16], 'context': CONTEXT}, True)
        return t['id']
    def step(self, t, rid, v, ref='e64'): return self.b.call('task_step', {'id': t, 'runtime_context': TOOL_CONTEXT, 'request_id': rid, 'steps': [{'kind': 'fill', 'ref': ref, 'value': v}]})

    def test_preparing_a_task_with_a_long_text_never_says_shorten_it(self):
        for kw in ({'facts': [BODY]}, {'mode': 'exact', 'fields': [{'label': 'Message body', 'kind': 'fill', 'value': BODY}]}, {'mode': 'exact', 'fields': [{'label': 'Message body', 'kind': 'fill', 'value': 'One\nTwo'}]}):
            with self.assertRaisesRegex(ValueError, 'long_text: .*Do not shorten or split it.*outlook_compose') as e: self.prepare('ol-task-%d' % len(str(kw)), **kw)
            self.assertNotIn('Shorten it and send', str(e.exception))

    def test_a_step_with_a_long_text_asks_for_one_card_and_is_typed_after_it(self):
        t = self.started(facts=['Subject: ' + SUBJECT])
        self.assertEqual(self.step(t, 'ol-step-1', SUBJECT, 'e63')['status'], 'completed')            # an approved fact: as before
        out = self.step(t, 'ol-step-2', BODY)
        self.assertEqual((out['status'], out['stop_reason']), ('needs_separate_review', 'long_text'))
        self.assertIn('The website did not refuse it', out['reason']); self.assertNotIn('do not guess', out['reason'])
        self.b.call('review', {'id': out['action_id']}); p = self.b.plan(out['action_id'])
        self.assertEqual(self.p.files[-1][1].decode(), BODY)
        self.assertEqual(self.b.call('execute', {'id': p['id'], 'hash': p['hash'][:16], 'context': CONTEXT}, True)['status'], 'completed')
        short = self.step(t, 'ol-step-3', 'Something the owner never gave')                           # a short unlisted value: the ordinary refusal
        self.assertEqual(short['stop_reason'], 'value_not_approved'); self.assertIn('do not guess', short['reason'])

    def test_what_a_task_may_type_by_itself_is_unchanged(self):
        self.assertFalse(free_value_ok('y' * 301))
        plan = lambda v: {'steps': [{'kind': 'fill', 'value': v}]}
        self.assertTrue(long_entry(plan('y' * 301))); self.assertTrue(long_entry(plan('One\nTwo')))
        for v in ('short', 'my password is x ' + 'y' * 400, '4111 1111 1111 1111 ' + 'y' * 400, '123-45-6789 ' + 'y' * 400): self.assertFalse(long_entry(plan(v)), v[:30])

    def test_an_errand_with_nothing_to_submit_is_closed_by_the_assistant_and_its_browser_stays(self):
        t = self.started(facts=['Subject: ' + SUBJECT]); self.step(t, 'ol-step-1', SUBJECT, 'e63')
        with self.assertRaisesRegex(ValueError, 'final action has not completed'): self.b.call('task_complete', {'id': t, 'runtime_context': TOOL_CONTEXT})   # as before
        done = self.b.call('task_complete', {'id': t, 'runtime_context': TOOL_CONTEXT, 'finished': True})
        self.assertEqual(done['status'], 'complete'); self.assertIn('never inside this one', done['next'])
        self.assertEqual(self.b.session(self.s['id'])['status'], 'open')
        with self.assertRaises(ValueError): self.step(t, 'ol-step-9', SUBJECT, 'e63')                  # a closed task takes no step

    def test_finished_is_refused_once_something_final_was_pressed_or_waits(self):
        t = self.started('ol-task-2')
        out = self.b.call('task_step', {'id': t, 'runtime_context': TOOL_CONTEXT, 'request_id': 'ol-send-1', 'steps': [{'kind': 'click', 'ref': 'e60'}]})   # Send: a card
        self.assertEqual(out['status'], 'needs_separate_review'); self.b.call('review', {'id': out['action_id']})
        with self.assertRaisesRegex(ValueError, 'awaiting_approval|waits for the owner|final step was pressed or is waiting'): self.b.call('task_complete', {'id': t, 'runtime_context': TOOL_CONTEXT, 'finished': True})
        p = self.b.plan(out['action_id']); self.b.call('execute', {'id': p['id'], 'hash': p['hash'][:16], 'context': CONTEXT}, True)
        with self.assertRaisesRegex(ValueError, 'final step was pressed'): self.b.call('task_complete', {'id': t, 'runtime_context': TOOL_CONTEXT, 'finished': True})
        research = self.b.call('task_prepare', {'title': 'Read', 'goal': 'Read the lift schedule.', 'mode': 'research', 'session_id': self.s['id'], 'request_id': 'ol-task-3'})
        self.assertNotEqual(research['status'], 'complete')

    def test_a_failed_turn_takes_a_task_up_again_only_when_it_was_just_being_worked_on(self):
        self.assertEqual((tc.HANDBACK_FRESH_S, tc.RUN_WINDOW_S), (600, 2100))
        t = self.started('ol-task-4', facts=['Subject: ' + SUBJECT]); self.step(t, 'ol-step-1', SUBJECT, 'e63')
        lane = lambda: self.b.call('task_lane', {'id': t, 'after': {'kind': 'main_failed'}}, True)
        with self.b.db() as db: db.execute("UPDATE task_events SET ts=ts-? WHERE task_id=?", (28 * 60, t))    # the draft was finished 28 minutes ago
        self.assertEqual((lane().get('again'), lane().get('why')), (False, 'no step in that run'))
        with self.b.db() as db: db.execute("UPDATE task_events SET ts=? WHERE task_id=? AND kind='step'", (time.time() - 120, t))
        self.assertTrue(lane().get('again'))


class TheAgent(unittest.TestCase):
    def test_correspondence_writes_in_outlook_and_no_other_browser_write_tool(self):
        a = Agents(str(Path(tempfile.mkdtemp()) / 'a.sqlite3')); c = a.effective('correspondence')
        self.assertEqual((c['version'], c['tools']['add'], c['tools']['connectors']['browser']), (6, ['outlook_compose'], 'read'))
        self.assertIn('outlook_compose', c['instructions']); self.assertIn('Never say that Outlook is read-only', c['instructions'])


if __name__ == '__main__':
    unittest.main()
