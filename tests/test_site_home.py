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


if __name__ == '__main__':
    unittest.main()
