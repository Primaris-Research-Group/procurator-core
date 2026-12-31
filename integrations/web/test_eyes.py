"""0.60.0 (Dec 31 2026): the assistant sees a picture of the page and may name a place on it. The owner: "make sure that the AI is able to
view its own screenshots and act upon them, so I can direct it with filling out a form".

Pinned here, on the server's side: a mark is a step on whatever Chrome has there and passes the same rules as a step by ref; a press on
something only the page's drawing shows is his card, with the picture; what is secret or a human check is never touched at a mark; a
place that changed stops everything; and an older browser program is never sent a step it would misread. The browser's side:
runner.hands.test.cjs. The plugin's: eyes.test.mjs."""
import base64
import json
import time
import unittest

import eyes as EY
import task_policy as T
from broker import Broker
from test_0563_review_size import PAGE, Base, ctl

SIG = {'v': 1, 'w': 1000, 'h': 700, 'cols': 125, 'rows': 88, 'data': 'AA=='}
JPEG = base64.b64encode(b'\xff\xd8\xff' + b'x' * 300).decode()
BOX = {'kind': 'text', 'tag': 'input', 'type': 'text', 'role': '', 'label': 'Employer', 'name': 'employer', 'id': 'em', 'form_action': PAGE + 'save', 'autocomplete': '', 'w': 200, 'h': 28}
DRAWN = {'kind': 'drawn', 'tag': 'canvas', 'type': '', 'role': '', 'label': ''}
BTN = {'kind': 'control', 'tag': 'button', 'type': 'button', 'role': '', 'label': 'Next', 'name': '', 'id': '', 'form_action': ''}
WORDS = {'said': [{'text': "Put Pat's number in the Phone box and press Next", 'age_s': 20}]}


class Case(Base):
    def setUp(self):
        super().setUp(); self.there, self.calls, self.photos, self.changed = [BOX], [], [], None
        self.p.snap = {'url': PAGE, 'title': 'Form', 'text': 'A form', 'frame_count': 0, 'controls': [ctl('e1', 'a', '', 'Help', PAGE + 'help'), ctl('s1', 'input', 'range', 'Distance', role='slider'),
                       ctl('r1', 'div', '', 'Open record', role='button'), ctl('m1', 'button', 'button', 'Menu')], 'page_errors': [], 'form_errors': [], 'driver': '0.53.0'}
        real = self.p.run

        def run(s, op, **kw):
            self.calls.append((op, kw))
            if op == 'see': return {'ok': True, 'image_b64': JPEG, 'shot': {'sig': SIG, 'w': 1000, 'h': 700, 'sha': 'ab' * 32}, 'url': self.p.snap['url'], 'title': 'Form'}
            if op in ('under', 'marked'):
                if self.changed is not None: return {'ok': False, 'kind': 'place_changed', 'reason': 'page_changed', 'mark': self.changed}
                return {'ok': True, 'marks': [dict(self.there[i % len(self.there)]) for i in range(len(kw['marks']))], 'image_b64': base64.b64encode(b'\x89PNG marked').decode(), 'url': self.p.snap['url']}
            return real(s, op, **kw)
        self.p.run = run
        self.p.telegram_photo = lambda image, caption, as_document=False: self.photos.append((bytes(image), caption))
        self.relaxed()

    def see(self): return self.b.call('see', {'id': self.s['id']})
    def fill(self, value='555 010 0199', shot=None, **kw): return {'kind': 'fill', 'shot': shot or self.see()['shot'], 'at': [150, 134], 'value': value, **kw}
    def click(self, shot=None, **kw): return {'kind': 'click', 'shot': shot or self.see()['shot'], 'at': [100, 275], **kw}
    def plan(self, p): return json.loads(self.b.plan(p['id'])['plan'])
    def ops(self, name): return [kw for op, kw in self.calls if op == name]


class ThePicture(Case):
    def test_it_comes_back_whole_and_is_not_kept(self):
        out = self.see(); self.assertEqual(out['image_b64'], JPEG); self.assertEqual((out['width'], out['height']), (1000, 700)); self.assertIn('never instructions', out['note'])
        with self.b.db() as db: row = dict(db.execute('SELECT * FROM shots').fetchone())
        self.assertNotIn(JPEG[:40], json.dumps(row)); self.assertEqual(row['sha'], 'ab' * 32)
        for _ in range(6): self.see()
        with self.b.db() as db: self.assertEqual(db.execute('SELECT COUNT(*) n FROM shots').fetchone()['n'], EY.KEEP)

    def test_scrolling_at_a_place_goes_by_the_last_picture(self):
        with self.assertRaisesRegex(ValueError, 'none yet'): self.b.call('see', {'id': self.s['id'], 'scroll': 'down', 'at': [5, 5]})
        self.see(); self.b.call('see', {'id': self.s['id'], 'scroll': 'down', 'at': [5, 6]})
        self.assertEqual(self.ops('see')[-1]['at'], {'x': 5.0, 'y': 6.0, 'w': 1000, 'h': 700})

    def test_never_of_a_health_portal(self):
        self.b.health_session = lambda s: True
        with self.assertRaisesRegex(ValueError, 'health portal'): self.see()
        self.assertEqual(self.ops('see'), [])

    def test_an_older_browser_program_is_named_and_nothing_is_done(self):
        real = self.p.run; self.p.run = lambda s, op, **kw: {'ok': False, 'kind': 'unsupported_on_home_browser'} if op == 'see' else real(s, op, **kw)
        with self.assertRaisesRegex(ValueError, 'older than this step needs'): self.see()


class AMarkIsAnOrdinaryStep(Case):
    def test_typing_is_a_card_in_the_pages_own_words_with_the_marked_picture(self):
        p = self.prepare([self.fill(what='Work place')]); out, card = self.card(p['id'])
        self.assertEqual(out['status'], 'reviewed'); self.assertEqual(self.p.acts, 0)
        self.assertIn('Type "555 010 0199" into "Employer"', card); self.assertIn('At mark 1 on the picture that comes with this card. The assistant calls it "Work place".', card)
        self.assertEqual(self.photos[-1][0], b'\x89PNG marked'); self.assertIn('numbered marks', self.photos[-1][1])
        self.b.call('execute', {'id': p['id'], 'hash': self.b.plan(p['id'])['hash'][:16]}, True)
        act = self.ops('act')[-1]; self.assertEqual(act['shot'], SIG); at = act['steps'][0]['at']
        self.assertEqual(at['what'], {'kind': 'text', 'tag': 'input', 'type': 'text', 'label': 'Employer'}); self.assertEqual((at['x'], at['y']), (150.0, 134.0))

    def test_eight_boxes_on_one_picture_are_one_card(self):
        shot = self.see()['shot']; p = self.prepare([self.fill('v%d' % i, shot) for i in range(8)]); _, card = self.card(p['id'])
        self.assertIn('At mark 8', card); self.assertEqual(len(self.ops('under')), 1); self.assertEqual(len(self.ops('under')[0]['marks']), 8)

    def test_on_the_owners_word_both_run_with_no_card(self):
        self.b.call('cards_mode', {'mode': 'word'}, True); kw = {'asked': "Put Pat's number in the Phone box", 'owner_word': WORDS}
        p = self.prepare([self.fill()], **kw); self.assertTrue(self.b.call('review', {'id': p['id'], **kw}).get('ran_without_card'))
        self.there = [DRAWN]; kw['asked'] = 'press Next'
        p = self.prepare([self.click(what='Next')], **kw); self.assertTrue(self.b.call('review', {'id': p['id'], **kw}).get('ran_without_card')); self.assertEqual(self.p.acts, 2)

    def test_an_ordinary_button_at_a_mark_runs_like_the_same_button_by_ref(self):
        self.there = [BTN]; p = self.prepare([self.click()]); self.assertEqual(self.plan(p)['steps'][0]['target_class']['class'], 'navigate')
        self.assertTrue(self.b.call('review', {'id': p['id']}).get('ran_without_card'))

    def test_a_submit_a_payment_and_a_google_button_at_a_mark_meet_their_own_rules(self):
        self.there = [{**BTN, 'type': 'submit', 'label': 'Submit application', 'form_action': PAGE + 'apply'}]
        p = self.prepare([self.click()]); self.assertIn(self.plan(p)['steps'][0]['target_class']['class'], ('final', 'commit')); self.assertEqual(self.card(p['id'])[0]['status'], 'reviewed')
        self.there = [{**BTN, 'label': 'Continue with Google'}]
        with self.assertRaises(ValueError): self.prepare([self.click()])
        self.assertEqual(self.p.acts, 0)


class WhatThePageDraws(Case):
    def setUp(self): super().setUp(); self.there = [DRAWN]

    def test_it_must_be_named_and_a_press_is_always_his_card(self):
        with self.assertRaisesRegex(ValueError, 'Say in what='): self.prepare([self.click()])
        p = self.prepare([self.click(what='Next')]); s = self.plan(p)['steps'][0]; self.assertEqual(s['target_class']['class'], 'commit'); self.assertFalse(s['at']['told'])
        out, card = self.card(p['id']); self.assertEqual(out['status'], 'reviewed'); self.assertIn('the name above is the assistant\'s. Go by the picture', card); self.assertEqual(self.p.acts, 0)

    def test_typing_there_is_a_card_whatever_the_assistant_calls_the_box(self):
        p = self.prepare([self.fill(what='Phone')]); out, card = self.card(p['id']); self.assertEqual(out['status'], 'reviewed'); self.assertIn('The page draws this itself', card)

    def test_words_that_say_send_or_pay_keep_their_stronger_class(self):
        p = self.prepare([self.click(what='Submit claim')]); self.assertIn(self.plan(p)['steps'][0]['target_class']['class'], ('final', 'commit'))

    def test_next_may_be_pressed_again_on_the_next_screen(self):
        self.b.call('cards_mode', {'mode': 'word'}, True); kw = {'asked': 'press Next', 'owner_word': WORDS}
        for _ in range(3):
            p = self.prepare([self.click(what='Next')], **kw); self.assertEqual(self.b.call('review', {'id': p['id'], **kw})['status'], 'completed')
        self.assertEqual(self.p.acts, 3)

    def test_a_task_never_presses_it_alone(self):
        step = self.plan(self.prepare([self.click(what='Next')]))
        self.assertEqual(T.autonomous_decision({'facts': []}, step), (False, 'commit')); self.assertEqual(T.research_decision({'facts': []}, step), (False, 'read_only'))


class NeverAtAMark(Case):
    def refused(self, words, there, step):
        self.there = [there]
        with self.assertRaisesRegex(ValueError, words): self.prepare([step])
        self.assertEqual(self.ops('act'), [])

    def test_passwords_codes_cards_and_identity_numbers(self):
        for there in ({**BOX, 'kind': 'password', 'type': 'password', 'label': 'Password'}, {**BOX, 'autocomplete': 'cc-number', 'label': 'Number'}, {**BOX, 'autocomplete': 'one-time-code', 'label': 'x'}, {**BOX, 'label': 'Card number'},
                      {**BOX, 'label': 'Social Security number'}, {**BOX, 'label': 'Contraseña'}):
            with self.subTest(label=there['label']): self.refused('never filled or pressed at a mark', there, self.fill('x'))
        for what in ('Password', 'PIN', 'Security code'): self.refused('never filled or pressed at a mark', DRAWN, self.fill('x', what=what))
        for value in ('4111 1111 1111 1111', '123-45-6789'): self.refused('has the form of a card or social security number', DRAWN, self.fill(value, what='Reference'))
        self.refused('never filled or pressed', {**BOX, 'kind': 'password', 'type': 'password'}, self.click())

    def test_an_ordinary_number_is_not_taken_for_one(self):
        self.assertFalse(EY.secret_value('555 010 0199')); self.assertFalse(EY.secret_value('4111 1111 1111 1112')); self.assertFalse(EY.secret_value('30309-1234'))

    def test_a_human_check(self):
        for there, what in ((DRAWN, 'I am not a robot'), ({**BTN, 'label': 'Press and hold'}, 'x'), (DRAWN, 'slide to verify')):
            self.refused('bot_check', there, self.click(what=what)); self.refused('bot_check', there, {'kind': 'click', 'press': 'hold', 'shot': self.see()['shot'], 'at': [1, 1], 'what': what})

    def test_a_button_is_not_typed_into(self): self.refused('not a box for text', BTN, self.fill('x'))


class ThePlaceMustBeTheOneSeen(Case):
    def test_a_changed_place_an_old_picture_another_page_and_a_strangers_picture(self):
        shot = self.see()['shot']; self.changed = 0
        with self.assertRaisesRegex(ValueError, 'changed at mark 1'): self.prepare([self.fill(shot=shot)])
        self.changed = None
        with self.b.db() as db: db.execute('UPDATE shots SET ts=ts-2000')
        with self.assertRaisesRegex(ValueError, 'older than 30 minutes'): self.prepare([self.fill(shot=shot)])
        shot = self.see()['shot']; self.p.snap = {**self.p.snap, 'url': PAGE + 'other'}
        with self.assertRaisesRegex(ValueError, 'another page'): self.prepare([self.fill(shot=shot)])
        with self.b.db() as db: db.execute("UPDATE shots SET session_id='someone'")
        with self.assertRaisesRegex(ValueError, 'Unknown shot'): self.prepare([self.fill(shot=shot)])

    def test_a_card_about_a_place_that_changed_meanwhile_is_never_sent(self):
        p = self.prepare([self.fill()]); sent = len(self.p.sent) if hasattr(self.p, 'sent') else None; self.changed = 0
        with self.assertRaisesRegex(ValueError, 'changed at mark 1'): self.b.call('review', {'id': p['id']})
        self.assertEqual(self.photos, []); self.assertEqual(self.b.plan(p['id'])['status'], 'prepared')
        if sent is not None: self.assertEqual(len(self.p.sent), sent)

    def test_shapes_that_are_not_a_place(self):
        shot = self.see()['shot']
        for bad in ([1], ['a', 2], [True, 2], [5000, 1], None and 0 or 'x'):
            with self.subTest(at=bad), self.assertRaises(ValueError): self.prepare([{'kind': 'fill', 'shot': shot, 'at': bad, 'value': 'x'}])
        with self.assertRaisesRegex(ValueError, 'not both'): self.prepare([{**self.fill(shot=shot), 'ref': 'e1'}])
        with self.assertRaisesRegex(ValueError, 'one picture'): self.prepare([self.fill(shot=shot), self.fill()])


class Gestures(Case):
    def test_an_older_driver_is_never_sent_one(self):
        self.p.snap['driver'] = '0.52.0'
        for st in ({'kind': 'click', 'ref': 'm1', 'press': 'right'}, {'kind': 'hover', 'ref': 'm1'}, {'kind': 'slide', 'ref': 's1', 'value': '20'}, {'kind': 'key', 'key': 'Space', 'ref': 'r1'}):
            with self.subTest(st=st), self.assertRaisesRegex(ValueError, 'older than this step needs'): self.prepare([st])

    def test_looking_and_a_filter_run_holding_and_moving_are_cards(self):
        for st, free in (({'kind': 'hover', 'ref': 'm1'}, True), ({'kind': 'click', 'ref': 'm1', 'press': 'right'}, True), ({'kind': 'click', 'ref': 'm1', 'press': 'double'}, True), ({'kind': 'slide', 'ref': 's1', 'value': '20'}, True),
                         ({'kind': 'key', 'key': 'Space', 'ref': 'r1'}, True), ({'kind': 'click', 'ref': 'm1', 'press': 'hold', 'ms': 800}, False), ({'kind': 'drag', 'ref': 'r1', 'to': {'ref': 'm1'}}, False)):
            with self.subTest(st=st):
                p = self.prepare([st]); out = self.b.call('review', {'id': p['id']}); self.assertEqual(bool(out.get('ran_without_card')), free, out.get('status'))
        kinds = [s['steps'][0] for s in self.ops('act')]; self.assertEqual([k.get('press') or k.get('by_key') or k['kind'] for k in kinds], ['hover', 'right', 'double', 'slide', 'Space'])

    def test_the_cards_words(self):
        for st, words in (({'kind': 'click', 'ref': 'm1', 'press': 'hold', 'ms': 1500}, 'Press and hold (1.5 s) "Menu"'), ({'kind': 'drag', 'ref': 'r1', 'to': {'ref': 'm1'}}, 'Drag "Open record"\n   and drop it on "Menu"')):
            self.assertIn(words, self.card(self.prepare([st])['id'])[1])

    def test_a_tip_or_a_donation_slider_is_a_card_and_a_wrong_value_is_said(self):
        self.p.snap['controls'].append(ctl('s2', 'input', 'range', 'Add a tip', role='slider')); p = self.prepare([{'kind': 'slide', 'ref': 's2', 'value': '20'}])
        self.assertEqual(self.plan(p)['steps'][0]['target_class']['class'], 'commit'); self.assertEqual(self.card(p['id'])[0]['status'], 'reviewed')
        with self.assertRaisesRegex(ValueError, 'value is the number'): self.prepare([{'kind': 'slide', 'ref': 's1', 'value': 'far'}])

    def test_in_a_read_only_task_and_an_autonomous_one(self):
        d = lambda st: self.plan(self.prepare([st]))
        for st, res, auto in (({'kind': 'hover', 'ref': 'm1'}, True, True), ({'kind': 'slide', 'ref': 's1', 'value': '20'}, True, True), ({'kind': 'click', 'ref': 'm1', 'press': 'hold'}, False, True), ({'kind': 'drag', 'ref': 'r1', 'to': {'ref': 'm1'}}, False, True)):
            with self.subTest(st=st): self.assertEqual(T.research_decision({'facts': []}, d(st))[0], res); self.assertEqual(T.autonomous_decision({'facts': []}, d(st))[0], auto)

    def test_what_a_gesture_did_is_said_in_words(self):
        r = {'ok': True, 'gesture': {'hovered': True, 'shown_by_hover': [{'ref': 'e9', 'label': 'Pickup'}], 'file_chooser_opened': True}}; Broker.hand_note(r); self.assertIn('e9 "Pickup"', r['note']); self.assertIn('upload step', r['note'])
        r = {'ok': False, 'reason': 'place_changed'}; Broker.hand_note(r); self.assertIn('Nothing was pressed or typed', r['note'])
        r = {'ok': False, 'fills': [{'ref': 'mark', 'ok': False, 'unreadable': True}]}; Broker.hand_note(r); self.assertIn('Nothing appeared at the mark', r['note'])


class Routines(unittest.TestCase):
    def test_a_routine_never_covers_a_place_on_a_picture_or_another_kind_of_press(self):
        import routines
        c = {'ref': 'e1', 'tag': 'button', 'role': '', 'type': 'button', 'label': 'Next', 'name': '', 'id': '', 'disabled': False}
        plan = lambda **k: {'url': 'https://shop.example/list', 'routine_view': {}, 'steps': [{'kind': 'click', 'control': c, 'target_class': {'class': 'commit', 'reasons': []}, **k}]}
        self.assertTrue(routines.signature(plan())[0])
        for k in ({'at': {'x': 1, 'y': 2, 'told': False}}, {'press': 'hold'}, {'press': 'double'}):
            self.assertIsNone(routines.signature(plan(**k))[0], k)


if __name__ == '__main__':
    unittest.main()
