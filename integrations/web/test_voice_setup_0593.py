"""0.59.3: what stopped phone calls on the first new server that turned them on (Dec 23). Three faults in a row: the call bridge could
not read its own program (the install folder is root's alone), the undo did not hold (OpenClaw put its backup back), and the second try
handed OpenClaw an empty list. Each was reproduced with the real OpenClaw 2026.10.9 or the real service user; here they are stand-ins.
bin/install-gate.sh starts the real service on a new machine."""
import ast
import json
import re
import unittest
from pathlib import Path
from unittest import mock

import dashboard_phone
import i18n
import setup_core as SC
import voice_setup as VS
import test_voice_setup_0591 as before

REPO = Path(__file__).resolve().parents[2]
LINE, CELL = before.LINE, before.CELL
UNIT = REPO / 'integrations/voice-http/procurator-voice-http.service'


class Again(unittest.TestCase):
    server = before.Run.server

    def state(self, h):
        return VS.status(web=SC.STATE_WEB, root=h.root)

    def test_an_undo_holds_when_openclaw_puts_its_backup_back(self):
        h, run, tw = self.server(probe=lambda url: 'no answer')
        run.recovering = True
        with self.assertRaisesRegex(VS.VoiceError, r'did not start on this server \(answer: no answer\)'):
            VS.activate(h, LINE, CELL)
        self.assertEqual(run.recovers, 1, 'the stand-in did what OpenClaw does')
        self.assertFalse(VS.is_on(h.read_config()))
        s = self.state(h)
        self.assertEqual((s['state'], s['error_parts'][1]), ('off', 'Calls are off, as before.'), 'the page said on and "as it was" at once')
        self.assertFalse((h.bridge / 'settings.json').exists(), 'the other files are back')
        self.assertFalse([c for c in tw.calls if c[0] == 'POST'], 'Twilio is untouched')
        h._probe = lambda url: 401                  # the cause is gone
        VS.activate(h, LINE, CELL)
        self.assertEqual(self.state(h)['state'], 'on')

    def test_a_second_try_with_the_settings_already_there(self):
        h, run, tw = self.server()
        VS.activate(h, LINE, CELL)
        n = len(run.batches)
        VS.activate(h, LINE, CELL)                  # "Save and restart calls": nothing to change in the settings
        self.assertEqual(len(run.batches), n, 'an empty list is never handed to OpenClaw')
        self.assertEqual(self.state(h)['state'], 'on')

    def test_an_undo_that_does_not_hold_is_not_called_as_it_was(self):
        h, run, tw = self.server(probe=lambda url: 502)
        run.recovering = True
        real = VS.Host.apply
        with mock.patch.object(VS.Host, 'apply', lambda self, items: None if items is VS.CALLS_OFF else real(self, items)):
            with self.assertRaises(VS.VoiceError):
                VS.activate(h, LINE, CELL)
        self.assertIn('could not be put back', self.state(h)['error'])

    def test_calls_that_were_on_come_back_on(self):
        h, run, tw = self.server()
        VS.activate(h, LINE, CELL)
        h._probe = lambda url: 502
        with self.assertRaises(VS.VoiceError):
            VS.activate(h, LINE, '(614) 555-0199')
        self.assertTrue(VS.is_on(h.read_config()))
        self.assertTrue(self.state(h)['error'].endswith('Everything is back as it was.'))


class Page(unittest.TestCase):
    def card(self, status, lang):
        class V(dashboard_phone.PhoneViews):
            calls_status = lambda self: status
            own_cell = lambda self: ''
            class api_keys: saved = staticmethod(lambda k: True)
        with mock.patch.object(i18n, 'language', lambda *a: lang):
            return V().calls_card({'connected': True, 'line': LINE}, True)

    def test_a_failure_is_in_the_owners_language(self):
        why = SC.SetupError('A setup step failed on the server (docker compose exec). Run "sudo bash bin/install.sh" again, or see the logs with "docker compose logs --tail 50".')
        s = {'state': 'off', 'error': 'x', 'error_parts': [str(why), 'Everything is back as it was.']}
        es = self.card(s, 'es')
        self.assertIn('Un paso de la configuración falló en el servidor (docker compose exec).', es)
        self.assertIn('Todo quedó como estaba.', es)
        self.assertNotIn('A setup step failed', es)
        self.assertIn('A setup step failed on the server', self.card(s, 'en'))

    def test_the_example_cell_is_no_number(self):
        self.assertNotRegex(re.search(r'<input id="calls-cell"[^>]*>', self.card({'state': 'off'}, 'en')).group(0), r'\d{3}')


class Service(unittest.TestCase):
    def test_it_runs_from_a_folder_its_own_user_can_read(self):
        t = UNIT.read_text()
        run = re.search(r'^ExecStart=/usr/bin/python3 (\S+)$', t, re.M).group(1)
        self.assertFalse(run.startswith('/opt/procurator'), 'bin/install.sh makes that folder root\'s alone (chmod 700)')
        self.assertIn('chmod 700 "$DEST"', (REPO / 'bin/install.sh').read_text())
        copied = {Path(p).name for line in re.findall(r'^ExecStartPre=\+/usr/bin/install -m 644 (.*)$', t, re.M) for p in line.split()[:-1]}
        tree = ast.parse((UNIT.parent / 'bridge.py').read_text())
        used = {(n.module if isinstance(n, ast.ImportFrom) else a.name) for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        self.assertEqual(copied, {'bridge.py'} | {m + '.py' for m in used if (UNIT.parent / (m + '.py')).exists()}, 'every file of its own that it imports')

    def test_it_does_not_start_before_calls_are_on(self):
        t = UNIT.read_text()
        self.assertRegex(t.split('[Service]')[0], r'(?m)^ConditionPathExists=/var/lib/procurator-voice-http/settings\.json$')
        self.assertIn("Path('/var/lib/procurator-voice-http/settings.json')", (UNIT.parent / 'bridge.py').read_text())


if __name__ == '__main__':
    unittest.main()
