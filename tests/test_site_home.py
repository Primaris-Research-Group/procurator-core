"""The product's own home (landing/home.json): the --landing-only build and the docs root's forward once the home is live."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'docs' / 'site'))
import build  # noqa: E402

HOME = 'https://procurator.primaris-research.org/'


class HomeConfigTest(unittest.TestCase):
    def setUp(self):
        self.b = build.Build.__new__(build.Build)
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / 'landing').mkdir()
        self.site = mock.patch.object(build, 'SITE', self.tmp)
        self.site.start()

    def tearDown(self):
        self.site.stop()

    def write(self, data):
        (self.tmp / 'landing' / 'home.json').write_text(data if isinstance(data, str) else json.dumps(data))

    def test_no_file_means_this_site_is_the_home(self):
        self.assertEqual(self.b.home(), (build.SITE_URL, False))

    def test_url_and_live_are_checked(self):
        self.write({'url': HOME, 'live': True})
        self.assertEqual(self.b.home(), (HOME, True))
        for bad in ({'url': 'http://procurator.primaris-research.org/'}, {'url': 'https://procurator.primaris-research.org'},
                    {'url': build.SITE_URL}, {'url': HOME, 'live': 'yes'}, '{nope'):
            self.write(bad)
            with self.assertRaises(SystemExit):
                self.b.home()

    def test_committed_home_is_valid(self):
        self.site.stop()
        try:
            url, live = self.b.home()
        finally:
            self.site.start()
        self.assertEqual(url, HOME)
        self.assertIsInstance(live, bool)


class HomePagesTest(unittest.TestCase):
    def test_redirect_keeps_anchors_and_names_the_home(self):
        t = build.HOME_REDIRECT.format(home=HOME, host='procurator.primaris-research.org')
        self.assertIn("location.replace('%s' + location.search + location.hash)" % HOME, t)
        self.assertIn('<link rel="canonical" href="%s">' % HOME, t)
        self.assertIn('href="docs/"', t)

    def test_home_404_forwards_the_path_to_the_docs_host_only(self):
        t = build.HOME_404.format(docs=build.SITE_URL, home=HOME)
        self.assertIn("location.replace('%s' + p" % build.SITE_URL, t)
        self.assertIn(".replace(/^\\/+/,'')", t)   # //other.host cannot become a host: the docs address is fixed

    def test_landing_only_build(self):
        out = Path(tempfile.mkdtemp()) / 'home'
        b = build.Build(str(ROOT), False)
        with mock.patch.object(b, 'home', return_value=(HOME, False)):
            b.run_landing(out, None)
        t = (out / 'index.html').read_text()
        self.assertIn('<link rel="canonical" href="%s">' % HOME, t)
        self.assertIn('og:url" content="%s"' % HOME, t)
        self.assertIn('href="%sdocs/"' % build.SITE_URL, t)
        self.assertIn('href="%ssetup/install/"' % build.SITE_URL, t)
        self.assertEqual(re.findall(r'href="(?!#|assets/|https?:|mailto:)[^"]*"', t), [])
        for f in ('assets/favicon.svg', 'assets/procurator-logo.svg', 'assets/procurator-social.png', '404.html', 'robots.txt'):
            self.assertTrue((out / f).exists(), f)
        for m in re.findall(r'(?:src|poster)="(assets/[^"]+)"|url\("(assets/[^"]+)"\)', t):
            self.assertTrue((out / (m[0] or m[1])).exists(), m)


class XPagesTest(unittest.TestCase):
    """PROCURATOR-X's pages (landing/x/): built beside the landing page, at their own paths, with their links turned to
    their depth. They say what the add-on does and whether it is on in its preview; they carry no proof levels."""
    PAGES = {'x/index.html': 'x/', 'x/guide/index.html': 'x/guide/'}

    @classmethod
    def setUpClass(cls):
        cls.out = Path(tempfile.mkdtemp()) / 'home'
        b = build.Build(str(ROOT), False)
        with mock.patch.object(b, 'home', return_value=(HOME, False)):
            b.run_landing(cls.out, None)

    def test_pages_are_listed_and_built(self):
        self.assertEqual(set(build.LANDING_PAGES), set(self.PAGES))
        for page in self.PAGES:
            self.assertTrue((self.out / page).exists(), page)

    def test_each_page_names_its_own_address(self):
        for page, folder in self.PAGES.items():
            t = (self.out / page).read_text()
            self.assertIn('<link rel="canonical" href="%s%s">' % (HOME, folder), t)
            self.assertIn('og:url" content="%s%s"' % (HOME, folder), t)

    def test_links_and_assets_resolve_from_the_page(self):
        for page, folder in self.PAGES.items():
            t = (self.out / page).read_text()
            self.assertEqual(re.findall(r'href="(?!#|(?:\.\./)*assets/|https?:|mailto:)[^"]*"', t), [], page)
            self.assertIn('href="%s"' % HOME, t)                       # back to the landing page
            self.assertIn('href="%sdocs/"' % build.SITE_URL, t)        # the guide stays on the docs host
            self.assertIn('href="%s"' % build.X_REPO_URL, t)
            found = re.findall(r'(?:src|href|poster)="((?:\.\./)*assets/[^"]+)"|url\("((?:\.\./)*assets/[^"]+)"\)', t)
            self.assertTrue(found, page)
            for m in found:
                self.assertTrue((self.out / folder / (m[0] or m[1])).resolve().exists(), (page, m))
            for anchor in set(re.findall(r'href="#([^"]+)"', t)):
                self.assertIn('id="%s"' % anchor, t, (page, anchor))

    def test_landing_page_links_to_both_and_no_longer_calls_x_planned(self):
        t = (self.out / 'index.html').read_text()
        self.assertIn('href="%sx/"' % HOME, t)
        self.assertIn('href="%sx/guide/"' % HOME, t)
        self.assertIn('id="x"', t)
        self.assertNotIn('Public after its first real code tests', t)

    def test_the_next_update_becomes_new_with_its_release(self):
        # What PR 27 holds is announced as built and not released, and turns into "New in" by itself the day 0.59.23 is the release.
        for release, released in (('0.59.14', False), ('0.59.22', False), ('0.59.23', True), ('0.60.0', True)):
            built = Path(tempfile.mkdtemp())
            (built / 'assets').mkdir()
            b = build.Build(str(ROOT), False)
            b.release = release
            b.landing(built)
            t = (built / 'index.html').read_text()
            self.assertEqual('New in 0.59.15 to 0.59.23' in t, released, release)
            self.assertEqual('In the next update' in t, not released, release)
            self.assertNotRegex(t, r'<!--/?(from|until)')

    def test_x_page_lists_its_live_runs_with_their_dates(self):
        t = (self.out / 'x/index.html').read_text()
        live = t[t.index('id="live"'):t.index('<!-- end of the live runs -->')]
        self.assertGreaterEqual(len(re.findall(r'>Dec \d+', live)), 4)
        self.assertIn('None has ended verified yet', live)     # change it with the first run that does, and not before

    def test_x_pages_carry_no_proof_level(self):
        # The landing page's proof chips (Proven, Partly proven, Tested) are for features with a recorded run. X's pages
        # say on or off; a proof level goes on them only with a recorded live run, and then this test changes with it.
        for page in self.PAGES:
            t = (self.out / page).read_text()
            self.assertEqual(re.findall(r'>\s*(Proven|Partly proven|Tested)\s*<', t), [], page)

    def test_pages_say_so_while_this_release_is_outside_the_add_ons_range(self):
        # PROCURATOR-X 0.3.15 takes >=0.59.14 <0.60.0 (build.X_NEEDS); 0.59.13 is outside it now.
        note = 'or newer, below 0.60: the current release is'
        for release, shown in (('0.58.8', True), ('0.59.0', True), ('0.59.13', True), ('0.59.14', False), ('0.59.23', False), ('0.60.0', True)):
            built = Path(tempfile.mkdtemp())
            (built / 'assets').mkdir()
            b = build.Build(str(ROOT), False)
            b.release = release
            b.landing(built)
            for page in ('index.html',) + tuple(self.PAGES):
                t = (built / page).read_text()
                self.assertEqual(note in t, shown, (release, page))
                self.assertNotIn('xwait', t)
                if shown:
                    self.assertIn('the current release is %s' % release, t)

    def test_the_next_version_says_it_is_not_released(self):
        # Two agents with shared context (X 0.4) is described ahead of its release, on the engineering page and nowhere as a
        # thing to run: the section says so twice, and the user guide does not give its commands. When X 0.4 ships, this changes.
        t = (self.out / 'x/index.html').read_text()
        section = t[t.index('<section id="agents"'):t.index('<section id="catalog"')]
        self.assertIn('not released', section)
        self.assertIn('None of these commands work in 0.3.15', section)
        for command in ('/xrun', '/shared'):
            self.assertNotIn(command, t.replace(section, ''), command)
            for page in ('index.html', 'x/guide/index.html'):
                self.assertNotIn(command, (self.out / page).read_text(), (page, command))
        self.assertIn('is not in a release yet', (self.out / 'index.html').read_text())

    def test_x_pages_carry_x_own_mark_and_the_red_x(self):
        red = 'PROCURATOR-<span style="color: #FF4B4B">X</span>'
        for page, folder in self.PAGES.items():
            t = (self.out / page).read_text()
            up = '../' * folder.count('/')
            self.assertIn('src="%sassets/procurator-x-logo.svg"' % up, t, page)
            self.assertNotIn('assets/procurator-logo.svg', t, page)          # never the base agent's keyhole mark
            self.assertIn('href="%sassets/favicon-x.svg"' % up, t, page)
            self.assertIn('og:image" content="%sassets/procurator-x-social.png"' % HOME, t, page)
            self.assertGreaterEqual(t.count(red), 3, page)                   # header, hero chip, footer
            self.assertNotIn('letter-spacing: 0.1em">PROCURATOR-X<', t, page)  # no wordmark with a plain X
        t = (self.out / 'index.html').read_text()
        self.assertEqual(t.count(red), 2)                                    # its section's lockup and the Open source card
        self.assertIn('src="assets/procurator-logo.svg"', t)                 # the landing page keeps its own mark
        for mark, name in (('procurator-logo.svg', '<span>PROCURATOR</span>'), ('procurator-x-logo.svg', '<span>PROCURATOR-<span')):
            self.assertIn('<img src="assets/%s" alt="" width="34" height="34" style="display: block">%s' % (mark, name), t)   # both Open source cards: mark, then name
        for f in ('procurator-x-logo.svg', 'favicon-x.svg', 'procurator-x-social.png'):
            self.assertTrue((self.out / 'assets' / f).exists(), f)

    def test_source_pages_are_written_from_the_landing_folder(self):
        for page in self.PAGES:
            t = (ROOT / 'docs' / 'site' / 'landing' / page).read_text()
            self.assertNotIn('"../', t, page)
            self.assertIn('@HOME@', t)

    def test_docs_site_keeps_no_copy_once_the_home_is_live(self):
        built = Path(tempfile.mkdtemp())
        (built / 'assets').mkdir()
        b = build.Build(str(ROOT), False)
        b.landing(built, subpages=False)
        self.assertTrue((built / 'index.html').exists())
        self.assertFalse((built / 'x').exists())
        b.landing(built)
        t = (built / 'x' / 'guide' / 'index.html').read_text()
        self.assertIn('href="../../"', t)            # the landing page, two folders up
        self.assertIn('href="../../docs/"', t)       # the guide, from the landing page's folder
        self.assertIn('src="../../assets/procurator-x-logo.svg"', t)


if __name__ == '__main__':
    unittest.main()
