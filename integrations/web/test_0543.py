"""0.54.3 (Dec 1, owner, live on the Mac): "make the browser web address agnostic ... the whole purpose of requesting a screenshot
is for me to see what is going on" and "I need the browser to have multi-tab functionality, max 4". Outlook on the Mac went to
Microsoft's sign-in page; the screenshot was refused ("the site address changed"), "Send notification" was "outside the browser's
current scope", and Walmart could not open because "the Mac browser is still occupied by the Outlook sign-in page"."""
import json
import threading
import unittest
from pathlib import Path
import site_logins
from test_lanes import Base, FakePC

OUTLOOK = 'https://outlook.live.com/mail/0/'
MS_SIGNIN = 'https://login.microsoftonline.com/common/oauth2/v2.0/authorize'


class Mac(FakePC):
    """The Mac's worker, with a browser that keeps real tabs (driver 0.45.6 'tabs' op)."""
    def __init__(self, root):
        super().__init__(root, name='mac')
        h = json.loads((self.root / 'hello.json').read_text()); h['label'] = 'MacBook Pro'; (self.root / 'hello.json').write_text(json.dumps(h))
        self.tabs = [{'tab': 'T0OUTLOOK000001', 'opener': '', 'url': OUTLOOK}]


class OpenBrowser(Base):
    def setUp(self):
        import broker
        broker.RELAXED_DEFAULT[0] = True; self.addCleanup(broker.RELAXED_DEFAULT.__setitem__, 0, False)   # the shipped default
        super().setUp()
        self.mac = Mac(Path(self.tmp.name) / 'lanes')
        t = threading.Thread(target=self.mac.run, daemon=True); t.start(); self.addCleanup(setattr, self.mac, 'stop', True)
        real = self.b.lanes.run; self.ops = []
        def run(session, operation, **kw):
            self.ops.append((operation, session.get('tab') or '', kw))
            if operation != 'tabs':
                return real(session, operation, **kw)
            closed = [t for t in kw.get('close') or []]
            self.mac.tabs = [t for t in self.mac.tabs if t['tab'] not in closed]
            out = {'ok': True, 'closed': closed, 'max': 4}
            if kw.get('open'):
                if len(self.mac.tabs) >= 4:
                    return {'ok': False, 'kind': 'tab_limit', 'max': 4}
                tid = 'T%dNEWTAB0000%02d' % (len(self.mac.tabs), len(self.mac.tabs))
                self.mac.tabs.append({'tab': tid, 'opener': '', 'url': kw['open']})
                out.update(opened=tid, opened_url=kw['open'])
            out['tabs'] = list(self.mac.tabs)
            return out
        self.b.lanes.run = run

    def open(self, url, rid):
        return self.b.call('open', {'request_id': rid, 'url': url, 'browser': 'mac'})

    def test_on_by_default_and_every_address_is_in_scope(self):
        self.assertTrue(self.b.relaxed())
        s = {'origin': 'https://outlook.live.com', 'site_domain': 'live.com'}
        for where in ('https://login.microsoftonline.com', 'https://www.walmart.com', 'http://intranet.example.org'):
            self.assertTrue(site_logins.in_scope(s, where), where)
            self.assertFalse(site_logins.in_scope(s, where, strict=True), where)     # which login a site belongs to: unchanged
        self.assertFalse(site_logins.in_scope(s, 'file:///etc/passwd'))
        self.b.call('relaxed_mode', {'on': False}, True)
        self.assertFalse(site_logins.in_scope(s, 'https://www.walmart.com'))
        self.assertIn('address-agnostic', self.b.call('relaxed_mode', {})['note'])

    def test_walmart_opens_in_a_new_tab_and_outlook_stays_open(self):
        first = self.open(OUTLOOK, 'outlook-0001')
        out = self.open('https://www.walmart.com/', 'walmart-0001')
        self.assertTrue(out['opened_in_new_tab']); self.assertEqual(out['id'], first['id'])
        self.assertIn('NEW TAB', out['note']); self.assertIn('still open', out['note'])
        self.assertEqual([t['url'] for t in out['tabs']], [OUTLOOK, 'https://www.walmart.com/'])
        self.assertEqual([t['working'] for t in out['tabs']], [False, True])
        s = self.b.session(first['id'])
        self.assertEqual((s['origin'], s['tab']), ('https://www.walmart.com', 'T1NEWTAB000001'))
        # back to Outlook, then close Walmart
        back = self.b.call('tab', {'id': first['id'], 'op': 'switch', 'tab': 'T0OUTLOOK000001'})
        self.assertEqual([t['working'] for t in back['tabs']], [True, False])
        self.assertEqual(self.b.session(first['id'])['origin'], 'https://outlook.live.com')
        self.b.call('tab', {'id': first['id'], 'op': 'close', 'tab': 'T1NEWTAB000001'})
        self.assertEqual(len(self.mac.tabs), 1)

    def test_four_tabs_at_most_and_the_limit_is_explained(self):
        first = self.open(OUTLOOK, 'outlook-0002')
        for i, site in enumerate(('https://www.walmart.com/', 'https://www.target.com/', 'https://www.cvs.com/')):
            self.b.call('tab', {'id': first['id'], 'op': 'open', 'url': site})
        self.assertEqual(len(self.mac.tabs), 4)
        with self.assertRaisesRegex(ValueError, 'already has 4 tabs open'):
            self.b.call('tab', {'id': first['id'], 'op': 'open', 'url': 'https://www.kroger.com/'})
        with self.assertRaisesRegex(ValueError, 'Give the tab ID'):
            self.b.call('tab', {'id': first['id'], 'op': 'switch'})
        with self.assertRaisesRegex(ValueError, 'No open tab'):
            self.b.call('tab', {'id': first['id'], 'op': 'switch', 'tab': 'NOSUCHTAB0001'})

    def test_never_list_and_non_web_addresses_are_still_refused(self):
        first = self.open(OUTLOOK, 'outlook-0003')
        with self.assertRaises(ValueError):
            self.b.call('tab', {'id': first['id'], 'op': 'open', 'url': 'javascript:alert(1)'})

    def test_a_redirect_is_followed_even_on_a_saved_login_browser(self):
        first = self.open(OUTLOOK, 'outlook-0004')
        s = dict(self.b.session(first['id'])); s['site_login'] = 'outlook'
        self.assertFalse(self.b.rehome(s, MS_SIGNIN))                    # old rule: a saved login never re-anchors
        self.assertTrue(self.b.rehome(s, MS_SIGNIN, force=True))         # open browser: the browser follows the page
        self.assertEqual(self.b.session(first['id'])['origin'], 'https://login.microsoftonline.com')


if __name__ == '__main__':
    unittest.main()
