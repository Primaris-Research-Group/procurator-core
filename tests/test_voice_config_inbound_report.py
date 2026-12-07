"""0.56.3 (Dec 7): incoming calls are voicemail calls. The voice settings script removes the gateway's own report of them
(reports.inboundSessionKey), keeps reports on for approved outbound calls, and is a no-op the second time."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / 'bin/voice-config-update.py'
LINE = '+15550100100'


def fixture(reports):
    return {'plugins': {'entries': {'voice-call': {'config': {'provider': 'twilio', 'fromNumber': LINE, 'maxDurationSeconds': 1510,
                                                              'inboundPolicy': 'open', 'allowFrom': [], 'reports': reports,
                                                              'live': {'transcript': False}, 'realtime': {'enabled': False}}},
                                    'procurator-voice': {}}},
            'agents': {'defaults': {'model': {'primary': 'anthropic/claude-sonnet-5-5'}},
                       'entries': {'phone': {'tools': {'allow': ['phone_line_info', 'phone_press_keys']}}}},
            'tools': {'alsoAllow': ['phone_press_keys']}}


class InboundReportTests(unittest.TestCase):
    def run_script(self, config):
        d = tempfile.mkdtemp()
        p = os.path.join(d, 'openclaw.json')
        with open(p, "w") as f:
            json.dump(config, f)
        out = subprocess.run([sys.executable, str(SCRIPT), p], env={**os.environ, 'PROCURATOR_VOICE_LINE': LINE},
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr + out.stdout)
        with open(p) as f:
            return json.load(f), out.stdout

    def test_removes_the_inbound_report_and_keeps_outbound_reports(self):
        cfg, out = self.run_script(fixture({'enabled': True, 'includeTranscript': True, 'summaryModel': 'anthropic/claude-sonnet-5-5',
                                            'inboundSessionKey': 'agent:main:main'}))
        reports = cfg['plugins']['entries']['voice-call']['config']['reports']
        self.assertNotIn('inboundSessionKey', reports)
        self.assertTrue(reports['enabled'])
        self.assertIn("the gateway's own call report is off", out)
        self.assertIn('incoming calls: gateway report off', out)

    def test_second_run_changes_nothing_about_reports(self):
        cfg, _ = self.run_script(fixture({'enabled': True, 'includeTranscript': True, 'summaryModel': 'anthropic/claude-sonnet-5-5',
                                          'inboundSessionKey': 'agent:main:main'}))
        cfg, out = self.run_script(cfg)
        self.assertNotIn("the gateway's own call report is off", out)
        self.assertNotIn('inboundSessionKey', cfg['plugins']['entries']['voice-call']['config']['reports'])


if __name__ == '__main__':
    unittest.main()
