"""Dashboard, Accounts: the iCloud card. Over the dashboard's own HTTP server, on a real Broker; the computers are stand-ins."""
import html
import json
import unittest
from unittest import mock

import page_i18n
import test_dashboard as TD
from icloud_assets import MacCompanion
from icloud_assets.windows import pairing_code
from icloud_connector import PAIR, PARTS, SAY

SCOPE = {'notes': ['f' * 32], 'write': True, 'epoch': 5}


class Card(unittest.TestCase):
    req, login = TD.Tests.req, TD.Tests.login

    def setUp(self):
        TD.Tests.setUp(self)
        self.login()
        self.s, self.key = self.b.icloud(), False
        self.bind = {'pc': 'mac', 'user': 'a' * 32, 'account': 'b' * 32, 'epoch': 5, 'model': self.dash.model_info()['primary']}
        rows = [{'name': 'mac', 'online': True, 'vitals': {'os': 'macOS 15'}}, {'name': 'pc', 'online': True}]
        owner = lambda d, sid: {'principal': 'owner', 'method': 'passkey' if self.key else 'telegram_link', 'cred_id': 'c'}
        for p in (mock.patch.object(self.b.lanes, 'machines', lambda: rows), mock.patch.object(self.b.lanes, 'machine', lambda n: next((r for r in rows if r['name'] == n), None)),
                  mock.patch.object(type(self.dash), 'owner_of', owner), mock.patch.object(self.dash.passkeys, 'credential_active', lambda c: self.key),
                  mock.patch.object(MacCompanion, '_call', lambda me, machine, op, **k: {'cap': 'icloud-notes.v1', 'bind': dict(self.bind), 'scope': dict(SCOPE), 'enabled': True})):
            p.start(); self.addCleanup(p.stop)

    def post(self, what, **body):
        return self.req('/api/v1/icloud/' + what, body, 'POST')

    def pair(self, code=None):
        return self.post('pair', part='notes', machine='mac', code=code or pairing_code(self.bind, SCOPE))

    def test_off_on_a_new_server_and_a_link_session_cannot_switch_on_or_pair(self):
        self.assertEqual(set(self.req('/api/v1/icloud')[1]['on'].values()), {False})
        self.assertIn('Sign in with your passkey to switch something on', self.dash.icloud_card('s'))
        for r in (self.post('switch', part='notes', on=True), self.pair()):
            self.assertGreaterEqual(r[0], 400)
            self.assertIn('passkey', json.dumps(r[1]))
        self.assertEqual((self.s.on('notes'), self.s.state()['computers']), (False, []))

    def test_switch_on_pair_and_take_it_away_again(self):
        self.key = True
        self.assertEqual(self.post('switch', part='notes', on=True)[0], 200)
        self.assertIn('Code shown on that computer', self.dash.icloud_card('s'))
        self.assertIn(PAIR['code'][0], json.dumps(self.pair('0000-0000-0000-0000')[1]))
        self.assertEqual(self.s.state()['computers'], [])
        self.assertEqual(self.pair()[1]['message'], 'Paired.')
        card = self.dash.icloud_card('s')
        self.assertIn('may write after you approve', card)
        page = self.req('/accounts')
        self.assertEqual(page[0], 200)
        for words in ('id="icloud"', 'may write after you approve', 'Add an account'):
            self.assertIn(words, page[1])
        self.key = False                                     # taking access away needs no passkey
        self.assertEqual(self.post('unpair', part='notes', machine='mac')[1]['status'], 'revoked')
        self.assertEqual(self.post('switch', part='notes', on=False)[0], 200)
        self.assertEqual((self.s.on('notes'), self.s.state()['computers']), (False, []))

    def test_another_model_is_named_and_not_paired(self):
        self.key, self.bind = True, {**self.bind, 'model': 'vendor/other'}
        r = self.pair()[1]
        self.assertIn(PAIR['model'][0] + self.dash.model_info()['primary'], json.dumps(r))
        self.assertEqual(self.s.state()['computers'], [])

    def test_only_known_parts_computers_and_words(self):
        self.key = True
        for what, body in (('switch', {'part': 'mail', 'on': True}), ('switch', {'part': 'notes', 'on': 'true'}), ('pair', {'part': 'notes', 'machine': 'other', 'code': 'x'}),
                           ('pair', {'part': 'contacts', 'machine': 'mac', 'code': 'x'}), ('unpair', {'part': 'notes', 'machine': '../x'}), ('approve', {'part': 'notes', 'machine': 'mac'})):
            self.assertGreaterEqual(self.post(what, **body)[0], 400, (what, body))
        self.assertEqual(set(self.s.state()['on'].values()), {False})

    def test_every_word_of_the_card_is_in_spanish(self):
        for p in PARTS:
            self.s.switch(p, True)
        self.key = True
        self.pair()
        words = json.loads((page_i18n.HERE / 'i18n' / 'pages_es.json').read_text())
        for can in (True, False):
            self.key = can
            card = self.dash.icloud_card('s')
            seen = [m.group(0).strip() for m in page_i18n.TOKEN.finditer(card) if not m.group(0).startswith('<')]
            missing = [t for t in map(html.unescape, seen) if page_i18n.WORD.search(t) and t not in words['text'] and t not in ('mac', 'pc')]
            self.assertEqual(missing, [])
        for table in (SAY, PAIR):
            for k, (en, es) in table.items():
                self.assertEqual(es if k != 'model' else [en + '{model}', es + '{model}'], words['text'].get(en) or next(p for p in words['patterns'] if p[0].startswith(en)), k)


if __name__ == '__main__':
    unittest.main()
