"""0.57.3 (B8, Dec 10 live test, Leaveco leave on the Mac): the assistant asked for a sign-in and the owner was told "There is no vault
login for leaveco.example yet ... send /homesignin leaveco" although he keeps a vault login named leaveco, and the request named the PC while his
rule keeps Leaveco on the Mac. The vault is now found by the login page's domain and by the login's short name, from the light list (one
entry's views failing no longer hides every login); the message is sent only when there really is no vault login, it names the machine
the rule pins the website to, and a browser already open on that machine is used instead of a second sign-in window."""
import unittest
import test_lanes as L


class Vault:
    def __init__(self, rows, entries_fail=False):
        self.rows, self.entries_fail = rows, entries_fail

    def brief(self):
        return [dict(r) for r in self.rows]

    def entries(self):
        if self.entries_fail:
            raise KeyError('map')
        return self.brief()


LEAVECO = {'id': 'e1', 'site': 'leaveco', 'label': 'Leaveco', 'origins': ['https://services.leavecototalleave.com'], 'login_url': 'https://login.leaveco.example/?PID=5',
        'mode': 'password', 'machines': ['mac']}


class TheVaultLoginIsFound(L.Base):
    start_both, offline = L.TwoMachineTests.start_both, L.TwoMachineTests.offline

    def setUp(self):
        super().setUp(); self.start_both()
        self.b.lanes.set_rule('leaveco.example', 'mac')

    def test_by_the_login_page_the_short_name_and_with_a_broken_entry_view(self):
        self.b.signin_vault = Vault([LEAVECO], entries_fail=True)
        self.assertEqual(self.b.vault_login_for('https://www.leaveco.example')['site'], 'leaveco', 'the login page is on leaveco.example')
        self.assertEqual(self.b.vault_login_for('https://example.org', name='LEAVECO')['site'], 'leaveco', 'the same short name')
        self.assertIsNone(self.b.vault_login_for('https://example.org'))

    def test_the_sign_in_request_goes_to_the_vault_and_nothing_is_sent(self):
        self.b.signin_vault = Vault([{**LEAVECO, 'login_url': 'https://services.leavecototalleave.com/login'}])
        with self.assertRaisesRegex(ValueError, 'vault login for this website \\("leaveco"\\).*web_vault_signin site=leaveco'):
            self.b.call('site_signin_request', {'site': 'leaveco'})
        self.assertFalse(any('no vault login' in m for m in self.provider.messages), self.provider.messages)
        self.assertEqual(self.b.sites.home_signin_needed('leaveco', None, {'url': 'https://www.leaveco.example/'})['vault'], 'leaveco')
        self.assertIn('web_vault_signin site=leaveco browser=mac', self.b.sites.home_signin_needed('leaveco', None, {'url': 'https://www.leaveco.example/'})['note'])


class WithoutAVaultLogin(L.Base):
    start_both, offline = L.TwoMachineTests.start_both, L.TwoMachineTests.offline

    def setUp(self):
        super().setUp(); self.start_both()
        self.b.lanes.set_rule('leaveco.example', 'mac')
        self.b.signin_vault = Vault([])

    def test_the_browser_already_open_on_the_mac_is_used_and_no_message_names_the_pc(self):
        out = self.b.call('open', {'request_id': 'leaveco-mac-00001', 'url': 'https://login.leaveco.example/?PID=5', 'browser': 'mac'})
        self.assertTrue(self.b.session(out['id'])['provider_id'].startswith('home:mac:'))
        r = self.b.call('site_signin_request', {'site': 'leaveco'})
        self.assertFalse(r['sent'])
        self.assertIn("already open on the owner's Mac (" + out['id'] + ')', r['note'])
        self.assertIn('sign in in that window himself', r['note'])
        self.assertFalse(any('no vault login' in m or 'PC' in m for m in self.provider.messages), self.provider.messages)

    def test_with_both_machines_offline_the_message_names_the_mac(self):
        self.offline(self.pc); self.offline(self.mac)
        r = self.b.call('site_signin_request', {'site': 'leaveco'})
        text = ' '.join(self.provider.messages)
        self.assertIn('There is no vault login for leaveco.example yet', text)
        self.assertIn('on your Mac and you approve with Face ID', text)
        self.assertIn('/homesignin leaveco mac', text); self.assertIn('/homeready leaveco mac', text)
        self.assertNotIn('PC', text)
        self.assertIn('web_browser_open site_login=leaveco browser=mac', r['note'])


if __name__ == '__main__':
    unittest.main()
