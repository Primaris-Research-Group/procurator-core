"""Dashboard Searches page (web 0.50.2): Google's suggestions served as returned in their own framed page, plain source links,
escaped answer, passkey for delete, and the frame policy (no script, no form, framed only by the dashboard)."""
import unittest

import dashboard_searches as DS

SUGG = '<style>.c{color:#333}</style><a class="c" href="https://www.google.com/search?q=x">x</a>'


class FakeBroker:
    def __init__(self):
        self.calls = []
        self.card = {'card': 'g#3', 'id': 3, 'when': '2026-11-23 08:00', 'query': 'council <b>transit</b>', 'answer': 'Approved <script>x</script> Nov 18.',
                     'sources': [{'url': 'https://news.example.org/a?b=1&c=2', 'title': 'News "A"'}], 'suggestions': SUGG, 'queries': ['q'],
                     'searched': True, 'task': 'T-4', 'model': 'gemini-3.6-flash', 'searches': 1, 'cost_usd': 0.004, 'opened': [],
                     'expires': '2026-12-23'}

    def call(self, action, args, privileged=False):
        self.calls.append((action, args, privileged))
        assert privileged, action
        if action == 'gsearch_card':
            if args['card'] in (3, 'g#3'):
                return self.card
            raise ValueError('not kept')
        if action == 'gsearch_cards':
            return {'cards': [{'card': 'g#3', 'id': 3, 'when': '2026-11-23 08:00', 'query': 'council <b>transit</b>', 'searched': True, 'task': 'T-4', 'searches': 1}]}
        if action == 'gsearch_status':
            return {'available': True, 'key_set': True, 'model': 'gemini-3.6-flash', 'card_days': 30, 'searches_month': 1, 'month_cap': 4000,
                    'free_month': 5000, 'spent_24h_usd': 0.004, 'daily_usd': 1.0, 'calls': 1, 'searches': 1, 'cost_usd': 0.004, 'finder': True,
                    'finder_pages': 3}
        if action == 'gsearch_forget':
            return {'forgotten': args['card']}
        raise AssertionError(action)


class View(DS.SearchViews):
    def __init__(self):
        self.broker = FakeBroker()
        self.passkey_checked = False

    def need_passkey(self, sid):
        self.passkey_checked = True


class Tests(unittest.TestCase):
    def test_card_page(self):
        v = View()
        body, tab = v.page_searches('/searches/3', {}, 'sid')
        self.assertEqual(tab, 'searches')
        self.assertIn('&lt;script&gt;', body)                               # the answer is text, never markup
        self.assertNotIn('<script>x', body)
        self.assertIn('href="https://news.example.org/a?b=1&amp;c=2" target="_blank" rel="noopener noreferrer"', body)
        self.assertIn('src="/assistant/dashboard/searches/3/suggestions" sandbox="allow-popups allow-popups-to-escape-sandbox"', body)
        self.assertNotIn('allow-scripts', body)
        self.assertNotIn('allow-same-origin', body)
        self.assertIn('From Google Search', body)
        self.assertNotIn(SUGG, body)                                        # suggestions only in their own frame

    def test_frame_serves_suggestions_untouched(self):
        v = View()
        code, html = v.searches_frame('/searches/3/suggestions')
        self.assertEqual(code, 200)
        self.assertIn(SUGG, html)
        self.assertIn('<base target="_blank">', html)
        self.assertEqual(v.searches_frame('/searches/9/suggestions')[0], 404)
        self.assertIsNone(v.searches_frame('/searches/3'))
        for part in ("default-src 'none'", "frame-ancestors 'self'", "form-action 'none'"):
            self.assertIn(part, DS.FRAME_CSP)
        self.assertNotIn('script-src', DS.FRAME_CSP)

    def test_home_and_usage(self):
        v = View()
        body, _ = v.page_searches('/searches', {}, 'sid')
        self.assertIn('council &lt;b&gt;transit&lt;/b&gt;', body)
        self.assertIn('/gsearch finder on|off', body)
        self.assertIn('Google Search (30 days)', v.searches_usage_card())

    def test_forget_needs_passkey(self):
        v = View()
        r = v.searches_api('POST', ['searches', 'forget'], {'card': 'g#3'}, 'sid')
        self.assertTrue(v.passkey_checked)
        self.assertIn('g#3', r['message'])
        self.assertIsNone(v.searches_api('GET', ['searches', 'forget'], {}, 'sid'))
        self.assertIsNone(v.searches_api('POST', ['memory', 'forget'], {}, 'sid'))

    def test_menu(self):
        import dashboard
        self.assertIn(('searches', 'Searches'), dashboard.TABS)
        self.assertIn('searches', dict(dashboard.MENU_GROUPS)['Records'])


if __name__ == '__main__':
    unittest.main()
