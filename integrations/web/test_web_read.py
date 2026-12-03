"""0.49.1 web_read: address checks, the ladder (direct, PDF, archive), and a failure that names the next routes."""
import json
import unittest

import web_read as wr

RULE = '<html><head><title>Rule 1:20A-3 Arbitration</title><script>var a=1;</script></head><body><nav>Menu</nav><h1>Rule 1:20A-3</h1>' + \
       '<p>The party taking an appeal shall file a notice of appeal within twenty-one days after receipt of the determination.</p>' * 12 + '</body></html>'
SHELL = '<html><body><noscript>Sorry, you need to enable JavaScript to visit this website.</noscript><div id="app"></div></body></html>'


def web(pages, private=()):
    """A fake site map: url -> (status, content type or Location, bytes)."""
    seen = []

    def get(url):
        seen.append(url)
        if url not in pages:
            return 404, '', b''
        s, c, b = pages[url]
        return s, c, b.encode() if isinstance(b, str) else b

    def public(host):
        if host in private:
            raise wr.ReadError('%s does not resolve to a public website. Nothing was opened.' % host)
    return get, public, seen


def read(url, pages, **kw):
    get, public, seen = web(pages, kw.pop('private', ()))
    out = wr.read(url, get=get, public=public, pdf=kw.pop('pdf', lambda b: 'PDF TEXT ' * 80), **kw)
    return out, seen


class Addresses(unittest.TestCase):
    def test_only_named_public_http_sites(self):
        for bad in ('ftp://example.com/x', 'file:///etc/passwd', 'http://127.0.0.1/', 'http://10.0.0.5/admin', 'https://[::1]/', 'https://user:pw@example.com/',
                    'https://example.com:8443/', 'http://localhost/', 'https://broker.internal/x', 'javascript:alert(1)', ''):
            with self.assertRaises(wr.ReadError, msg=bad):
                wr.check_url(bad)
        self.assertEqual(wr.check_url('https://www.njcourts.gov/attorneys/rules')[1], 'www.njcourts.gov')

    def test_private_host_and_redirect_to_private_are_refused_on_every_route(self):
        with self.assertRaises(wr.ReadError):
            read('https://intranet.example.com/', {}, private=('intranet.example.com',))
        pages = {'https://a.example.com/': (302, 'http://169.254.169.254/latest/meta-data', '')}
        with self.assertRaises(wr.ReadError):
            read('https://a.example.com/', pages)
        pages = {'https://a.example.com/': (302, 'https://metadata.example.net/', '')}
        with self.assertRaises(wr.ReadError):
            read('https://a.example.com/', pages, private=('metadata.example.net',))


class Ladder(unittest.TestCase):
    def test_direct_read_strips_scripts_and_follows_redirects(self):
        out, seen = read('http://courtrules.example.com/r', {'http://courtrules.example.com/r': (301, 'https://courtrules.example.com/r', ''),
                                                             'https://courtrules.example.com/r': (200, 'text/html; charset=utf-8', RULE)})
        self.assertTrue(out['ok'])
        self.assertEqual((out['via'], out['title'], out['final_url']), ('direct', 'Rule 1:20A-3 Arbitration', 'https://courtrules.example.com/r'))
        self.assertIn('twenty-one days', out['text'])
        self.assertNotIn('var a=1', out['text'])
        self.assertEqual(len(seen), 2)

    def test_find_returns_passages_and_paging_works(self):
        long = '<html><body>' + '<p>filler text here.</p>' * 900 + '<p>The appeal period is twenty-one days.</p></body></html>'
        pages = {'https://x.example.com/': (200, 'text/html', long)}
        out, _ = read('https://x.example.com/', pages, find='twenty-one')
        self.assertEqual(len(out['passages']), 1)
        self.assertIn('twenty-one days', out['passages'][0])
        self.assertNotIn('text', out)
        first, _ = read('https://x.example.com/', pages)
        self.assertEqual(first['next_offset'], wr.PAGE)
        second, _ = read('https://x.example.com/', pages, offset=first['next_offset'])
        self.assertNotEqual(first['text'][:50] + 'x', second['text'][:50])
        none, _ = read('https://x.example.com/', pages, find='zebra')
        self.assertIn('passages_note', none)

    def test_pdf_text(self):
        out, _ = read('https://x.example.com/form.pdf', {'https://x.example.com/form.pdf': (200, 'application/pdf', b'%PDF-1.4 ...')})
        self.assertEqual(out['via'], 'pdf')
        self.assertIn('PDF TEXT', out['text'])
        scan, _ = read('https://x.example.com/form.pdf', {'https://x.example.com/form.pdf': (200, 'application/pdf', b'%PDF-1.4 ...')}, pdf=lambda b: '', archive=False)
        self.assertFalse(scan['ok'])
        self.assertIn('no text layer', scan['tried'][0]['result'])

    def test_javascript_shell_falls_back_to_the_archive_copy_with_its_date(self):
        url = 'https://www.njcourts.example.gov/node/872091'
        api = 'https://archive.org/wayback/available?url=' + wr.urllib.parse.quote(url, safe='')
        snap = 'https://web.archive.org/web/20260914101500id_/' + url
        out, seen = read(url, {url: (200, 'text/html', SHELL), api: (200, 'application/json', json.dumps({'archived_snapshots': {'closest': {
            'available': True, 'timestamp': '20260914101500', 'url': 'http://web.archive.org/web/20260914101500/' + url}}})), snap: (200, 'text/html', RULE)})
        self.assertTrue(out['ok'])
        self.assertEqual((out['via'], out['as_of']), ('archive', '2026-09-14'))
        self.assertEqual([t['route'] for t in out['tried']], ['direct', 'archive'])
        self.assertIn('JavaScript', out['tried'][0]['result'])
        self.assertEqual(seen, [url, api, snap])

    def test_blocked_and_unarchived_page_returns_the_next_routes_not_an_error(self):
        url = 'https://blocked.example.com/page'
        out, _ = read(url, {url: (403, '', '')})
        self.assertFalse(out['ok'])
        self.assertEqual([t['route'] for t in out['tried']], ['direct', 'archive'])
        self.assertIn('HTTP 403', out['tried'][0]['result'])
        self.assertEqual(len(out['next']), 3)
        self.assertIn('not a reason to stop', out['note'])

    def test_too_many_redirects_and_non_page_files(self):
        loop = {'https://l.example.com/%d' % i: (302, 'https://l.example.com/%d' % (i + 1), '') for i in range(9)}
        out, _ = read('https://l.example.com/0', loop, archive=False)
        self.assertIn('redirects more than', out['tried'][0]['result'])
        z, _ = read('https://x.example.com/a.zip', {'https://x.example.com/a.zip': (200, 'application/zip', b'PK...')}, archive=False)
        self.assertIn('application/zip', z['tried'][0]['result'])


if __name__ == '__main__':
    unittest.main()
