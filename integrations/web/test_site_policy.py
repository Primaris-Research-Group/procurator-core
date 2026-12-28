"""Nov 5: per-site routing (never / read-only / owner presses the final button / normal)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import site_policy
from broker import Broker
from test_broker import Provider, control
from test_tasks import CONTEXT


class PolicyTable(unittest.TestCase):
    def test_every_website_is_open_and_banks_until_he_opens_them(self):
        for host in ('www.linkedin.com', 'www.indeed.com', 'facebook.com', 'instagram.com', 'www.tiktok.com', 'www.amazon.com', 'www.ebay.com', 'www.delta.com', 'www.yelp.com', 'www.walmart.com', 'www.target.com',
                     'www.google.com', 'www.openevidence.com', 'www.mdcalc.com', 'chatgpt.com', 'claude.ai', 'www.cvs.com', 'notchase.com'):
            self.assertEqual(site_policy.policy(host)['mode'], 'browser', host); self.assertEqual(site_policy.policy(host, {}, '/search')['mode'], 'browser', host)
        for host in ('www.wellsfargo.com', 'secure.chase.com', 'paypal.com'): self.assertEqual(site_policy.policy(host)['mode'], 'never', host)
        self.assertIn('/sitepolicy', site_policy.policy('chase.com')['reason']); self.assertEqual((site_policy.DEFAULTS, site_policy.PATH_RULES), ({}, {}))

    def test_his_own_rules_and_the_banks(self):
        d, rules = site_policy.set_override({}, 'https://www.Amazon.com/dp/x', 'read_only')
        self.assertEqual((d, rules), ('amazon.com', {'amazon.com': 'read_only'})); self.assertEqual(site_policy.policy('smile.amazon.com', rules)['mode'], 'read_only')
        with self.assertRaises(ValueError): site_policy.set_override({}, 'amazon.com', 'yolo')
        with self.assertRaises(ValueError): site_policy.set_override({}, 'my bank', 'browser')
        self.assertEqual(site_policy.set_override(rules, 'amazon.com', 'default')[1], {})
        one = site_policy.set_override({}, 'chase.com', 'browser')[1]
        self.assertEqual([site_policy.policy(h, one)['mode'] for h in ('secure.chase.com', 'wellsfargo.com')], ['browser', 'never']); self.assertNotIn('chase.com', site_policy.closed(one))
        d, every = site_policy.set_override({'chase.com': 'never'}, 'banks', 'browser')
        self.assertEqual([site_policy.policy(h, every)['mode'] for h in ('secure.chase.com', 'wellsfargo.com', 'linkedin.com')], ['never', 'browser', 'browser'], 'his rule for one site comes before the one for all')
        self.assertEqual(site_policy.closed(every), ['chase.com']); self.assertEqual(site_policy.closed(site_policy.set_override(every, 'banks', 'default')[1]), list(site_policy.FINANCE))
        self.assertEqual(site_policy.view('www.wellsfargo.com', '', (), every)['view'], 'hide', 'an opened bank is still not shown in the Live view')


class BrokerRules(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.p = Provider(); self.b = Broker(Path(self.tmp.name) / 'b.sqlite3', self.p)

    def session_on(self, origin, page):
        s = self.b.call('open', {'request_id': 'site-open-' + origin[-8:], 'url': 'practice'})
        with self.b.db() as db:
            db.execute('UPDATE sessions SET origin=?,url=?,practice=0 WHERE id=?', (origin, page, s['id']))
        self.p.snap['url'] = page
        return s

    def test_never_sites_do_not_open(self):
        with patch('broker.url', return_value=('https://www.wellsfargo.com/', 'https://www.wellsfargo.com')):
            with self.assertRaisesRegex(ValueError, 'Not opened — wellsfargo.com'):
                self.b.call('open', {'request_id': 'wf-open-01', 'url': 'https://www.wellsfargo.com/'})
        self.assertEqual(self.p.created, 0)

    def test_read_only_allows_links_not_typing_or_buttons(self):
        self.b.call('webpolicy_set', {'domain': 'amazon.com', 'mode': 'read_only'}, True)
        s = self.session_on('https://www.amazon.com', 'https://www.amazon.com/s?k=desk')
        link = control('e5', 'link', 'Standing desk') | {'tag': 'a', 'href': 'https://www.amazon.com/dp/B0TEST', 'form_action': '', 'type': ''}
        self.p.snap['controls'] = [control('e1', 'text', 'Search Amazon'), control('e2', 'submit', 'Add to Cart'), link]
        for steps in ([{'kind': 'fill', 'ref': 'e1', 'value': 'desk'}], [{'kind': 'click', 'ref': 'e2'}]):
            with self.assertRaisesRegex(ValueError, 'read-only'):
                self.b.call('prepare', {'id': s['id'], 'request_id': 'readonly-' + steps[0]['ref'], 'steps': steps})
        with patch('broker.url', return_value=('https://www.amazon.com/dp/B0TEST', 'https://www.amazon.com')):
            self.assertTrue(self.b.call('prepare', {'id': s['id'], 'request_id': 'ro-link-1', 'steps': [{'kind': 'click', 'ref': 'e5'}]})['id'])

    def test_owner_final_sites_never_press_buy(self):
        self.b.call('webpolicy_set', {'domain': 'walmart.com', 'mode': 'owner_final'}, True)
        s = self.session_on('https://www.walmart.com', 'https://www.walmart.com/checkout')
        self.p.snap.update({'text': 'Review your order\nTotal $42.10\nVisa ending in 4242',
                            'controls': [control('e9', 'submit', 'Place order') | {'tag': 'button', 'name': '', 'id': '', 'form_action': ''}]})
        with self.assertRaisesRegex(ValueError, 'presses the final order button themselves'):
            self.b.call('prepare', {'id': s['id'], 'request_id': 'wm-buy-01', 'steps': [{'kind': 'click', 'ref': 'e9'}]})
        self.assertEqual(self.p.acts, 0)

    def test_owner_sets_rules_and_reads_them(self):
        with self.assertRaisesRegex(ValueError, 'Only the owner'):
            self.b.call('webpolicy_set', {'domain': 'amazon.com', 'mode': 'browser'})
        out = self.b.call('webpolicy_set', {'domain': 'amazon.com', 'mode': 'read_only'}, True)
        self.assertEqual((out['mode'], out['source']), ('read_only', 'owner'))
        self.assertEqual(self.b.call('webpolicy', {'domain': 'smile.amazon.com'})['mode'], 'read_only')
        self.assertIn('wellsfargo.com', self.b.call('webpolicy', {})['closed_banks'])
        with self.assertRaisesRegex(ValueError, 'Only the owner'): self.b.call('webpolicy_set', {'domain': 'banks', 'mode': 'browser'})
        self.assertEqual(self.b.lanes.opened(), {})
        self.assertEqual(self.b.call('webpolicy_set', {'domain': 'chase.com', 'mode': 'browser'}, True)['mode'], 'browser')
        self.assertEqual(self.b.lanes.opened(), {'opened_sites': ['chase.com']}, 'his computers are told with each job')
        self.assertEqual(self.b.call('webpolicy_set', {'domain': 'banks', 'mode': 'browser'}, True)['domain'], 'all banks and payment sites')
        self.assertEqual(self.b.call('webpolicy', {})['closed_banks'], []); self.assertFalse(self.b.never_url('https://www.paypal.com/'))

    def test_rules_set_before_the_update_stay(self):
        old = {'indeed.com': 'never', 'linkedin.com': 'read_only'}
        self.b.set_owner_json('site_policy', old)
        self.assertEqual(Broker(self.b.path, self.p).site_rules(), old)

    def test_the_switch_for_cookie_banners(self):
        session = self.b.call('open', {'request_id': 'site-open-cookies', 'url': 'practice'})
        with self.b.db() as db:
            db.execute("UPDATE sessions SET practice=0 WHERE id=?", (session['id'],)); session = dict(db.execute('SELECT * FROM sessions WHERE id=?', (session['id'],)).fetchone())
        self.assertNotIn('cookies', self.b.drive_options(session)); self.assertEqual(self.b.call('webpolicy', {})['cookie_banners'], 'accepted and closed')
        with self.assertRaisesRegex(ValueError, 'Only the owner'): self.b.call('webpolicy_set', {'domain': 'cookies', 'mode': 'never'})
        with self.assertRaisesRegex(ValueError, 'cookies never'): self.b.call('webpolicy_set', {'domain': 'cookies', 'mode': 'read_only'}, True)
        self.assertEqual(self.b.call('webpolicy_set', {'domain': 'cookies', 'mode': 'never'}, True)['meaning'], 'left as they are')
        self.assertEqual(self.b.drive_options(session)['cookies'], 'off'); self.assertEqual(self.b.site_rules(), {}, 'it is no website rule')
        self.assertEqual(self.b.call('webpolicy_set', {'domain': 'cookies', 'mode': 'default'}, True)['meaning'], 'accepted and closed on every page')
        self.assertNotIn('cookies', self.b.drive_options(session))


class PageTools(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.p = Provider(); self.b = Broker(Path(self.tmp.name) / 'b.sqlite3', self.p)
        self.s = self.b.call('open', {'request_id': 'shop-open-01', 'url': 'practice'})
        calls = self.calls = []
        real = self.p.run
        def run(s, op, **kw):
            if op == 'page_tool':
                calls.append(kw); return {'ok': True, 'result': '{"products":[{"title":"Mug"}]}', 'url': 'https://shop.example/'}
            return real(s, op, **kw)
        self.p.run = run

    def test_only_reading_tools_run(self):
        out = self.b.call('page_tool', {'id': self.s['id'], 'tool': 'search_catalog', 'arguments': {'query': 'mug'}})
        self.assertIn('Mug', out['result']); self.assertIn('untrusted', out['note'])
        self.assertEqual(self.calls, [{'tool': 'search_catalog', 'tool_args': {'query': 'mug'}}])
        for name in ('complete_checkout', 'add_to_cart', 'proceed_to_checkout', 'manage_orders', 'get_cart_and_pay', 'update_cart_lines'):
            with self.assertRaisesRegex(ValueError, 'Only reading tools'):
                self.b.call('page_tool', {'id': self.s['id'], 'tool': name})
        self.assertEqual(len(self.calls), 1)


if __name__ == '__main__':
    unittest.main()


class PathRuleTests(unittest.TestCase):
    """0.20.7 (W12): a rule may leave some pages of a site open. None is built in since 0.59.14; the mechanism stays."""
    def test_a_path_rule_opens_its_pages_only_and_never_a_closed_bank(self):
        rules, table = {'example.com': (('/maps', 'browser', 'maps'),), 'chase.com': (('/travel/', 'browser', 'x'),)}, {'example.com': ('never', 'closed here')}
        with patch.object(site_policy, 'PATH_RULES', rules), patch.object(site_policy, 'DEFAULTS', table):
            self.assertEqual([site_policy.policy('www.example.com', {}, p)['mode'] for p in ('/maps/place/x', '/search', '')], ['browser', 'never', 'never'])
            self.assertEqual(site_policy.policy('chase.com', {}, '/travel/')['mode'], 'never')
