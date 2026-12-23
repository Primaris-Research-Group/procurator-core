"""0.57.4 (plan Track E): Twilio connect, numbers, buy (price re-checked), wiring (only to a live, signed webhook), voicemail
forwarding codes, the root applier's phone steps and the Phone page."""
import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

import phone_setup as PS
import setup_core

SID, TOKEN = 'AC' + 'a' * 32, 'b' * 32
PN1, PN2 = 'PN' + '1' * 32, 'PN' + '2' * 32


class FakeTwilio:
    """Answers the few Twilio endpoints the setup uses; records every request (method, url, form)."""
    def __init__(self, trial=False, price='1.15'):
        self.calls, self.trial, self.price = [], trial, price
        self.numbers = {PN1: {'sid': PN1, 'phone_number': '+16145550101', 'capabilities': {'voice': True}, 'voice_url': 'https://demo.twilio.com/welcome/voice/'}}
        self.fail_auth = False

    def __call__(self, req, timeout=25):
        url, data = req.full_url, req.data.decode() if req.data else None
        self.calls.append((req.get_method(), url, data, req.get_header('Authorization')))
        if self.fail_auth:
            raise urllib.error.HTTPError(url, 401, 'no', {}, io.BytesIO(b'{"message":"Authenticate"}'))
        import urllib.parse as up
        form = dict(up.parse_qsl(data, keep_blank_values=True)) if data else {}
        if url.endswith('/Accounts/%s.json' % SID):
            body = {'friendly_name': 'Pat', 'type': 'Trial' if self.trial else 'Full', 'status': 'active'}
        elif 'IncomingPhoneNumbers.json?' in url:
            body = {'incoming_phone_numbers': list(self.numbers.values())}
        elif url.endswith('/IncomingPhoneNumbers.json'):
            self.numbers[PN2] = {'sid': PN2, 'phone_number': form['PhoneNumber'], 'capabilities': {'voice': True}}
            body = self.numbers[PN2]
        elif '/IncomingPhoneNumbers/' in url:
            pn = url.rsplit('/', 1)[1][:-5]
            if form:
                self.numbers[pn].update(voice_url=form['VoiceUrl'], status_callback=form['StatusCallback'])
            body = self.numbers[pn]
        elif 'AvailablePhoneNumbers' in url:
            body = {'available_phone_numbers': [{'phone_number': '+16145550199', 'locality': 'Columbus', 'region': 'OH'}, {'phone_number': 'junk'}]}
        elif url == PS.PRICING:
            body = {'phone_number_prices': [{'number_type': 'toll free', 'current_price': '2.15'}, {'number_type': 'local', 'current_price': self.price}]}
        else:
            raise AssertionError(url)
        return io.BytesIO(json.dumps(body).encode())


class Steps(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        self.state = Path(self.t.name) / 'voice'
        self.tw = FakeTwilio()

    def test_connect_saves_privately_and_returns_no_token(self):
        r = PS.connect(SID, TOKEN, state=self.state, opener=self.tw)
        self.assertNotIn(TOKEN, json.dumps(r))
        self.assertFalse(r['trial']); self.assertEqual(r['numbers'][0]['number'], '+16145550101')
        f = self.state / 'twilio.json'
        self.assertEqual(f.stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(f.read_text())['auth_token'], TOKEN)
        self.assertTrue(all(c[3].startswith('Basic ') for c in self.tw.calls))
        st = PS.status(self.state)
        self.assertNotIn(TOKEN, json.dumps(st)); self.assertNotIn(SID, json.dumps(st))

    def test_trial_and_refusals(self):
        self.tw.trial = True
        self.assertTrue(PS.connect(SID, TOKEN, state=self.state, opener=self.tw)['trial'])
        with self.assertRaisesRegex(PS.PhoneError, 'AC'):
            PS.connect('AC123', TOKEN, state=self.state, opener=self.tw)
        self.tw.fail_auth = True
        with self.assertRaisesRegex(PS.PhoneError, 'did not accept'):
            PS.connect(SID, TOKEN, state=self.state, opener=self.tw)

    def test_search_price_and_buy_rechecks_the_price(self):
        PS.connect(SID, TOKEN, state=self.state, opener=self.tw)
        r = PS.numbers('614', state=self.state, opener=self.tw)
        self.assertEqual(r['available'], [{'number': '+16145550199', 'place': 'Columbus, OH'}])
        self.assertEqual(r['monthly_usd'], 1.15)
        self.tw.price = '1.50'
        with self.assertRaisesRegex(PS.PhoneError, 'not what you approved'):
            PS.buy('+16145550199', 1.15, state=self.state, opener=self.tw)
        self.assertFalse(any(c[0] == 'POST' for c in self.tw.calls))
        self.assertEqual(PS.buy('+16145550199', 1.50, state=self.state, opener=self.tw)['sid'], PN2)

    def test_wire_only_to_a_live_signed_webhook(self):
        PS.connect(SID, TOKEN, state=self.state, opener=self.tw)
        base = 'https://203-0-113-10.sslip.io'
        with self.assertRaisesRegex(PS.PhoneError, 'not answering'):
            PS.wire('+16145550101', base, state=self.state, opener=self.tw, probe=lambda url: 502)
        self.assertNotIn('voice_url', [k for c in self.tw.calls if c[0] == 'POST' for k in (c[2] or '')])
        with self.assertRaisesRegex(PS.PhoneError, 'set up for'):
            PS.wire('+16145550101', base, state=self.state, opener=self.tw, probe=lambda url: 401, gateway_line='+19995550000')
        with self.assertRaisesRegex(PS.PhoneError, 'not on your Twilio account'):
            PS.wire('+16145550188', base, state=self.state, opener=self.tw, probe=lambda url: 401)
        r = PS.wire('+16145550101', base, state=self.state, opener=self.tw, probe=lambda url: 401)
        self.assertEqual(r['webhook'], base + '/assistant/voice/webhook')
        self.assertEqual(self.tw.numbers[PN1]['status_callback'], base + '/assistant/voice/webhook?type=status')
        backup = json.loads((self.state / ('voice-routing-before-%s.json' % PN1)).read_text())
        self.assertEqual(backup['voice_url'], 'https://demo.twilio.com/welcome/voice/')
        self.assertEqual(PS.saved(self.state)['from_number'], '+16145550101')
        # reconnecting the same account keeps the chosen line
        self.assertEqual(PS.connect(SID, TOKEN, state=self.state, opener=self.tw)['line'], '+16145550101')

    def test_forwarding_codes(self):
        v = PS.forwarding('verizon', '+15550100100')
        self.assertEqual(v['on'], ['*715550100100']); self.assertEqual(v['off'], ['*73'])
        t = PS.forwarding('tmobile', '+15550100100')
        self.assertEqual(t['on'][0], '**61*15550100100#'); self.assertEqual(t['off'], ['##004#'])
        o = PS.forwarding('nope', '+15550100100')
        self.assertEqual(o['carrier'], 'other'); self.assertIn('(555) 010-0100', o['note'])
        for c in PS.CARRIERS.values():
            self.assertTrue(c['source'].startswith('https://')); self.assertRegex(c['checked'], r'2026-\d\d-\d\d')


class Applier(unittest.TestCase):
    def test_phone_steps_run_as_root_and_write_the_line(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            env = root / 'instance.env'; env.write_text('DOMAIN=203-0-113-10.sslip.io\nPROCURATOR_PUBLIC_BASE=https://203-0-113-10.sslip.io\n')
            (root / 'opt' / 'state').mkdir(parents=True)
            tw = FakeTwilio()
            box = mock.Mock(root=root / 'opt')
            with mock.patch.object(setup_core, 'STATE_VOICE', root / 'voice'), mock.patch.object(setup_core, 'INSTANCE_ENV', env):
                setup_core.phone_step({'action': 'phone_connect', 'sid': SID, 'token': TOKEN}, box, opener=tw)
                out = setup_core.phone_step({'action': 'phone_wire', 'number': '+16145550101'}, box, opener=tw, probe=lambda u: 401)
                self.assertEqual(out['number'], '+16145550101')
                self.assertIn('PROCURATOR_VOICE_LINE=+16145550101', env.read_text())
                with self.assertRaises(setup_core.SetupError):
                    setup_core.phone_step({'action': 'phone_buy', 'number': 'nope', 'monthly_usd': 1}, box, opener=tw)
            self.assertEqual(env.stat().st_mode & 0o777, 0o600)


class Page(unittest.TestCase):
    def setUp(self):
        import test_dashboard as td
        self.td = td.Tests('test_login_link_is_single_use_and_sessions_are_capped')
        self.td.setUp(); self.addCleanup(self.td.doCleanups); self.td.login()

    def test_page_without_a_passkey_session_shows_and_refuses(self):
        with tempfile.TemporaryDirectory() as t:
            v = Path(t) / 'voice'; v.mkdir()
            (v / 'twilio.json').write_text(json.dumps({'account_sid': SID, 'auth_token': TOKEN, 'from_number': '+15550100100'}))
            with mock.patch.object(PS, 'STATE_VOICE', v), mock.patch.dict(os.environ, {'PROCURATOR_VOICE_HTTP_STATE': t}):
                st, page = self.td.req('/phone')
                self.assertEqual(st, 200)
                self.assertNotIn(TOKEN, page); self.assertNotIn(SID, page)
                for text in ('Your Twilio account', '(555) 010-0100', '*715550100100', '**61*15550100100#', 'Live Voicemail', 'Voicemail answering is off'):
                    self.assertTrue(text in page, text)
                st, j = self.td.req('/api/phone/connect', {'sid': SID, 'token': TOKEN})
                self.assertEqual(st, 400); self.assertIn('passkey', j['error'].lower())
                st, j = self.td.req('/api/phone')
                self.assertEqual(j['line'], '+15550100100'); self.assertNotIn(TOKEN, json.dumps(j))


if __name__ == '__main__':
    unittest.main()
