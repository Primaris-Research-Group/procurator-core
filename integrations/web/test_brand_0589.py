"""0.58.9: every page of the box opens like a section of the landing page and in the colours this device chose (brand.py)."""
import re
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import activity
import activity_page
import brand as B
import connector_http
import dashboard
import dashboard_assets as A
import dashboard_vault as DV
import miniapp
import mission_page
import setup_wizard
import signin_page
import test_dashboard
from test_signin_page import free_port

HERE = Path(__file__).resolve().parent


class Look(unittest.TestCase):
    def test_dark_unless_this_device_chose_otherwise(self):
        for cookies, want in ((None, 'dark'), ('', 'dark'), ('a=b', 'dark'), ('pc_look=light', 'light'), ('a=b; pc_look=auto; c=d', 'auto'),
                              ('pc_look=lightish', 'dark'), ('xpc_look=light', 'dark'), ('pc_look="><script>', 'dark')):
            self.assertEqual(B.look_of(cookies), want, cookies)
        page = '<style>' + B.TOKENS + '</style>'
        self.assertIs(B.look(page, None), page)
        self.assertEqual(B.look(page, 'pc_look=light'), '<style>' + B.LOOKS['light'] + '</style>')
        self.assertEqual(B.look(b'png', 'pc_look=light'), b'png')

    def test_both_looks_have_every_colour(self):
        names = lambda s: set(re.findall(r'--[a-z0-9-]+(?=:)', s))
        self.assertEqual(names(B.LIGHT), names(B.DARK))
        used = set(re.findall(r'var\((--[a-z0-9-]+)', A.CSS + DV.CSS + B.PLAIN_CSS + connector_http.CSS + setup_wizard.PAGE + signin_page.PAGE + mission_page.PAGE + activity.PAGE))
        own = names(A.CSS + signin_page.PAGE + mission_page.PAGE)       # a page's own names for a brand colour
        self.assertLessEqual(used, names(B.TOKENS) | own)

    def test_words_are_readable_on_every_ground(self):
        """WCAG AA (4.5) for text, in both looks."""
        def lum(h):
            c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            c = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in c]
            return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]
        ratio = lambda a, b: (max(lum(a), lum(b)) + .05) / (min(lum(a), lum(b)) + .05)
        for name, tokens in (('light', B.SHARED + B.LIGHT), ('dark', B.SHARED + B.DARK)):
            t = dict(re.findall(r'--([a-z0-9-]+):(#[0-9A-F]{6})', tokens))
            for fg, bg in [(f, b) for f in ('fg', 'muted', 'label', 'accent', 'signal') for b in ('bg', 'card')] + [
                    ('ok-fg', 'ok-bg'), ('warn-fg', 'warn-bg'), ('bad-fg', 'bad-bg'), ('btn-fg', 'btn-bg'), ('bar-fg', 'bar'), ('bar-muted', 'bar'), ('muted', 'side')]:
                self.assertGreaterEqual(ratio(t[fg], t[bg]), 4.5, '%s: %s on %s' % (name, fg, bg))

    def test_no_page_follows_the_device_by_itself(self):
        """A rule for a device in dark mode, in a page that is light or dark by the owner's choice, mixes the two."""
        for name, css in (('dashboard', A.CSS), ('vault', DV.CSS), ('plain', B.PLAIN_CSS), ('connector', connector_http.CSS), ('setup', setup_wizard.PAGE),
                          ('sign-in', signin_page.PAGE), ('upload', mission_page.PAGE), ('activity', activity.PAGE)):
            self.assertNotIn('prefers-color-scheme:dark', css.replace(B.TOKENS, ''), name)


class Plain(unittest.TestCase):
    def test_a_message_page_has_the_logo_and_one_style_with_its_own_nonce(self):
        for page in (mission_page.message_page('Not found.'), activity_page.message_page('Not found.'), signin_page.message_page('Not found.'),
                     dashboard.message_page('Not found.'), connector_http.plain_page('Could not connect', 'Why <b>')):
            out, nonce = B.seal(page)
            self.assertEqual(out.count('nonce="%s"' % nonce), 1)
            self.assertNotIn(B.PLAIN_NONCE, out)
            self.assertIn('/assistant/dashboard/assets/procurator-mark.svg', out)
            self.assertIn('class="pc-kicker"', out)
            self.assertNotIn('style=', out.split('</style>', 1)[1], 'an inline style would be refused by the page policy')
        self.assertIn('Why &lt;b&gt;', page)
        self.assertEqual(B.seal('<p>x</p>'), ('<p>x</p>', None))

    def test_the_small_servers_send_that_nonce_and_the_devices_colours(self):
        class Nobody:
            def call(self, *a):
                raise ValueError('This link has expired.')
        for mod, path in ((signin_page, '/assistant/signin/'), (mission_page, '/assistant/missions/'), (activity_page, '/assistant/activity/')):
            port = free_port(); server = mod.start(Nobody(), port); self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
            for cookie, look in (('', 'dark'), ('pc_look=light', 'light')):
                with self.assertRaises(urllib.error.HTTPError) as e:
                    urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:%d%s%s' % (port, path, 'T' * 43), headers={'Cookie': cookie}), timeout=5)
                body = e.exception.read().decode(); e.exception.close()
                self.assertEqual(e.exception.code, 410)
                nonce = re.search(r'<style nonce="([^"]+)"', body).group(1)
                self.assertIn("style-src 'nonce-%s'" % nonce, e.exception.headers['Content-Security-Policy'])
                self.assertIn(B.LOOKS[look], body, mod.__name__)
                self.assertIn('This link has expired.', body)

    def test_the_telegram_page_is_on_ink_with_the_logo(self):
        p = miniapp.page('n', '/assistant/dashboard')
        self.assertIn('/assistant/dashboard/assets/procurator-mark.svg', p)
        self.assertIn('background:var(--bar)', p)
        self.assertEqual(p.count('nonce="n"'), 3)


class Pages(test_dashboard.Tests):
    """Every tab, through the dashboard's own server."""
    def test_every_tab_opens_with_its_section_and_its_name(self):
        self.login()
        for slug, label in dashboard.TABS:
            if slug == 'builds': continue      # PROCURATOR-X, where installed, draws this page's heading itself
            status, page = self.req('/' + slug)
            self.assertEqual(status, 200, slug)
            main = page[page.index('<main'):]
            group = next(g for g, slugs in dashboard.MENU_GROUPS if slug in slugs)
            self.assertEqual(page.count('<h1>'), 1, slug)
            self.assertIn('<div class="pagehead"><p class="kicker">%s</p><h1>%s</h1></div>' % (group, label), main)

    def test_an_add_ons_page_keeps_its_own_heading(self):
        page = self.dash.page('settings', '<div class="pagehead" id="x-brand"><h1>Builds</h1></div><p>x</p>', 'n', 'c')
        self.assertEqual(page.count('class="pagehead"'), 1)

    def test_appearance_is_a_choice_of_this_device(self):
        self.login()
        _, page = self.req('/settings')
        self.assertIn(B.LOOKS['dark'], page)
        self.assertIn('data-look="dark" aria-pressed="true"', page)
        session = dashboard.COOKIE + '=' + self.cookie
        for look in ('light', 'auto'):
            _, page = self.req('/settings', headers={'Cookie': session + '; pc_look=' + look})
            self.assertIn(B.LOOKS[look], page)
            self.assertNotIn(B.LOOKS['dark'], page)
            self.assertIn('data-look="%s" aria-pressed="true"' % look, page)
        self.assertIn("document.cookie='pc_look='+v+';Path=/;", page, 'kept on the device; nothing is sent')

    def test_sign_in_and_passkey_pages(self):
        _, page = self.req('/signin')
        self.assertIn('<body class="plain">', page)
        self.assertIn('<p class="kicker">Your dashboard</p><h1>Sign in</h1>', page)
        self.assertIn('/assets/procurator-mark.svg', page)
        status, page = self.req('/nope-not-a-page')
        self.assertIn('pc-kicker', page, 'the signed-out page')


# the box's own tests run in test_dashboard.py; here only the ones above
for _n in [n for n in dir(test_dashboard.Tests) if n.startswith('test_')]:
    setattr(Pages, _n, None)


if __name__ == '__main__':
    unittest.main()
