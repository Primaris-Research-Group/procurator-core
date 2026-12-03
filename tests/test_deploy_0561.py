"""0.56.1 (fix list F7): two deploy checks that were wrong about a healthy box.
D06 used one request id for every home machine, so the Mac's check was answered with the PC's plan. E07 looked for "0.20.0" in
the manual's release table, which the 0.56.0 manual no longer lists."""
import importlib.util
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('deploy_tests_0561', ROOT / 'bin' / 'deploy-tests.py')
dt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dt)
SRC = (ROOT / 'bin' / 'deploy-tests.py').read_text()


class RequestIdsPerMachine(unittest.TestCase):
    def test_every_request_id_in_the_per_machine_checks_names_its_machine(self):
        body = SRC[SRC.index('def section_d_machine(m, sfx):'):SRC.index('def finish_d(')]
        ids = re.findall(r"rid\(([^)]*)\)", body)
        self.assertGreaterEqual(len(ids), 3)
        for expr in ids:
            self.assertTrue('sfx' in expr or 'word(m' in expr, 'request id shared between machines: rid(%s)' % expr)

    def test_two_machines_get_different_ids(self):
        self.assertNotEqual(dt.rid('home-leave' + ''), dt.rid('home-leave' + '-mac'))


class TheManualCheck(unittest.TestCase):
    def test_it_no_longer_looks_for_an_old_version_in_the_release_table(self):
        self.assertNotIn('0\\\\.20\\\\.0', SRC); self.assertNotIn('Agent manual is installed in the gateway (0.20.0)', SRC)

    @unittest.skipUnless(shutil.which('node'), 'needs node')
    def test_its_script_reads_this_tree_s_manual(self):
        out = subprocess.run(['node', '--input-type=module'], input=dt.e07_js(str(ROOT / 'integrations' / 'web-plugin')), capture_output=True, text=True, timeout=60)
        r = json.loads(out.stdout.strip().splitlines()[-1])
        version = json.loads((ROOT / 'integrations' / 'web-plugin' / 'package.json').read_text())['version']
        self.assertEqual((r['v'], r['about'], r['listed']), (version, version, True))
        self.assertEqual(r['topics'], dt.MANUAL_TOPICS)
        self.assertEqual(r['topics'], len(list((ROOT / 'integrations' / 'web-plugin' / 'manual').glob('*.md'))))


if __name__ == '__main__':
    unittest.main()


class B11KnowsTheVaultsRefusal(unittest.TestCase):
    """Dec 3 deploy: B11 failed as a release blocker although the step WAS refused; F14 had changed the refusal's words."""
    def test_the_refusal_for_a_step_with_no_sign_in_is_one_b11_accepts(self):
        src = (ROOT / 'integrations' / 'web' / 'signin_vault.py').read_text(encoding='utf-8')
        m = re.search(r"SS_NO_WINDOW = \('([^']+)'", src)
        self.assertTrue(m, 'SS_NO_WINDOW not found')
        self.assertTrue(any(w in m.group(1) for w in dt.B11_REFUSALS), m.group(1)[:80])
