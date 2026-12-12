"""0.57.5: the Vault page starts a password import or a pairing on a computer (worker 1.8.1 opens a page there); no terminal."""
import json
import unittest
from pathlib import Path

import test_vault_import_0574 as TVI
import test_signin_vault as TSV


@unittest.skipUnless(TVI.HAVE, 'the browser-worker files or cryptography are not here')
class OpenOnTheComputer(unittest.TestCase):
    machine = TSV.Vault.machine
    setUp = TVI.ImportEndToEnd.setUp
    pair = TVI.ImportEndToEnd.pair

    def route(self, machine, op, payload, timeout=60, grace=20):
        self.sent.append((machine, op, payload))
        if machine == 'pc':
            return json.dumps({'ok': False, 'error': 'unknown vault job'}), 'ok'          # worker 1.8.0
        return json.dumps({'ok': True, 'opened': True}), 'ok'

    def setUp_more(self):
        self.sent = []
        self.b.lanes.submit = self.route

    def test_import_and_pair_ask_the_computer_to_open_its_page(self):
        self.setUp_more()
        out = self.v.imports.open_on('mac', 'import_open')
        self.assertEqual(self.sent[-1], ('mac', 'vault', {'action': 'import_open'}))
        self.assertIn('A page opened on Mac', out['message'])
        self.assertIn('choose your export file there', out['message'])
        out = self.v.imports.open_on('mac', 'pair_open')
        self.assertEqual(self.sent[-1][2], {'action': 'pair_open'})
        self.assertIn('pairing code', out['message'])

    def test_offline_unknown_old_worker_and_bad_actions_are_refused_with_the_reason(self):
        self.setUp_more()
        with self.assertRaisesRegex(ValueError, 'older browser software.*Run its installer again'):
            self.v.imports.open_on('pc', 'import_open')
        lane = Path(self.b.lanes.root) / 'mac'
        (lane / 'hello.json').write_text(json.dumps({'name': 'mac', 'label': 'Mac', 'seen_at': (self.t[0] - 3600) * 1000, 'version': '1.8.1'}))
        with self.assertRaisesRegex(ValueError, 'offline'):
            self.v.imports.open_on('mac', 'import_open')
        with self.assertRaisesRegex(ValueError, 'No computer'):
            self.v.imports.open_on('ipad', 'import_open')
        with self.assertRaisesRegex(ValueError, 'Not found'):
            self.v.imports.open_on('mac', 'copy')
        self.assertEqual([s for s in self.sent if s[0] == 'mac'], [])

    def test_the_page_has_import_buttons_and_no_terminal_command(self):
        import dashboard_vault as DV

        class Page(DV.VaultViews):
            pass
        p = Page()
        p.signin_vault = self.v
        html = p.vault_import_cards(True, [m for m in self.v.machines() if m['state'] == 'paired'])
        self.assertIn('data-vault-open="import/mac"', html)
        self.assertIn('data-vault-open="import/pc"', html)
        self.assertNotIn('browser_worker.py', html)
        self.assertNotIn('data-vault-open', p.vault_import_cards(False, [m for m in self.v.machines() if m['state'] == 'paired']))


if __name__ == '__main__':
    unittest.main()
