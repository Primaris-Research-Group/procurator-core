"""0.59.0 (Apple track C, C4): Dashboard › Machines › the Mac › Apple, with the reference Companion on a real socket.

What they hold: a switch turned off on the dashboard stops the job before it is issued (the Mac sees nothing); turning
Messages on, pairing and unpairing need a passkey while turning off never does; the pairing key is shown once, in the answer
to the owner's request, and is never on the page, in the GET answer or in what the model can read; Check says in words what is
missing at the Mac; the page lists the Mac and its switches."""
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'companion'), str(HERE.parent / 'browser-worker')]

import browser_worker as worker
import companion as cp
import dashboard
import dashboard_apple as DAP
from reference import FakeMac, ReferenceCompanion


class Lane:
    def __init__(self, sock):
        self.sock, self.jobs = sock, []
    def submit(self, machine, op, payload, timeout=70, grace=20):
        self.jobs.append(op)
        return worker.companion_forward(payload['envelope'], path=self.sock), 'ok'
    def machines(self):
        return [{'name': 'mac', 'online': True}, {'name': 'home', 'online': True}]
    def machine_order(self):
        return ['mac', 'home']
    def paused(self):
        return []


class FakeBroker:
    def __init__(self, d, lane):
        self.path, self.lanes = str(d / 'web.sqlite3'), lane
        os.environ['PROCURATOR_SECRETS'] = str(d / 'secrets')
    def companions(self):
        if not getattr(self, '_c', None):
            self._c = cp.Companions(lanes=self.lanes, secrets_dir=Path(os.environ['PROCURATOR_SECRETS']), state_dir=Path(self.path).parent)
        return self._c


class Views(DAP.AppleViews):
    def __init__(self, broker, passkey=True):
        self.broker, self.passkey = broker, passkey
    def need_passkey(self, sid):
        if not self.passkey:
            raise PermissionError('This needs a passkey sign-in.')
    def vault_can_act(self, sid):
        return self.passkey
    def browser_machines(self):
        return [{'name': m['name'], 'noun': 'Mac' if m['name'] == 'mac' else 'PC'} for m in self.broker.lanes.machines()]


class Apple(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); d = Path(self.tmp.name)
        self.sock = str(d / 'c.sock'); os.environ['PROCURATOR_COMPANION_SOCKET'] = self.sock
        self.mac = FakeMac()
        self.lane = Lane(self.sock)
        self.b = FakeBroker(d, self.lane)
        self.v = Views(self.b)
        self.stop = threading.Event()

    def tearDown(self):
        self.stop.set()
        for k in ('PROCURATOR_COMPANION_SOCKET', 'PROCURATOR_SECRETS'):
            os.environ.pop(k, None)
        self.tmp.cleanup()

    def start(self, key):
        ready = threading.Event()
        threading.Thread(target=ReferenceCompanion(bytes.fromhex(key), 'mac', self.mac).serve, args=(self.sock, ready, self.stop), daemon=True).start()
        ready.wait(5)

    def pair(self):
        msg = self.v.apple_api('POST', ['companion', 'pair'], {'machine': 'mac'}, 's')['message']
        key = [w for w in msg.split() if len(w) == 64][0]
        return msg, key

    def test_the_class_is_on_the_dashboard(self):
        self.assertTrue(issubclass(dashboard.Dashboard, DAP.AppleViews))

    def test_pairing_shows_the_key_once_and_needs_a_passkey(self):
        with self.assertRaises(PermissionError):
            Views(self.b, passkey=False).apple_api('POST', ['companion', 'pair'], {'machine': 'mac'}, 's')
        msg, key = self.pair()
        self.assertIn('shown once', msg)
        self.assertEqual(self.b.companions().key('mac').hex(), key)
        got = self.v.apple_api('GET', ['companion'], {}, 's')
        self.assertNotIn(key, str(got))
        self.assertTrue(got['macs'][0]['paired'])
        page = ''.join(self.v.apple_cards('s'))
        self.assertNotIn(key, page)
        self.assertIn('Pair again', page)
        _, key2 = self.pair()
        self.assertNotEqual(key, key2)          # a new key; the old one no longer works

    def test_a_switch_turned_off_here_stops_the_job_before_it_is_issued(self):
        _, key = self.pair(); self.start(key)
        self.v.apple_api('POST', ['companion', 'switch'], {'machine': 'mac', 'app': 'notes', 'on': False}, 's')
        with self.assertRaises(cp.CompanionError) as e:
            self.b.companions().call('mac', 'notes.search', {'query': 'rent'})
        self.assertEqual(e.exception.kind, 'app_off')
        self.assertEqual(self.lane.jobs, [])

    def test_messages_on_needs_a_passkey_and_off_never_does(self):
        nopk = Views(self.b, passkey=False)
        with self.assertRaises(PermissionError):
            nopk.apple_api('POST', ['companion', 'switch'], {'machine': 'mac', 'app': 'messages_send', 'on': True}, 's')
        self.assertFalse(self.b.companions().switches('mac')['messages_send'])
        self.v.apple_api('POST', ['companion', 'switch'], {'machine': 'mac', 'app': 'messages_send', 'on': True}, 's')
        r = nopk.apple_api('POST', ['companion', 'switch'], {'machine': 'mac', 'app': 'messages_send', 'on': False}, 's')
        self.assertIn('off', r['message'])
        self.assertFalse(self.b.companions().switches('mac')['messages_send'])
        nopk.apple_api('POST', ['companion', 'switch'], {'machine': 'mac', 'app': 'reminders', 'on': True}, 's')
        with self.assertRaises(ValueError):
            self.v.apple_api('POST', ['companion', 'switch'], {'machine': 'mac', 'app': 'files', 'on': True}, 's')
        with self.assertRaises(ValueError):
            self.v.apple_api('POST', ['companion', 'switch'], {'machine': '../x', 'app': 'notes', 'on': True}, 's')

    def test_check_says_what_is_missing_in_words(self):
        self.assertIn('not paired', self.v.apple_api('POST', ['companion', 'check'], {'machine': 'mac'}, 's')['message'])
        _, key = self.pair()
        self.assertIn('No answer', self.v.apple_api('POST', ['companion', 'check'], {'machine': 'mac'}, 's')['message'])
        self.start(key)
        self.assertIn('Everything switched on here is allowed', self.v.apple_api('POST', ['companion', 'check'], {'machine': 'mac'}, 's')['message'])
        self.mac.grants['automation_notes'] = False
        self.mac.apps['calendar'] = False
        msg = self.v.apple_api('POST', ['companion', 'check'], {'machine': 'mac'}, 's')['message']
        self.assertIn('Automation › Notes', msg)
        self.assertIn('Switched off at the Mac (they stay off): Calendar', msg)
        self.assertNotIn(key, msg)

    def test_a_companion_holding_an_old_key_is_named(self):
        _, old = self.pair(); self.start(old)
        self.pair()
        self.assertIn('different key', self.v.apple_api('POST', ['companion', 'check'], {'machine': 'mac'}, 's')['message'])

    def test_unpair_needs_a_passkey(self):
        self.pair()
        with self.assertRaises(PermissionError):
            Views(self.b, passkey=False).apple_api('POST', ['companion', 'unpair'], {'machine': 'mac'}, 's')
        self.v.apple_api('POST', ['companion', 'unpair'], {'machine': 'mac'}, 's')
        self.assertIsNone(self.b.companions().key('mac'))

    def test_the_page_lists_the_mac_and_its_switches(self):
        cards = self.v.apple_cards('s')
        self.assertEqual(len(cards), 1)                       # the Mac, not the PC
        page = cards[0]
        self.assertIn('Apple apps · mac', page)
        for name in ('Reminders', 'Notes', 'Calendar', 'Contacts', 'Messages: read', 'Messages: send'):
            self.assertIn(name, page)
        self.assertIn('not paired', page)
        self.assertIn('data-post="/companion/pair"', page)
        self.assertIn('Pairing needs a passkey', ''.join(Views(self.b, passkey=False).apple_cards('s')))


if __name__ == '__main__':
    unittest.main()
