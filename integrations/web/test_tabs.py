"""0.51.19 (Nov 28, MyChart Central on the Mac): tabs, phase 1. The owner signed in to a shared sign-in site whose home page
lists his health systems; the link to one opens a NEW TAB on that system's website, carrying the sign-in. The driver used to
read the tab's address and close it ("I can't inspect that tab from the current session"), and the assistant then started a
second sign-in on the system's own page. Now the driver keeps the tab (driver 0.43.0) and the browser session moves to it:
later steps run in that tab, on that website. A never-list website, a non-public address and a practice browser are not
followed (the tab is closed). Plans made for the old page are void. The vault's fresh sign-in tab resets the move."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from broker import Broker
from test_broker import Provider, control

HOME = 'https://central.example-id.org/app/home'
TAB = 'A1B2C3D4E5F60718293A4B5C6D7E8F90'


def link(label, href):
    # As on such home pages: the organisation is opened by the page's own code (no address of another website in the link itself;
    # a plain link to another website is still refused before the click, as before).
    return control('e3', 'button', label) | {'tag': 'button', 'role': 'button', 'href': '', 'form_action': '', 'type': 'button', 'name': '', 'id': ''}


class Tabs(Provider):
    def __init__(self):
        super().__init__(); self.to = 'https://chart.lakeside-health.org/Home'; self.keep = True; self.seen = []; self.closed = []
        self.snap = {'url': HOME, 'title': 'Shared ID', 'text': 'Linked organisations', 'controls': [link('Lakeside Health System', self.to)], 'frame_count': 0, 'form_errors': []}

    def run(self, s, operation, **kwargs):
        self.seen.append((operation, s.get('tab') or '', s.get('origin'), s.get('site_domain'), kwargs.get('adopt_tabs')))
        if operation == 'tabs':
            self.closed += kwargs.get('close') or []
            return {'ok': True, 'tabs': [], 'closed': kwargs.get('close')}
        if operation == 'act':
            self.acts += 1
            host = self.to.split('/')[2]
            return {'ok': False, 'kind': 'left_site', 'url': self.to, 'host': host, 'new_tab': True, 'steps_done': 1, **({'tab_kept': True, 'tab': TAB} if self.keep else {})}
        return super().run(s, operation, **kwargs)


class TabTests(unittest.TestCase):
    def setUp(self):
        dns = patch('socket.getaddrinfo', return_value=[(2, 1, 6, '', ('93.184.216.34', 443))]); dns.start(); self.addCleanup(dns.stop)
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.provider = Tabs()
        self.b = Broker(Path(self.tmp.name) / 'test.sqlite3', self.provider)
        self.s = self.b.call('open', {'request_id': 'tabs-0001', 'url': HOME})

    def press(self, rid='link-0001'):
        p = self.b.call('prepare', {'id': self.s['id'], 'request_id': rid, 'steps': [{'kind': 'click', 'ref': 'e3'}]})
        if p.get('status') not in ('completed', 'left_site'):
            self.b.call('review', {'id': p['id']}); r = self.b.plan(p['id'])
            p = self.b.call('execute', {'id': p['id'], 'hash': r['hash'][:16]}, True)
        return p

    def test_the_browser_follows_the_tab_the_link_opened(self):
        out = self.press()
        self.assertEqual(out['status'], 'left_site')
        g = out['left_site']
        self.assertTrue(g['followed']); self.assertEqual(g['host'], 'chart.lakeside-health.org'); self.assertEqual(g['browser'], self.s['id'])
        for words in ('now working in that tab', 'web_browser_snapshot id ' + self.s['id'], 'Do NOT open another browser', 'do NOT ask the owner', 'needs no approval', 'web_task_prepare'):
            self.assertIn(words, g['next'])
        self.assertNotIn('web_browser_open url=', g['next'], 'no second browser')
        s = self.b.session(self.s['id'])
        self.assertEqual((s['tab'], s['origin'], s['site_domain'], s.get('moved_tab')), (TAB, 'https://chart.lakeside-health.org', 'lakeside-health.org', True))
        self.assertTrue(any(op == 'act' and adopt is True for op, _, _, _, adopt in self.provider.seen), 'the driver was asked to keep such a tab')
        self.assertEqual(self.provider.closed, [], 'the tab is kept')
        # the next read runs in that tab, on that website
        self.provider.snap = {**self.provider.snap, 'url': 'https://chart.lakeside-health.org/Home', 'title': 'Lakeside', 'text': 'Welcome', 'controls': [link('Log out', 'https://chart.lakeside-health.org/out')]}
        self.b.call('snapshot', {'id': self.s['id']})
        op, tab, origin, dom, _ = self.provider.seen[-1]
        self.assertEqual((op, tab, origin, dom), ('snapshot', TAB, 'https://chart.lakeside-health.org', 'lakeside-health.org'))
        self.assertEqual(self.provider.acts, 1)

    def test_a_never_list_website_is_not_followed_and_its_tab_is_closed(self):
        self.provider.to = 'https://www.paypal.com/signin'
        out = self.press()
        self.assertEqual(out['status'], 'left_site'); self.assertFalse(out['left_site'].get('followed'))
        self.assertEqual(self.provider.closed, [TAB])
        s = self.b.session(self.s['id'])
        self.assertEqual((s['tab'], s['origin']), ('', 'https://central.example-id.org'))

    def test_an_older_driver_that_closed_the_tab_gets_the_old_guidance(self):
        self.provider.keep = False
        out = self.press()
        self.assertFalse(out['left_site'].get('followed')); self.assertIn('web_browser_open url="https://chart.lakeside-health.org/Home"', out['left_site']['next'])
        self.assertEqual(self.b.session(self.s['id'])['tab'], '')

    def test_a_tab_name_that_is_not_one_and_a_practice_browser_are_refused(self):
        s = self.b.session(self.s['id'])
        self.assertFalse(self.b.adopt_tab(s, {'tab': '../x', 'url': self.provider.to})['ok'])
        self.assertFalse(self.b.adopt_tab({**s, 'practice': 1}, {'tab': TAB, 'url': self.provider.to})['ok'])
        self.assertFalse(self.b.adopt_tab(s, {'tab': TAB, 'url': 'http://chart.lakeside-health.org/'})['ok'], 'not https')
        self.assertEqual(self.b.session(self.s['id'])['tab'], '')

    def test_the_vaults_fresh_sign_in_tab_resets_the_move_and_a_closed_tab_is_named(self):
        self.press()
        self.assertEqual(self.b.session(self.s['id'])['tab'], TAB)
        with patch.object(self.provider, 'run', return_value={'ok': False, 'kind': 'tab_gone'}):
            with self.assertRaisesRegex(ValueError, 'has closed, so nothing was read'):
                self.b.call('snapshot', {'id': self.s['id']})
        self.b.tab_reset(self.s['id'])
        self.assertEqual(self.b.session(self.s['id'])['tab'], '')


if __name__ == '__main__':
    unittest.main()
