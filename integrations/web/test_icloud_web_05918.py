"""0.59.20: icloud.com in the owner's own Chrome. Reading runs; what changes something is a card, in every mode; Find My is looked at only.
Made-up pages: how Apple's real pages name their controls is not tested here."""
import json
import unittest

import icloud_web as I
import task_policy as TP
from broker import runs_without_card, url
from test_lanes import Base as Lanes

HOME = 'https://www.icloud.com'
SEARCH = TP.search_field


def c(ref, label, tag='button', **kw):
    return {'ref': ref, 'tag': tag, 'type': '', 'role': '', 'name': '', 'id': '', 'label': label, 'href': '', 'form_action': '', 'disabled': False,
            'checked': False, 'value': '', 'options': [], **kw}


def step(kind, label='', tag='button', **kw):
    top = {k: kw.pop(k) for k in ('target_class', 'description', 'value') if k in kw}
    return {'kind': kind, 'control': c('e1', label, tag, **kw), **top}


class Rules(unittest.TestCase):
    def mark(self, s, page='/notes'):
        return I.judge(s, page if page.startswith('http') else HOME + page, SEARCH)

    def test_reading_is_not_marked(self):
        for s in (step('click', 'Notes', 'a', href=HOME + '/notes'), step('click', 'Recently Deleted'), step('click', 'Favorites'), step('click', 'Completed'), step('click', 'Download'),
                  step('click', 'Open'), step('click', 'Close'), step('click', 'Next photo'), step('click', 'as List', role='menuitemradio'), step('select', 'Sort by', 'select'),
                  step('click', 'New lease draft for the apartment', role='row'), step('click', 'New lease draft', role='treeitem'), step('click', 'Move to Tampa.pdf', 'div', role='row'),
                  step('click', 'Delete old backups before the end of the year', 'div', scripted=True), step('fill', 'Search', 'input', type='search', value='lease'),
                  {'kind': 'navigate', 'url': HOME + '/photos'}, {'kind': 'key', 'key': 'Escape', 'target_class': {'class': 'neutral'}}):
            self.assertIsNone(self.mark(s), s)

    def test_a_change_is_marked(self):
        for s in (step('click', 'New Note'), step('click', 'Delete'), step('click', 'Delete', 'div', role='row'), step('click', 'Move to…', role='option'), step('click', 'Rename'), step('click', 'Share'),
                  step('click', 'Add to Album'), step('click', 'Buy milk', 'input', type='checkbox'), step('click', 'Mark as completed', role='switch'), step('click', ''), step('click', 'button'),
                  step('click', 'Recover'), step('click', 'Turn off'), step('fill', 'Note', 'div', value='x'), step('fill', '', 'div', value='x'), step('select', 'Priority', 'select'),
                  step('click', 'Eliminar'), step('click', 'Nueva nota'), step('click', 'Compartir'), {'kind': 'upload', 'control': c('e1', 'Upload')},
                  {'kind': 'click_xy', 'description': 'the note called Lease'}, {'kind': 'key', 'key': 'Enter', 'control': c('e1', 'Note'), 'target_class': {'class': 'commit'}}):
            self.assertTrue(self.mark(s), s)

    def test_find_my_is_never_operated(self):
        for page in ('/find', '/find/', '/applications/find/current/en-us/index.html'):
            for s in (step('click', 'Play Sound'), step('click', 'Lost iPhone'), step('click', 'Erase This Device'), step('click', 'Remove'), step('click', ''), step('click', 'Directions'),
                      step('click', 'Reproducir sonido'), {'kind': 'click_xy', 'description': 'the phone on the map'}):
                with self.subTest(page=page, s=s), self.assertRaisesRegex(ValueError, 'Find My is only looked at'):
                    self.mark(s, page)
            self.assertIsNone(self.mark(step('click', 'Work iPhone, 2 minutes ago', 'div', role='listitem'), page))
        self.assertIsNone(self.mark(step('click', 'Find the lease'), '/findings'))

    def test_apple_account_pages_are_read_only(self):
        for host in I.ACCOUNT_HOSTS:
            with self.assertRaisesRegex(ValueError, 'read only'):
                self.mark(step('click', 'Change Password'), 'https://%s/account/manage' % host)
            self.assertIsNone(self.mark(step('click', 'Devices'), 'https://%s/account/manage' % host))

    def test_other_websites_and_apples_sign_in_box_are_not_judged_here(self):
        self.assertIsNone(self.mark(step('click', 'Delete'), 'https://www.example.com/'))
        self.assertIsNone(self.mark(step('click', 'Delete'), 'https://www.noticloud.com/'))
        self.assertIsNone(self.mark(step('fill', 'Email or Phone Number', 'input', frame={'origin': 'https://idmsa.apple.com'}), '/'))
        self.assertTrue(self.mark(step('fill', 'Note', 'div', frame={'origin': 'https://www.icloud.com'})))

    def test_addresses(self):
        for good in ('/', '/notes', '/iclouddrive/', '/photos', '/reminders', '/find'):
            url(HOME + good, resolve=False)
        url('https://share.icloud.com/photos/abc', resolve=False)
        for mail in ('/mail', '/mail/', '/applications/mail2/current/'):
            with self.assertRaisesRegex(ValueError, 'mail_icloud'):
                url(HOME + mail, resolve=False)
        for other in ('https://p52-caldav.icloud.com/', 'https://contacts.icloud.com/'):
            with self.assertRaisesRegex(ValueError, 'not a page'):
                url(other, resolve=False)
        self.assertIsNone(I.note('https://www.example.com/'))
        self.assertIn('Find My', I.note(HOME + '/find'))


class Tasks(unittest.TestCase):
    """The mark comes before every grant, approved word and approved fact of a task."""
    SPEC = {'title': 'Tidy my notes', 'goal': 'Delete the old notes.', 'facts': ['Lease ends in May'], 'fields': [], 'options': ['Delete', 'Buy milk'], 'limits': None, 'fill_form': True, 'never': [],
            'grants': list(TP.GRANTS), 'repeat_step': {'label': 'Delete', 'count': 9}, 'origin': HOME, 'site_login': 'icloud', 'read_urls': [], 'clicks': []}

    def plan(self, s):
        s = dict(s)
        why = I.judge(s, HOME + '/notes', SEARCH)
        if why:
            s['icloud'] = why
        if s['kind'] == 'click':
            s['target_class'] = TP.classify_target(s['control'], {'url': HOME + '/notes', 'relaxed': True})
        return {'url': HOME + '/notes', 'steps': [s], 'visible_form_values': [], 'page_errors': [], 'task_changed': [], 'relaxed': True}

    def test_a_change_is_never_done_by_a_task_or_by_the_open_mode(self):
        for s in (step('click', 'Delete'), step('click', 'Buy milk', 'input', type='checkbox'), step('fill', 'Note', 'div', value='Lease ends in May'), step('click', 'New Note'), step('click', '')):
            p = self.plan(s)
            self.assertEqual(TP.autonomous_decision(self.SPEC | {'mode': 'autonomous'}, p), (False, 'icloud_change'), s)
            self.assertEqual(TP.research_decision(self.SPEC | {'mode': 'research'}, p), (False, 'read_only'), s)
            self.assertFalse(TP.exact_routine_allowed(self.SPEC, p), s)
            self.assertFalse(runs_without_card(p), s)
        self.assertIn('icloud_change', TP.STOP_GUIDANCE)

    def test_reading_runs(self):
        p = self.plan(step('click', 'Recently Deleted'))
        self.assertTrue(runs_without_card(p))
        self.assertTrue(TP.research_decision(self.SPEC | {'mode': 'research'}, p)[0])


class Broker(Lanes):
    def open(self, path='/notes', controls=(), text='All iCloud'):
        self.start_pc()
        self.pc.snap = {'url': HOME + path, 'title': 'iCloud', 'text': text, 'controls': list(controls), 'page_errors': []}
        self.b.call('relaxed_mode', {'on': True}, True)
        s = self.b.call('open', {'request_id': 'open-icloud-1', 'url': HOME + path})
        return s['id']

    def prepare(self, sid, s, rid='icloud-step-1'):
        return self.b.call('prepare', {'request_id': rid, 'id': sid, 'steps': [s]})

    def acts(self):
        return [j for j in self.pc.seen if j['op'] == 'driver' and j['input']['operation'] == 'act']

    def test_never_in_the_cloud(self):
        with self.assertRaisesRegex(ValueError, 'own Chrome'):
            self.b.call('open', {'request_id': 'open-icloud-0', 'url': HOME + '/notes'})             # no computer at all
        self.start_pc()
        with self.assertRaises(ValueError) as e:
            self.b.call('open', {'request_id': 'open-icloud-1', 'url': HOME + '/notes', 'browser': 'cloud'})
        self.assertEqual(str(e.exception), I.HOME_ONLY)          # said at once: nothing about which computer is on
        self.b.routes.set_once('icloud.com', 'cloud')            # his route for one task does not take it there either
        with self.assertRaisesRegex(ValueError, 'own Chrome'):
            self.b.call('open', {'request_id': 'open-icloud-3', 'url': HOME + '/notes'})
        self.b.routes.take_once('icloud.com')
        self.b.lanes.set_rule('icloud.com', 'cloud')
        with self.assertRaisesRegex(ValueError, 'own Chrome'):
            self.b.call('open', {'request_id': 'open-icloud-2', 'url': HOME + '/notes'})
        self.assertEqual(self.provider.created, 0)

    def test_a_cloud_browser_cannot_be_moved_there(self):
        self.b.call('relaxed_mode', {'on': True}, True)
        s = self.b.call('open', {'request_id': 'open-other-1', 'url': 'https://www.example.com/', 'browser': 'cloud'})
        self.provider.snap = {**self.provider.snap, 'url': 'https://www.example.com/', 'controls': []}
        with self.assertRaisesRegex(ValueError, 'own Chrome'):
            self.prepare(s['id'], {'kind': 'navigate', 'url': HOME + '/notes'})

    def test_reading_runs_at_once_and_the_read_says_the_rules(self):
        sid = self.open(controls=[c('e1', 'Recently Deleted'), c('e2', 'Delete')])
        self.assertEqual(self.b.call('snapshot', {'id': sid})['icloud'], I.NOTE)
        p = self.prepare(sid, {'kind': 'click', 'ref': 'e1'})
        self.b.call('review', {'id': p['id']})
        self.assertEqual((len(self.acts()), self.provider.messages), (1, []))

    def test_a_change_is_a_card_in_the_open_mode(self):
        sid = self.open(controls=[c('e1', 'New Note'), c('e2', '', 'div', role='textbox', contenteditable=True), c('e3', 'Buy milk', 'input', type='checkbox'), c('e4', '')])
        for n, (s, says) in enumerate((({'kind': 'click', 'ref': 'e1'}, 'COMMIT'), ({'kind': 'fill', 'ref': 'e2', 'value': 'Lease ends in May'}, 'In your iCloud'),
                                       ({'kind': 'click', 'ref': 'e3'}, 'a tick iCloud saves at once'), ({'kind': 'click', 'ref': 'e4'}, 'a control without a name'))):
            p = self.prepare(sid, s, 'icloud-change-%d' % n)
            self.assertIn(says, self.b.preview(self.b_plan(p['id'])), s)
            self.b.call('review', {'id': p['id']})
            self.assertEqual(self.acts(), [], s)
            self.assertEqual(len(self.provider.messages), n + 1)
            self.b.call('cancel', {'id': p['id']})

    def test_a_change_is_a_card_on_the_owners_word_too(self):
        """0.59.23: /cards word lifts cards for steps he asks for; a change in iCloud stays his card in every mode."""
        self.b.call('cards_mode', {'mode': 'word'}, True)
        sid = self.open(controls=[c('e1', 'Delete')]); word = {'said': [{'text': 'delete the lease note', 'age_s': 5}]}
        p = self.b.call('prepare', {'id': sid, 'request_id': 'icloud-word-01', 'steps': [{'kind': 'click', 'ref': 'e1'}], 'asked': 'delete the lease note', 'owner_word': word})
        self.assertNotIn('owner_word', self.b_plan(p['id']))
        out = self.b.call('review', {'id': p['id'], 'owner_word': word})
        self.assertNotIn('ran_without_card', out)
        self.assertEqual((self.acts(), len(self.provider.messages)), ([], 1))

    def b_plan(self, pid):
        return json.loads(self.b.plan(pid)['plan'])

    def test_a_second_note_is_not_refused_as_a_second_press(self):
        sid = self.open(controls=[c('e1', 'New Note')])
        for n in (1, 2):
            p = self.prepare(sid, {'kind': 'click', 'ref': 'e1'}, 'icloud-note-%d' % n); self.b.call('review', {'id': p['id']})
            out = self.b.call('execute', {'id': p['id'], 'hash': self.b.plan(p['id'])['hash'][:16]}, True)
            self.assertEqual((out['status'], len(self.acts())), ('completed', n))

    def test_the_mark_is_part_of_what_is_approved(self):
        sid = self.open(controls=[c('e1', 'New Note')])
        self.assertTrue(self.b_plan(self.prepare(sid, {'kind': 'click', 'ref': 'e1'})['id'])['steps'][0]['icloud'])

    def test_find_my_offers_no_card(self):
        sid = self.open('/find', [c('e1', 'Play Sound'), c('e2', 'Work iPhone', 'div', role='listitem')])
        self.assertEqual(self.b.call('snapshot', {'id': sid})['icloud'], I.FIND_NOTE)
        with self.assertRaisesRegex(ValueError, 'only looked at'):
            self.prepare(sid, {'kind': 'click', 'ref': 'e1'})
        self.assertEqual((self.acts(), self.provider.messages), ([], []))

    def test_the_mail_page_points_to_the_mail_tools(self):
        self.start_pc()
        with self.assertRaisesRegex(ValueError, 'mail_icloud_search'):
            self.b.call('open', {'request_id': 'open-mail-1', 'url': HOME + '/mail/'})

    def test_signed_out_is_said_with_the_way_in(self):
        self.start_pc()
        self.b.call('home_signin', {'site': 'icloud.com'}, True)
        self.b.call('home_ready', {'site': 'icloud'}, True)
        self.pc.snap = {'url': HOME + '/notes', 'title': 'Notes - Apple iCloud', 'text': 'Notes', 'controls': [c('e1', 'Help'), c('e2', 'Sign In')], 'page_errors': []}
        s = self.b.call('open', {'request_id': 'open-icloud-9', 'url': HOME + '/notes'})
        snap = self.b.call('snapshot', {'id': s['id']})['snapshot']
        self.assertEqual(snap['site_login_status'], 'signed_out')
        self.assertIn('web_home_signin site=icloud', snap['site_login_guidance'])
        self.pc.snap['controls'] = [c('e1', 'Sign in to the wifi', 'div', role='treeitem')]          # a note with such a title
        self.assertNotIn('site_login_status', self.b.call('snapshot', {'id': s['id']})['snapshot'])

    def test_the_owner_signs_in_at_the_pc(self):
        self.start_pc()
        out = self.b.call('home_signin', {'site': 'icloud.com'}, True)
        self.assertEqual(self.b.sites.row('icloud')['start_url'], HOME + '/')
        self.assertEqual(self.b.lanes.rule_for('www.icloud.com')['lane'], 'home')
        self.assertIn('icloud', json.dumps(out))


if __name__ == '__main__':
    unittest.main()
