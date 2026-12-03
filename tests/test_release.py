"""bin/release.py (0.57.0): RELEASE.json is written from the tree and checked against it, so it cannot go stale unnoticed
(it sat at 0.50.0 through 0.56.0 while it lived in an export overlay)."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / 'bin' / 'release.py'


def tree(td, web='1.2.3', mail='0.4.0', voice='0.5.0', worker='9.9.9', driver='0.0.7'):
    """A minimal product tree around a copy of the tool."""
    root = Path(td)
    (root / 'bin').mkdir(parents=True, exist_ok=True)
    shutil.copy(TOOL, root / 'bin' / 'release.py')
    for plugin, v in (('web-plugin', web), ('mail-plugin', mail), ('voice-plugin', voice)):
        d = root / 'integrations' / plugin
        d.mkdir(parents=True, exist_ok=True)
        for f in ('package.json', 'openclaw.plugin.json'):
            (d / f).write_text(json.dumps({'name': plugin, 'version': v}))
    (root / 'integrations' / 'browser-worker').mkdir(parents=True, exist_ok=True)
    (root / 'integrations' / 'browser-worker' / 'browser_worker.py').write_text("import os\nVERSION = '%s'   # note\n" % worker)
    (root / 'integrations' / 'web-plugin' / 'runner.cjs').write_text("'use strict';\nconst DRIVER_VERSION='%s';\n" % driver)
    return root


def run(root, *args):
    return subprocess.run([sys.executable, str(root / 'bin' / 'release.py')] + list(args), capture_output=True, text=True)


class ReleaseFileTests(unittest.TestCase):
    def test_this_tree_passes_its_own_check(self):
        r = subprocess.run([sys.executable, str(TOOL), 'check'], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_write_reads_every_version_from_the_tree(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td)
            self.assertEqual(run(root, 'write', '2026-12-02').returncode, 0)
            rel = json.loads((root / 'RELEASE.json').read_text())
            self.assertEqual(rel['version'], '1.2.3')
            self.assertEqual(rel['released'], '2026-12-02')
            self.assertEqual(rel['components'], {'web-plugin': '1.2.3', 'mail-plugin': '0.4.0', 'voice-plugin': '0.5.0',
                                                 'web-broker': '1.2.3', 'mail-broker': '0.4.0',
                                                 'browser-worker': '9.9.9', 'browser-driver': '0.0.7'})
            self.assertEqual(run(root, 'check').returncode, 0)

    def test_a_stale_file_fails_and_says_how_to_fix_it(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td)
            run(root, 'write', '2020-01-01')
            tree(td, web='1.3.0', worker='10.0.0')            # the tree moves on; RELEASE.json does not
            r = run(root, 'check')
            self.assertEqual(r.returncode, 1)
            self.assertIn('release.py write', r.stdout)
            self.assertIn('1.3.0', r.stdout)
            self.assertEqual(run(root, 'write').returncode, 0)   # a new version takes today's date
            self.assertEqual(run(root, 'check').returncode, 0)
            self.assertNotEqual(json.loads((root / 'RELEASE.json').read_text())['released'], '2020-01-01')

    def test_what_a_person_decides_is_kept(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td)
            (root / 'RELEASE.json').write_text(json.dumps({'product': 'PROCURATOR', 'version': '1.2.3', 'channel': 'stable',
                                                           'released': '2026-01-05', 'addons': {'x': 'own repository'}}))
            self.assertEqual(run(root, 'write').returncode, 0)
            rel = json.loads((root / 'RELEASE.json').read_text())
            self.assertEqual((rel['channel'], rel['released'], rel['addons']), ('stable', '2026-01-05', {'x': 'own repository'}))

    def test_a_malformed_date_is_refused(self):
        with tempfile.TemporaryDirectory() as td:
            root = tree(td)
            self.assertEqual(run(root, 'write', 'tomorrow').returncode, 2)
            self.assertFalse((root / 'RELEASE.json').exists())


if __name__ == '__main__':
    unittest.main()
