"""0.57.5: text messages on/off from the Phone page (was bin/connect-sms.py), through the root applier."""
import json
import tempfile
import unittest
from pathlib import Path

import phone_setup as PS
import setup_core


class Sms(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.sms = self.d / 'mail' / 'sms.json'

    def test_on_needs_the_registration_and_the_number_off_keeps_the_record(self):
        with self.assertRaisesRegex(PS.PhoneError, 'register the number|Register the number'):
            PS.sms_set(True, None, state=self.d, path=self.sms)
        with self.assertRaisesRegex(PS.PhoneError, 'number first'):
            PS.sms_set(True, '10dlc', state=self.d, path=self.sms)
        (self.d / 'twilio.json').write_text(json.dumps({'from_number': '+17065550123'}))
        out = PS.sms_set(True, '10dlc', state=self.d, path=self.sms, now=lambda: 0)
        self.assertEqual(out, {'ok': True, 'enabled': True, 'from': '+17065550123'})
        self.assertEqual(oct(self.sms.stat().st_mode & 0o777), '0o600')
        self.assertEqual(PS.sms_status(self.sms), {'enabled': True, 'from': '+17065550123', 'registration': '10dlc'})
        PS.sms_set(False, state=self.d, path=self.sms)
        d = json.loads(self.sms.read_text())
        self.assertFalse(d['enabled']); self.assertEqual(d['registration'], '10dlc')
        self.assertEqual(PS.sms_status(self.sms)['enabled'], False)

    def test_the_applier_step(self):
        import os
        os.environ['PROCURATOR_SMS_SETTINGS'] = str(self.sms)
        try:
            with self.assertRaises(setup_core.SetupError):
                setup_core.phone_step({'action': 'phone_sms', 'on': True, 'registration': 'x'}, setup_core.Box(self.d))
        finally:
            os.environ.pop('PROCURATOR_SMS_SETTINGS', None)


if __name__ == '__main__':
    unittest.main()
