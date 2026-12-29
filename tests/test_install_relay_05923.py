"""0.59.23: an update renews bin/build-relay.py, the copy of the relay that the computers and builders really connect to. Until then only a
join or `procurator machine add` made it, so a server kept the relay of the day its first computer joined."""
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

INSTALL = (Path(__file__).resolve().parents[1] / 'bin' / 'install.sh').read_text(encoding='utf-8')
FUNCTION = re.search(r'^refresh_relay\(\) \{.*?^\}$', INSTALL, re.S | re.M).group(0)


class RelayRefresh(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        self.box = Path(td.name); (self.box / 'bin').mkdir(); (self.box / 'integrations' / 'builder').mkdir(parents=True)
        self.src, self.dst = self.box / 'integrations' / 'builder' / 'build-relay.py', self.box / 'bin' / 'build-relay.py'
        self.src.write_text('new relay\n')

    def run_it(self):
        r = subprocess.run(['bash', '-c', 'set -euo pipefail\nsay() { echo "$1"; }\n' + FUNCTION + '\nrefresh_relay'], cwd=self.box, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr); return r.stdout

    def test_an_older_copy_is_replaced_and_said(self):
        self.dst.write_text('old relay\n'); self.dst.chmod(0o644)
        self.assertIn('Updated the relay', self.run_it())
        self.assertEqual(self.dst.read_text(), 'new relay\n'); self.assertEqual(os.stat(self.dst).st_mode & 0o777, 0o755)
        self.assertEqual(sorted(p.name for p in self.dst.parent.iterdir()), ['build-relay.py'])
        self.assertEqual(self.run_it(), '')                                       # the same release again: nothing to do

    def test_without_a_computer_nothing_is_made(self):
        self.assertEqual(self.run_it(), ''); self.assertFalse(self.dst.exists())

    def test_it_runs_before_the_services_start(self):
        self.assertLess(INSTALL.index('\nrefresh_relay ||'), INSTALL.index('systemctl restart "$name"'))


if __name__ == '__main__':
    unittest.main()
