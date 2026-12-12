"""The landing page's recorded runs (landing/clips.json) and the Google Analytics tag (landing/analytics.json)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'docs' / 'site'))
import build  # noqa: E402


class SiteLandingTest(unittest.TestCase):
    def setUp(self):
        self.b = build.Build.__new__(build.Build)   # no inventory needed for these checks
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / 'landing').mkdir()
        self.site = mock.patch.object(build, 'SITE', self.tmp)
        self.site.start()

    def tearDown(self):
        self.site.stop()

    def write(self, name, data):
        p = self.tmp / 'landing' / name
        p.write_text(data if isinstance(data, str) else json.dumps(data))
        return p

    def test_committed_clips_are_valid_and_their_files_exist(self):
        self.site.stop()
        try:
            clips = self.b.clips()
        finally:
            self.site.start()
        self.assertGreaterEqual(len(clips), 1)
        for c in clips:
            self.assertTrue((ROOT / 'docs' / 'site' / 'landing' / c['file']).exists())
            self.assertIn('Recorded', c['caption'])

    def test_no_clips_file_means_no_section(self):
        self.assertEqual(self.b.clips(), [])

    def test_clip_needs_a_caption_and_a_safe_file_name(self):
        (self.tmp / 'landing' / 'a.mp4').write_bytes(b'')
        self.write('clips.json', [{'id': 'a', 'file': 'a.mp4', 'title': 'A', 'caption': ''}])
        with self.assertRaises(SystemExit):
            self.b.clips()
        self.write('clips.json', [{'id': 'a', 'file': '../a.mp4', 'title': 'A', 'caption': 'Recorded'}])
        with self.assertRaises(SystemExit):
            self.b.clips()
        self.write('clips.json', [{'id': 'a', 'file': 'missing.mp4', 'title': 'A', 'caption': 'Recorded'}])
        with self.assertRaises(SystemExit):
            self.b.clips()

    def test_featured_clip_spans_the_row(self):
        html = build.CLIP_HTML.format(id='a', file='a.mp4', title='A', caption='Recorded', poster='', span='; grid-column: 1 / -1')
        self.assertIn('grid-column: 1 / -1', html)
        self.assertNotIn('{', build.CLIP_HTML.format(id='a', file='a.mp4', title='A', caption='Recorded', poster='', span=''))

    def test_analytics_id_is_optional_and_checked(self):
        self.assertEqual(self.b.analytics_id(), '')
        self.write('analytics.json', {'ga4': 'G-ABC123XYZ'})
        self.assertEqual(self.b.analytics_id(), 'G-ABC123XYZ')
        self.write('analytics.json', {'ga4': 'UA-1234-5'})
        with self.assertRaises(SystemExit):
            self.b.analytics_id()

    def test_tag_has_ads_off_and_consent_denied_in_the_eea(self):
        t = build.GA_TAG
        self.assertIn("allow_google_signals:false", t)
        self.assertIn("ad_storage:'denied'", t)
        self.assertIn("analytics_storage:'denied',region:['AT'", t)
        for cc in ('DE', 'FR', 'GB', 'CH', 'NO'):
            self.assertIn("'%s'" % cc, t)

    def test_tag_goes_on_every_page_once(self):
        self.write('analytics.json', {'ga4': 'G-ABC123XYZ'})
        built = self.tmp / 'out'
        (built / 'docs').mkdir(parents=True)
        for f in (built / 'index.html', built / 'docs' / 'index.html'):
            f.write_text('<html><head><title>x</title></head><body></body></html>')
        self.b.analytics(built)
        self.b.analytics(built)
        for f in (built / 'index.html', built / 'docs' / 'index.html'):
            self.assertEqual(f.read_text().count('googletagmanager.com/gtag/js?id=G-ABC123XYZ'), 1)

    def test_output_check_allows_only_the_analytics_loader(self):
        self.write('analytics.json', {'ga4': 'G-ABC123XYZ'})
        built = self.tmp / 'out'
        built.mkdir()
        page = built / 'index.html'
        page.write_text('<html><head></head><body></body></html>')
        self.b.analytics(built)
        self.b.check_output(built, None)   # passes
        page.write_text(page.read_text() + '<script src="https://cdn.example.net/x.js"></script>')
        with self.assertRaises(SystemExit):
            self.b.check_output(built, None)


if __name__ == '__main__':
    unittest.main()
