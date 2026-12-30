"""0.59.23 (Dec 30, a rubric editor on the owner's PC). He asked for a criterion to be removed; the page had more than 120 controls, so
the press was refused outright ("the page lists more controls than can be checked"), with no card he could approve. And the ref that was
tried had been a guess: the trash icons have no words, and nothing in the read said which row each one belonged to.

Pinned here: such a press is the owner's card, which says how much was read; it runs on his word where /cards word is on; a task or a
routine never runs it alone; a nameless icon is pressed only once the row, or a page look, says which one it is; and an approved press
is not carried out on another row that has moved to its place."""
import copy
import json
import time
import unittest
from unittest.mock import patch

import task_policy as T
from broker import Broker, digest, page_unread, review_view, unnamed
from look import page_of
from test_0563_review_size import PAGE, Base, ctl

WORDS = {'said': [{'text': 'Remove criterion 10, the one about secondary renal malignancy', 'age_s': 20}]}


def rubric(rows=30, listed=120, label='', near=False, form=True, **bin_):
    """A rubric editor as a page read gives it: a text box and two icon buttons for each criterion, cut to 120."""
    out = []
    for i in range(1, rows + 1):
        text = 'Names secondary renal malignancy' if i == 10 else 'Criterion number %d' % i
        f = {'form_action': PAGE + 'save', 'form': 0} if form else {}
        for k, c in enumerate((ctl('', 'textarea', '', 'Criterion', value=text, **f), ctl('', 'textarea', '', 'Rationale', value='Because %d' % i, **f),
                               ctl('', 'button', 'submit' if form else 'button', '', **f), ctl('', 'button', 'submit' if form else 'button', label, **f, **bin_))):
            n = len(out); c.update(ref='e%d' % n, stable_id=n + 1, selector='form > div:nth-of-type(%d) > *:nth-of-type(%d)' % (i, k + 1))
            if near and k == 3: c['near'] = '%d. %s' % (i, text)
            out.append(c)
    return {'url': PAGE, 'title': 'Rubric editor', 'text': 'Rubric', 'frame_count': 0, 'controls': out[:listed], 'controls_truncated': len(out) > listed,
            'total_control_count': len(out), 'page_errors': [], 'form_errors': []}


BIN10 = 'e39'      # the trash icon of criterion 10


class Case(Base):
    def setUp(self):
        super().setUp(); self.files = []
        self.p.telegram_file = lambda data, name, caption: self.files.append((name, bytes(data).decode()))
        self.relaxed()                                                       # as on his server

    def press(self, ref=BIN10, **kw): return self.prepare([{'kind': 'click', 'ref': ref}], **kw)
    def plan(self, p): return json.loads(self.b.plan(p['id'])['plan'])
    def looked(self, what='the trash icon of criterion 10', ref=BIN10, age=0, snap=None, url=PAGE):
        with self.b.db() as db:
            db.execute('INSERT INTO looks VALUES(?,?,?,?,?,?,?,?,?,?,?)', ('look%08d' % (time.time() * 1000 % 1e8), 'x', self.s['id'], time.time() - age, 0, 'm', 'q',
                       json.dumps({'refs_seen': [{'ref': ref, 'what': what}]}), digest(snap or self.p.snap) + '|' + page_of(url), 'sha', 0.0))


class TheReportedCase(Case):
    def test_a_named_delete_button_gets_a_card_that_says_which_row_and_how_much_was_read(self):
        self.p.snap = rubric(rows=45, label='Delete criterion', near=True, form=False)
        p = self.press(); out, card = self.card(p['id'])                     # was: "This form is too large for a complete browser review"
        self.assertEqual(out['status'], 'reviewed'); self.assertEqual(self.p.acts, 0)
        self.assertIn('Click "Delete criterion" (in "10. Names secondary renal malignancy")', card)
        self.assertIn('Broker check: COMMIT', card)
        self.assertIn('⚠ A long page: 120 of its 180 buttons, boxes and links were read.', card)
        self.assertEqual(self.b.call('execute', {'id': p['id'], 'hash': self.b.plan(p['id'])['hash'][:16]}, True)['status'], 'completed')
        self.assertEqual(self.p.acts, 1)

    def test_on_the_owners_word_it_runs_with_no_card(self):
        self.p.snap = rubric(rows=45, label='Delete criterion', near=True, form=False)
        self.b.call('cards_mode', {'mode': 'word'}, True)
        p = self.press(asked='Remove criterion 10', owner_word=WORDS)
        out = self.b.call('review', {'id': p['id'], 'asked': 'Remove criterion 10', 'owner_word': WORDS})
        self.assertTrue(out.get('ran_without_card'), out); self.assertEqual(self.p.acts, 1)

    def test_an_upload_on_a_long_page_is_a_card_like_anywhere_else(self):
        self.p.snap = rubric(rows=45); self.p.snap['controls'][0] = ctl('u1', 'input', 'file', 'Attach the guideline')
        with patch.object(self.b.uploads, 'get', return_value={'name': 'guideline.pdf', 'sha256': 'a' * 64, 'bytes': 2048, 'mime': 'application/pdf'}):
            p = self.prepare([{'kind': 'upload', 'ref': 'u1', 'file': 'guideline.pdf'}]); out, card = self.card(p['id'])
        self.assertEqual(out['status'], 'reviewed'); self.assertIn('Upload the file "guideline.pdf"', card)

    def test_a_routine_step_on_a_long_page_is_as_before(self):
        self.p.snap = rubric(rows=45); self.p.snap['controls'][0:0] = [ctl('n1', 'a', '', 'Guidelines', PAGE + 'guide')]
        self.assertNotIn('not_listed', self.plan(self.press('n1')))

    def test_what_a_read_left_out(self):
        self.assertEqual(page_unread(rubric(rows=45)), {'listed': 120, 'total': 180})
        self.assertEqual(page_unread({'controls': [ctl('e1', 'textarea', '', 'Notes', value_truncated=True)]}), {'listed': 1, 'cut': ['Notes']})


class NamelessIcons(Case):
    def setUp(self): super().setUp(); self.p.snap = rubric(rows=45)

    def test_it_is_not_pressed_on_a_guess(self):
        with self.assertRaisesRegex(ValueError, 'unnamed_button: "e39" is a button with no name') as e: self.press()
        for words in ('Nothing was pressed', 'find_text', 'match=1', 'web_look'): self.assertIn(words, str(e.exception))
        self.assertEqual(self.p.acts, 0)

    def test_after_a_page_look_that_names_it_the_card_uses_the_looks_words(self):
        self.looked(); p = self.press(); out, card = self.card(p['id'])
        self.assertEqual(out['status'], 'reviewed')
        self.assertIn('Click a button with no name, which the page look reads as "the trash icon of criterion 10"', card); self.assertNotIn('"e39"', card)

    def test_a_look_of_another_button_page_or_time_does_not_count(self):
        for kw in ({'ref': 'e43'}, {'age': 200}, {'url': PAGE + 'other'}, {'what': ''}):
            with self.subTest(kw=kw):
                with self.b.db() as db: db.execute('DELETE FROM looks')
                self.looked(**kw)
                with self.assertRaisesRegex(ValueError, 'unnamed_button'): self.press()

    def test_the_owners_word_needs_a_look_of_the_page_as_it_is(self):
        self.b.call('cards_mode', {'mode': 'word'}, True); kw = {'asked': 'Remove criterion 10', 'owner_word': WORDS}
        self.looked(); self.assertIn('owner_word', self.plan(self.press(**kw)))
        with self.b.db() as db: db.execute('DELETE FROM looks')
        self.looked(snap={**self.p.snap, 'text': 'Rubric, saved'})           # the page changed since: his card, not a press
        plan = self.plan(self.press(**kw)); self.assertNotIn('owner_word', plan); self.assertEqual(plan['steps'][0]['seen_as'], 'the trash icon of criterion 10')

    def test_a_driver_that_gives_the_row_and_the_icon_needs_no_look(self):
        self.p.snap = rubric(rows=45, near=True, icon='trash'); out, card = self.card(self.press()['id'])
        self.assertIn('Click a button with no name (icon: trash) (in "10. Names secondary renal malignancy")', card)

    def test_what_counts_as_nameless(self):
        self.assertTrue(unnamed(ctl('e1', 'button', '', '')))
        for kw in ({'label': 'Delete'}, {'name': 'delete_10'}, {'near': '10. Names'}, {'described': 'Cannot be undone'}):
            self.assertFalse(unnamed({**ctl('e1', 'button', '', ''), **kw}), kw)


class IconsAndTheSitesOwnQuestion(Case):
    """Driver 0.51.1 names the picture on a button without words (icon) and answers "Delete this?" on an approved removal."""
    def test_a_bin_is_a_removal_and_a_bare_scripted_icon_is_a_card_unless_it_only_opens_something(self):
        c = lambda **kw: T.classify_target({'tag': 'button', 'type': 'button', 'label': '', **kw}, {'url': PAGE})
        self.assertEqual(c(icon='trash')['class'], 'commit'); self.assertTrue(T.removal({'target_class': c(icon='trash')}))
        self.assertEqual(c()['class'], 'neutral', 'a nameless <button> without a known picture is as before')
        self.assertEqual(c(tag='div', type='', scripted=True)['class'], 'commit'); self.assertEqual(c(tag='div', type='', scripted=True, icon='send')['class'], 'commit')
        self.assertEqual(c(tag='div', type='', scripted=True, icon='menu')['class'], 'neutral')
        self.assertEqual(c(label='Open', icon='trash')['class'], 'navigate', 'its words come first')

    def test_what_a_removal_is(self):
        r = lambda why, cls='commit': T.removal({'target_class': {'class': cls, 'reasons': [why]}})
        self.assertTrue(r('removal/cancellation: delete')); self.assertTrue(r('removal/cancellation: remove'))
        for why in ('removal/cancellation: cancel', 'removal/cancellation: unsubscribe', 'payment control', ''): self.assertFalse(r(why), why)
        self.assertFalse(r('removal/cancellation: delete', 'final')); self.assertFalse(T.removal({}))

    def sent(self, driver, ref=BIN10, **kw):
        self.p.snap = {**rubric(rows=45, near=True, form=False, **kw), 'driver': driver}; seen = []
        run = self.p.run; self.p.run = lambda s, op, **k: (seen.append(k) if op == 'act' else None, run(s, op, **k))[1]
        p = self.press(ref); out, card = self.card(p['id']); self.b.call('execute', {'id': p['id'], 'hash': self.b.plan(p['id'])['hash'][:16]}, True)
        return card, seen[0]

    def test_the_card_and_the_driver_say_the_same_about_the_sites_question(self):
        card, act = self.sent('0.51.1', icon='trash')
        self.assertIn('asks to confirm the removal ("Delete this?"), OK is answered', card); self.assertEqual((act['dialog_ok'], act['dialog_remove']), (True, True))
        self.assertIn('Broker check: COMMIT (removal/cancellation: delete (its icon is a bin))', card)

    def test_with_an_older_driver_nothing_is_promised(self):
        card, act = self.sent('0.51.0', label='Delete criterion')
        self.assertIn('a box about deleting, cancelling or paying is answered Cancel', card); self.assertNotIn('dialog_remove', act)

    def test_a_save_never_answers_a_removal(self):
        card, act = self.sent('0.51.1', label='Submit rubric')
        self.assertNotIn('dialog_remove', act); self.assertIn('answered Cancel', card)


class NeverByItself(Case):
    def test_a_task_sends_it_to_the_owner_before_any_grant(self):
        self.p.snap = rubric(rows=45, label='Save', near=True)
        t = self.task(mode='autonomous', facts=['Criterion number 1'])
        out = self.step(t, [{'kind': 'click', 'ref': BIN10}])
        self.assertEqual((out['status'], out['stop_reason']), ('needs_separate_review', 'not_listed'), out); self.assertIn('It is not refused', out['reason'])
        self.assertEqual(self.p.acts, 0)

    def test_the_rules_say_no_whatever_the_task_holds(self):
        plan = {'url': PAGE, 'not_listed': {'listed': 120}, 'steps': [{'kind': 'navigate', 'url': PAGE}]}
        self.assertEqual(T.autonomous_decision({'mode': 'autonomous', 'grants': ['save', 'ticks', 'close']}, plan), (False, 'not_listed'))
        self.assertFalse(T.exact_routine_allowed({'read_urls': [PAGE]}, plan))
        self.assertTrue(T.exact_routine_allowed({'read_urls': [PAGE]}, {**plan, 'not_listed': None}))

    def test_a_routine_does_not_cover_it(self):
        with patch.object(self.b.routines, 'settings', return_value={'enabled': True}), patch('routines.signature', side_effect=AssertionError('not asked')):
            self.assertEqual(self.b.routines.decide({'id': 'x'}, {'not_listed': {'listed': 120}, 'steps': []}, self.b.session(self.s['id'])), {'run': False})


class AnotherRowInItsPlace(Case):
    """A list of rows with the same button, read again after a row above was removed: the next row's button stands where the reviewed one was."""
    def moved(self, snap, gone):
        after = copy.deepcopy(snap); del after['controls'][gone * 2:gone * 2 + 2]
        for n, c in enumerate(after['controls']): c.update(ref='e%d' % n, selector=snap['controls'][n]['selector'])
        return after

    def list(self):
        out = []
        for i in range(1, 9):
            for k, c in enumerate((ctl('', 'a', '', 'Open', PAGE + 'item'), ctl('', 'button', 'button', 'Delete', near='Item %d of the list' % i))):
                n = len(out); c.update(ref='e%d' % n, stable_id=n + 1, selector='li:nth-of-type(%d) > *:nth-of-type(%d)' % (i, k + 1)); out.append(c)
        return {'url': PAGE, 'title': 'List', 'text': 'List', 'controls': out}

    def test_the_view_the_owner_approved_no_longer_holds(self):
        snap = self.list(); steps = [{'kind': 'click', 'control': snap['controls'][9]}]            # Item 5
        self.assertEqual(review_view(copy.deepcopy(snap), steps), review_view(snap, steps))
        self.assertNotEqual(review_view(self.moved(snap, 1), steps), review_view(snap, steps), 'a row above it is gone')
        self.assertNotEqual(review_view(self.moved(snap, 4), steps), review_view(snap, steps), 'the row itself is gone')

    def test_a_page_that_only_redrew_is_the_same_view(self):
        snap = self.list(); steps = [{'kind': 'click', 'control': snap['controls'][9]}]; again = copy.deepcopy(snap)
        for c in again['controls']: c['stable_id'] += 100
        self.assertEqual(review_view(again, steps), review_view(snap, steps))

    def test_an_approved_press_is_stale_then_and_nothing_is_pressed(self):
        self.p.snap = self.list(); self.p.snap.update(frame_count=0, form_errors=[]); before = copy.deepcopy(self.p.snap)
        p = self.press('e9'); self.card(p['id']); self.p.snap = self.moved(before, 1); acts = self.p.acts
        out = self.b.call('execute', {'id': p['id'], 'hash': self.b.plan(p['id'])['hash'][:16]}, True)
        self.assertEqual(out['status'], 'stale'); self.assertEqual(self.p.acts, acts + 1, 'the driver was asked once and pressed nothing')


if __name__ == '__main__':
    unittest.main()
