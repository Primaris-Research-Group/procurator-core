"""0.59.6 (Dec 24, a job list on the PC: the title of an applied job was a row the page handles with JavaScript, and it could not
be pressed). The driver (0.49.0) now lists such elements, marked scripted, and gives any text that is asked for a ref. Here: what
the server does with them.

  - in the open browser mode a scripted element whose own words are ordinary runs like a link, with no card;
  - on a website the owner made read-only it may be opened to read (in the open mode only), never when its words name an action;
  - "Start interview" is the owner's own act: a commit, in English and Spanish, as a button or as a scripted element;
  - a small picture under a position click is an icon, and an icon gets a card;
  - the owner's switch turns the listing off at the driver."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import broker
import site_logins
import task_policy as T
from broker import Broker
from test_broker import Provider, control

PAGE = {'url': 'https://jobs.example.com/applied', 'signed_in': True, 'relaxed': True}


def row(ref, label, **extra):
    """A scripted element as driver 0.49.0 lists it: a div with the row's own words."""
    return control(ref, '', label) | {'tag': 'div', 'type': '', 'name': '', 'id': '', 'form_action': '', 'role': '', 'scripted': True} | extra


class InterviewWords(unittest.TestCase):
    def cls(self, label, tag='button'):
        return T.classify_target({'label': label, 'tag': tag, 'type': 'button' if tag == 'button' else '', 'role': '', 'href': '', 'form_action': ''}, PAGE)['class']

    def test_starting_an_interview_is_a_commit_in_both_languages(self):
        for label in ('Start interview', 'Start your AI interview', 'Take the interview', 'Begin interview', 'Resume interview', 'Join the live interview',
                      'Iniciar entrevista', 'Comenzar la entrevista', 'Realizar mi entrevista'):
            for tag in ('button', 'div', 'span'):
                self.assertEqual(self.cls(label, tag), 'commit', label)

    def test_a_status_or_a_title_is_not_an_action(self):
        for label in ('Interview pending', 'Waiting for interview', 'Interviews', 'Primary Care Physician Interview pending', 'Outpatient Primary Care Physician',
                      'Entrevista pendiente', 'View interview feedback'):
            self.assertIn(self.cls(label), ('neutral', 'navigate'), label)

    def test_no_card_is_never_given_to_it(self):
        c = {'label': 'Start interview', 'tag': 'button', 'type': 'button', 'role': '', 'href': '', 'form_action': ''}
        step = {'kind': 'click', 'control': c, 'target_class': T.classify_target(c, PAGE)}
        self.assertFalse(broker.runs_without_card({'steps': [step]}))
        allowed, why = T.research_decision({'mode': 'research', 'facts': []}, {'url': PAGE['url'], 'steps': [step], 'page_errors': [], 'visible_form_values': [], 'cookie_notice': False, 'detected_total': None})
        self.assertFalse(allowed); self.assertEqual(why, 'read_only')


class ScriptedReading(unittest.TestCase):
    def test_a_row_that_opens_a_record_is_reading(self):
        for label in ('Primary Care Physician', 'Primary Care Physician Waiting for interview Ref P01', 'Show more results', 'Claim 4471 Paid Dec 3'):
            self.assertTrue(T.scripted_reading(row('e1', label), PAGE), label)

    def test_words_that_name_an_action_are_not(self):
        for label in ('Apply now', 'Start interview', 'Add to cart', 'Sign in', 'Withdraw application', 'Delete', 'Buy now', 'Subscribe', 'Place order'):
            self.assertFalse(T.scripted_reading(row('e1', label), PAGE), label)

    def test_only_a_scripted_element_outside_every_form_with_words(self):
        self.assertFalse(T.scripted_reading(row('e1', 'Primary Care Physician', scripted=False), PAGE))
        self.assertFalse(T.scripted_reading(row('e1', 'Primary Care Physician', form_action='https://jobs.example.com/apply'), PAGE))
        self.assertFalse(T.scripted_reading(row('e1', 'Primary Care Physician', form=0), PAGE))
        self.assertFalse(T.scripted_reading(row('e1', ''), PAGE))
        self.assertFalse(T.scripted_reading(row('e1', 'Primary Care Physician', tag='button', type='submit'), PAGE))


class Icons(unittest.TestCase):
    def free(self, tag, label='', w=None, h=None, media=True):
        p = {'tag': tag, 'label': label, 'media': media, 'type': '', 'href': '', 'form_action': ''}
        if w is not None: p.update(w=w, h=h)
        return broker.view_only_point({'kind': 'click_xy', 'probe': p, 'target_class': {'class': 'neutral'}}, {'url': PAGE['url']})

    def test_a_picture_to_look_at_still_runs_without_a_card(self):
        self.assertTrue(self.free('img', w=400, h=300)); self.assertTrue(self.free('canvas', w=600, h=400)); self.assertTrue(self.free('svg', w=320, h=240))
        self.assertTrue(self.free('div', w=300, h=200))                      # a wrapper that holds nothing but a picture
        for tag in ('img', 'canvas', 'svg'): self.assertTrue(self.free(tag), tag)   # an older driver gives no size: the rule is as it was

    def test_a_small_unlabelled_graphic_is_an_icon_and_gets_a_card(self):
        for tag in ('svg', 'canvas', 'img'):
            self.assertFalse(self.free(tag, w=24, h=24), tag)
        self.assertFalse(self.free('canvas', w=160, h=30))                   # a button drawn on a canvas
        self.assertFalse(self.free('div', w=40, h=40))                       # a small wrapper around an icon

    def test_a_view_word_is_still_a_view_word_at_any_size(self):
        self.assertTrue(self.free('span', '×', 12, 12, media=False)); self.assertTrue(self.free('div', 'Zoom in', 20, 20, media=False))
        self.assertFalse(self.free('div', 'Delete', 20, 20, media=False))


class BrokerSide(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.p = Provider(); self.b = Broker(Path(self.tmp.name) / 'b.sqlite3', self.p)
        self.addCleanup(lambda: site_logins.RELAXED.__setitem__(0, False))

    def session_on(self, origin, page):
        s = self.b.call('open', {'request_id': 'site-open-' + origin[-8:], 'url': 'practice'})
        with self.b.db() as db:
            db.execute('UPDATE sessions SET origin=?,url=?,practice=0 WHERE id=?', (origin, page, s['id']))
        self.p.snap['url'] = page
        return s

    def jobs(self):
        s = self.session_on('https://jobs.example.com', 'https://jobs.example.com/applied')
        self.p.snap.update({'title': 'Applied jobs', 'text': 'Applied jobs\nOutpatient Primary Care Physician\nSelected\nPrimary Care Physician\nInterview pending',
                            'controls': [row('e1', 'Primary Care Physician'), row('e2', 'Start interview'),
                                         control('e3', 'button', 'Withdraw application') | {'tag': 'button', 'name': '', 'id': '', 'form_action': ''}]})
        return s

    def prep(self, s, rid, ref):
        return self.b.call('prepare', {'id': s['id'], 'request_id': rid, 'steps': [{'kind': 'click', 'ref': ref}]})

    def test_open_mode_a_scripted_title_runs_like_a_link_with_no_card(self):
        s = self.jobs(); self.b.call('relaxed_mode', {'on': True}, True)
        p = self.prep(s, 'open-title-0001', 'e1')
        step = json.loads(self.b.plan(p['id'])['plan'])['steps'][0]
        self.assertTrue(step['control'].get('scripted')); self.assertEqual(step['target_class']['class'], 'neutral')
        out = self.b.call('review', {'id': p['id']})
        self.assertTrue(out['ran_without_card']); self.assertEqual(self.p.acts, 1)

    def test_open_mode_start_interview_as_a_scripted_element_is_a_card(self):
        s = self.jobs(); self.b.call('relaxed_mode', {'on': True}, True)
        p = self.prep(s, 'interview-0001', 'e2')
        self.assertEqual(json.loads(self.b.plan(p['id'])['plan'])['steps'][0]['target_class']['class'], 'commit')
        out = self.b.call('review', {'id': p['id']})
        self.assertNotIn('ran_without_card', out); self.assertEqual(self.p.acts, 0)

    def test_read_only_site_the_title_opens_in_the_open_mode_only(self):
        s = self.jobs(); self.b.set_owner_json('site_policy', {'jobs.example.com': 'read_only'})
        with self.assertRaisesRegex(ValueError, 'read-only for the assistant'):          # the open mode is off: as before
            self.prep(s, 'ro-title-0001', 'e1')
        self.b.call('relaxed_mode', {'on': True}, True)
        self.assertTrue(self.prep(s, 'ro-title-0002', 'e1')['id'])                       # opening a row is reading
        for rid, ref in (('ro-interview-01', 'e2'), ('ro-withdraw-01', 'e3')):           # an action, scripted or a real button: never
            with self.assertRaisesRegex(ValueError, 'read-only for the assistant'):
                self.prep(s, rid, ref)
        self.assertEqual(self.p.acts, 0)

    def test_read_only_site_typing_and_position_clicks_stay_refused(self):
        s = self.jobs(); self.b.set_owner_json('site_policy', {'jobs.example.com': 'read_only'}); self.b.call('relaxed_mode', {'on': True}, True)
        self.p.snap['controls'].append(control('e4', 'text', 'Search jobs') | {'form_action': ''})
        with self.assertRaisesRegex(ValueError, 'read-only'):
            self.b.call('prepare', {'id': s['id'], 'request_id': 'ro-type-0001', 'steps': [{'kind': 'fill', 'ref': 'e4', 'value': 'physician'}]})
        with self.assertRaisesRegex(ValueError, 'read-only'):
            self.b.call('prepare', {'id': s['id'], 'request_id': 'ro-point-0001', 'steps': [{'kind': 'click_xy', 'look_id': 'x', 'target': 't1'}]})

    def test_the_owners_switch_reaches_the_driver(self):
        s = self.jobs()
        self.assertNotIn('scripted', self.b.drive_options(self.b.session(s['id'])))      # on: nothing is sent, the driver's default
        self.b.set_owner_json('browser_scripted', False)
        self.assertIs(self.b.drive_options(self.b.session(s['id']))['scripted'], False)
        self.b.set_owner_json('site_policy', {'jobs.example.com': 'read_only'}); self.b.call('relaxed_mode', {'on': True}, True)
        with self.assertRaisesRegex(ValueError, 'read-only for the assistant'):          # off: a read-only site is links only again
            self.prep(s, 'ro-title-0003', 'e1')


if __name__ == '__main__':
    unittest.main()
