"""0.51.5 (Nov 23, FirstUp behind the owner's Okta). A read-only task to read pay stubs stopped twice:
(1) the link "Pay Stubs/W-2" was refused as a payment button because of the word "Pay", and the assistant told the owner a
safety control wanted him to take over; (2) the link opens another website (the payroll provider), which the driver either
never saw (a new tab) or reported as a bare "Origin changed after action". Payroll nouns after "pay" are not payments; a
link to another website comes back as left_site with the address, and the assistant is told to open it itself."""
import tempfile
import unittest
from pathlib import Path
from broker import Broker
from task_policy import PAYMENT, READ_ONLY_REFUSE, research_decision
from test_broker import Provider, control


def link(label, href='https://www.onfirstup.com/x'):
    return control('e3', 'link', label) | {'tag': 'a', 'role': 'link', 'href': href, 'form_action': '', 'type': ''}


def spec():
    return {'mode': 'research', 'title': 'Read my pay stubs', 'goal': 'Read-only: open Pay Stubs/W-2 and read the latest pay stub.',
            'facts': [], 'fields': [], 'options': [], 'spend_limit_usd': None, 'fill_form': False}


def click(ctl):
    return {'url': 'https://www.onfirstup.com/', 'steps': [{'kind': 'click', 'control': ctl}], 'page_errors': [], 'detected_total': None}


class PayrollWordsTests(unittest.TestCase):
    def test_payroll_pages_are_reading_not_paying(self):
        for label in ('Pay Stubs/W-2', 'Pay Stubs', 'Pay stub', 'View pay statements', 'Pay history', 'Pay slips', 'Pay period details',
                      'Pay dates', 'Pay rate', 'Pay-stub archive'):
            self.assertFalse(PAYMENT.search(label), label)
            self.assertFalse(READ_ONLY_REFUSE.search(label), label)
            self.assertEqual(research_decision(spec(), click(link(label))), (True, None), label)

    def test_real_payment_buttons_are_still_refused_in_a_read_only_task(self):
        for label in ('Pay', 'Pay now', 'Pay bill', 'Pay $25.00', 'Pay with card', 'Pay balance', 'Make a payment', 'Pay in full'):
            self.assertEqual(research_decision(spec(), click(link(label)))[0], False, label)


class LeftSite(Provider):
    def run(self, s, operation, **kwargs):
        if operation == 'act':
            self.acts += 1
            return {'ok': False, 'kind': 'left_site', 'url': 'https://payroll.example-pay.com/stubs', 'host': 'payroll.example-pay.com',
                    'new_tab': True, 'steps_done': 1}
        return super().run(s, operation, **kwargs)


class LeftSiteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.provider = LeftSite()
        self.b = Broker(Path(self.tmp.name) / 'test.sqlite3', self.provider)
        self.s = self.b.call('open', {'request_id': 'practice-start', 'url': 'practice'})

    def tearDown(self): self.tmp.cleanup()

    def test_a_link_to_another_website_says_where_it_went_and_what_to_do(self):
        p = self.b.call('prepare', {'id': self.s['id'], 'request_id': 'entry-0001', 'steps': [{'kind': 'click', 'ref': 'e1'}]})
        self.b.call('review', {'id': p['id']}); r = self.b.plan(p['id'])
        out = self.b.call('execute', {'id': p['id'], 'hash': r['hash'][:16]}, True)
        self.assertEqual(out['status'], 'left_site')
        guide = out['left_site']
        self.assertEqual(guide['url'], 'https://payroll.example-pay.com/stubs'); self.assertTrue(guide['new_tab'])
        self.assertIn('web_browser_open url="https://payroll.example-pay.com/stubs"', guide['next'])
        self.assertIn('do NOT ask him to click', guide['next'])
        self.assertFalse(any('UNCONFIRMED' in m for m in self.provider.messages), 'not an unconfirmed press: no /webresolve hold')
        self.assertEqual(self.b.call('execute', {'id': p['id'], 'hash': r['hash'][:16]}, True)['status'], 'left_site')
        self.assertEqual(self.provider.acts, 1, 'never clicked twice')

    def test_a_link_to_another_website_is_followed_not_refused(self):
        # 0.53.3 (Nov 30, FirstUp's "Learning Center"): the click runs; only never-list sites, practice and project browsers refuse it.
        import socket
        from unittest.mock import patch
        dns = patch('broker.socket.getaddrinfo', return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 443))])
        dns.start(); self.addCleanup(dns.stop)
        with self.b.db() as db:
            db.execute("UPDATE sessions SET practice=0,origin='https://hospitalco.onfirstup.com' WHERE id=?", (self.s['id'],))
        lc = link('Learning Center', 'https://hospitalco.learning-lms.example.org/sso/launch')
        self.provider.snap['controls'].append(lc)
        p = self.b.call('prepare', {'id': self.s['id'], 'request_id': 'learning-center-1', 'steps': [{'kind': 'click', 'ref': 'e3'}]})
        self.assertEqual(p['status'], 'prepared'); self.assertEqual(p['plan']['steps'][0]['target_class']['class'], 'navigate')
        lc['href'] = "javascript:window.open('https://hospitalco.learning-lms.example.org/sso/launch')"
        p = self.b.call('prepare', {'id': self.s['id'], 'request_id': 'learning-center-2', 'steps': [{'kind': 'click', 'ref': 'e3'}]})
        self.assertEqual(p['status'], 'prepared')
        lc['href'] = 'https://www.chase.com/'
        with self.assertRaisesRegex(ValueError, 'never browses'):
            self.b.call('prepare', {'id': self.s['id'], 'request_id': 'never-site-1', 'steps': [{'kind': 'click', 'ref': 'e3'}]})
        with self.b.db() as db:
            db.execute("UPDATE sessions SET practice=1 WHERE id=?", (self.s['id'],))
        lc['href'] = 'https://hospitalco.learning-lms.example.org/sso/launch'
        with self.assertRaisesRegex(ValueError, 'leaves the approved task website'):
            self.b.call('prepare', {'id': self.s['id'], 'request_id': 'practice-away-1', 'steps': [{'kind': 'click', 'ref': 'e3'}]})
        self.assertEqual(self.provider.acts, 0)

    def test_on_a_home_machine_the_same_machine_is_named(self):
        s = {'provider_id': 'home:home', 'origin': 'https://www.onfirstup.com', 'site_domain': 'onfirstup.com'}
        g = self.b.left_site_guide(s, {'url': 'https://payroll.example-pay.com/stubs', 'host': 'payroll.example-pay.com', 'new_tab': True})
        self.assertIn('browser=pc', g['next']); self.assertIn('Okta', g['next']); self.assertIn('onfirstup.com', g['next'])
        g = self.b.left_site_guide({**s, 'provider_id': 'home:mac'}, {'url': 'https://x.example/', 'host': 'x.example'})
        self.assertIn('browser=mac', g['next'])


if __name__ == '__main__':
    unittest.main()
