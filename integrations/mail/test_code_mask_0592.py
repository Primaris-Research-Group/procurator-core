"""0.59.2, bug 25: a list of emails never repeats a sign-in code that is in a subject, unless the owner asks for the code."""
import mail_test_env  # noqa: F401 (first: pins the fixture settings)
import tempfile
import unittest
from pathlib import Path

import broker as B
from code_mask import HIDDEN, mask, mask_rows

CODES = ['123456 is your Facebook confirmation code', 'G-482913 is your Google verification code', 'Your verification code: 482913', 'Your Uber code is 4821', 'Tu código de verificación es 482 913',
         'Su código de seguridad de Microsoft: 7391045', 'Microsoft account security code 7391045', 'Use 482913 to verify your account', 'Usa 482913 para iniciar sesión', 'Your sign-in code is X7K9QP',
         '[GitHub] Sudo email verification code 482913', '482913 - Your LinkedIn sign-in code', 'Código de acceso temporal: 4829', 'OTP 482913 for your login', 'ABC123 is your Slack code', 'Your PIN: 4821',
         'Clave dinámica 482913', 'Codigo de verificacion 482913', 'Your temporary password is 88213377', 'Your login code: 2026', 'Tu código es 482913', 'Your WhatsApp code: 482-913', 'Código para iniciar sesión en Canva: 482913']
KEPT = ['Your order 482913 has shipped', 'Booking confirmation 482913', 'Your promo code: 482913', 'Use code SAVE2026 for 20% off', 'Security code changes for 2026', 'Zip code 43210 delivery', 'Invoice 2026-1182 is due',
        'Factura 001-002-000123456', 'Your confirmation code: 482913', 'Código postal 090112', 'Meeting ID 482913 passcode', 'Reserva 482913 confirmada', 'Your tracking code is 48291312', 'Building code 2026 update',
        'Pago de $1200 recibido', 'Your PIN was changed on 12/22/2026', 'Su código de descuento es 482913', 'Class of 2026: code of conduct', 'Your gift code is 48291312', 'Error code 4821', '482913 is your order number', '', None, 7]


class Rules(unittest.TestCase):
    def test_sign_in_codes_go_and_every_other_number_stays(self):
        for t in CODES:
            out, n = mask(t); self.assertEqual(n, 1, t); self.assertIn(HIDDEN, out); self.assertNotRegex(out, r'\d{4}|X7K9QP|ABC123')
        for t in KEPT: self.assertEqual(mask(t), (t, 0))

    def test_a_list_says_that_something_is_hidden(self):
        rows = [{'subject': CODES[0], 'uid': '482913'}, {'subject': KEPT[0]}, {'uid': '5'}, 'x']
        out = mask_rows(rows)
        self.assertEqual((out['codes_hidden'], rows[0]['uid'], rows[1]['subject'], rows[2]), (1, '482913', KEPT[0], {'uid': '5'})); self.assertIn('Only when the owner asks', out['codes_note'])
        self.assertEqual(mask_rows([{'subject': KEPT[1]}]), {}); self.assertEqual(mask_rows(None), {})

    def test_both_services_have_the_same_rules(self):
        here = Path(__file__).resolve()
        self.assertEqual((here.parent / 'code_mask.py').read_bytes(), (here.parents[1] / 'web' / 'code_mask.py').read_bytes())


class Lists(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); prov = B.Provider()
        page = lambda **k: {'untrusted_email_data': [{'uid': '9', 'subject': CODES[2], **({'body': 'The code is 482913'} if k.get('message_uid') or k.get('uid') else {})}], 'has_more': False}
        prov.icloud = page; prov.imap_reader = lambda box: type('R', (), {'browse': staticmethod(page)})()
        self.b = B.Broker(Path(t.name) / 'mail.db', prov)

    def test_every_list_hides_it_and_the_owner_can_have_it(self):
        for action, args in (('icloud_list', {}), ('icloud_search', {'filters': {'from': 'x'}}), ('imap_list', {'mailbox': 'gmail-pat'}), ('imap_search', {'mailbox': 'gmail-pat', 'filters': {'from': 'x'}})):
            out = self.b.call(action, dict(args)); self.assertEqual((out['untrusted_email_data'][0]['subject'], out['codes_hidden']), ('Your verification code: ' + HIDDEN, 1), action)
            out = self.b.call(action, {**args, 'show_codes': True}); self.assertEqual(out['untrusted_email_data'][0]['subject'], CODES[2]); self.assertNotIn('codes_note', out)
            with self.assertRaisesRegex(ValueError, 'true or false'): self.b.call(action, {**args, 'show_codes': 'yes'})

    def test_an_email_that_is_opened_is_whole(self):
        for action, args in (('icloud_read', {'uid': '9', 'uidvalidity': '1'}), ('imap_read', {'mailbox': 'gmail-pat', 'uid': '9', 'uidvalidity': '1'})):
            self.assertEqual(self.b.call(action, args)['untrusted_email_data'][0]['subject'], CODES[2])

    def test_a_mission_watch_on_icloud_sees_the_message_without_its_code(self):
        out = self.b.call('watch_search', {'account': 'icloud', 'query': 'from:x@y.example'})
        self.assertEqual([(m['id'], m['subject']) for m in out['messages']], [('icloud:9', 'Your verification code: ' + HIDDEN)])


if __name__ == '__main__':
    unittest.main()
