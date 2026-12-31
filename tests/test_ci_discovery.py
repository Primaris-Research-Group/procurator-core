"""Every test file in this repository is run by CI, or is named below as not run yet (v0.4.0 plan, MA-00).

The python lanes run `python3 -m unittest` in each directory of the tests workflow's matrix: that finds test*.py in the folder
itself and in sub-packages (folders with __init__.py) only. The plugin lanes run `node --test` in each plugin folder, which finds
*.test.{js,mjs,cjs} anywhere below it. A test file anywhere else never runs, and nothing said so before this check.

NOT_RUN_YET is what was outside every lane when this check was added (Dec 21, 2026). It may only shrink: a file wired into a lane
must leave the list (the second test says so), and a new test file outside the lanes fails the first test.
"""
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / '.github' / 'workflows' / 'tests.yml'

NOT_RUN_YET = {
    # the vault and sign-in helpers of the browser worker, and the Google output core: CommonJS tests no Core lane runs
    'integrations/browser-worker/okta_steps.test.cjs',
    'integrations/browser-worker/vault_1_7_10.test.cjs',
    'integrations/browser-worker/vault_1_7_12.test.cjs',
    'integrations/browser-worker/vault_1_7_13.test.cjs',
    'integrations/browser-worker/vault_1_7_14.test.cjs',
    'integrations/browser-worker/vault_1_7_18.test.cjs',
    'integrations/browser-worker/vault_1_7_27.test.cjs',
    'integrations/browser-worker/vault_1_7_4.test.cjs',
    'integrations/browser-worker/vault_1_7_5.test.cjs',
    'integrations/browser-worker/vault_1_7_9.test.cjs',
    'integrations/browser-worker/vault_1_9_0_google.test.cjs',
    'integrations/browser-worker/vault_1_9_4_google_box.test.cjs',
    'integrations/browser-worker/vault_1_9_5_here.test.cjs',        # 0.59.14: needs a real Chrome, like the vault tests above
    'integrations/browser-worker/vault_1_9_6_checks.test.cjs',      # 0.59.7: needs a real Chrome, like the vault tests above
    'integrations/browser-worker/vault_navigation.test.cjs',
    'integrations/browser-worker/vault_spanish.test.cjs',      # 0.59.0: needs a real Chrome, like the vault tests above
    'integrations/google-output/core.test.cjs',
    # real-browser suites and the lab harness checks, run by hand with a browser (integrations/web/browser_tests/README)
    'integrations/web/browser_tests/test_dashboard_browser.py',
    'integrations/web/browser_tests/test_signin_agent_browser.py',
    'integrations/web/browser_tests/test_vault_browser.py',
    'integrations/web/browser_tests/test_point_browser.py',      # 0.60.0: a phone page and a computer in two real browsers, like the vault's
    'integrations/web/browser_tests/browse_bench/harness/kit.test.cjs',
    'integrations/web/browser_tests/signin_sandbox/harness/kit.test.cjs',
    'integrations/web/browser_tests/signin_sandbox/harness/rules.test.cjs',
}
# A node test with no lane of its own that a Python test runs, so that the Python lane covers it: {node test: the test that runs it}.
RUN_BY = {'integrations/browser-worker/signin_words.test.cjs': 'integrations/browser-worker/test_worker_spanish_192.py'}
# The lab sites' own sample code (TypeScript projects the browser benchmarks serve): not PROCURATOR's tests.
LAB_SAMPLES = re.compile(r'^integrations/web/browser_tests/(?:browse_bench|signin_sandbox)/fixtures[^/]*/')


def tracked():
    return subprocess.run(['git', '-C', str(ROOT), 'ls-files'], capture_output=True, text=True, check=True).stdout.split()


def test_files(files):
    return sorted(f for f in files if (re.search(r'(^|/)test_[^/]*\.py$', f) or re.search(r'\.test\.(?:js|mjs|cjs|ts)$', f))
                  and not LAB_SAMPLES.match(f))


def lanes():
    """(python suite folders, node plugin folders, files named on their own) from the tests workflow."""
    text = WORKFLOW.read_text()
    py = re.search(r'suite:\s*\[([^\]]*)\]', text).group(1)
    node = re.search(r'plugin:\s*\[([^\]]*)\]', text).group(1)
    named = set(re.findall(r'node --test ((?:bin|integrations)/[\w./-]+\.test\.[mc]js)', text))
    return ([s.strip() for s in py.split(',')], ['integrations/' + p.strip() for p in node.split(',')], named)


def covered(f, files, py, node, named):
    if f in named:
        return True
    if f in RUN_BY:
        by = RUN_BY[f]
        return by in files and Path(f).name in (ROOT / by).read_text() and covered(by, files, py, node, named)
    p = Path(f)
    if f.endswith('.py'):
        folder = str(p.parent)
        if folder in py:
            return True
        # a sub-package of a suite folder: every folder between them holds __init__.py
        for suite in py:
            if folder.startswith(suite + '/'):
                parts = Path(folder).relative_to(suite).parts
                return all('%s/%s/__init__.py' % (suite, '/'.join(parts[:i + 1])) in files for i in range(len(parts)))
        return False
    return any(f.startswith(n + '/') and '/node_modules/' not in f for n in node) and not f.endswith('.ts')


class Discovery(unittest.TestCase):
    def setUp(self):
        if not (ROOT / '.git').exists():
            self.skipTest('needs a git checkout')
        self.files = set(tracked())
        self.py, self.node, self.named = lanes()

    def test_every_test_file_runs_in_a_lane_or_is_named_as_not_run_yet(self):
        self.assertIn('tests', self.py)
        self.assertIn('integrations/web-plugin', self.node)
        stray = [f for f in test_files(self.files) if not covered(f, self.files, self.py, self.node, self.named) and f not in NOT_RUN_YET]
        self.assertEqual(stray, [], 'test files no CI lane runs; add them to a lane (or, if they need a real browser, to NOT_RUN_YET with a reason)')

    def test_the_not_run_list_only_shrinks(self):
        gone = sorted(f for f in NOT_RUN_YET if f not in self.files)
        self.assertEqual(gone, [], 'deleted files: take them off NOT_RUN_YET')
        now_run = sorted(f for f in NOT_RUN_YET if covered(f, self.files, self.py, self.node, self.named))
        self.assertEqual(now_run, [], 'these run in a lane now: take them off NOT_RUN_YET')

    def test_this_check_and_the_new_switch_tests_are_found(self):
        for f in ('tests/test_ci_discovery.py', 'integrations/web/test_features.py'):
            if f in self.files:
                self.assertTrue(covered(f, self.files, self.py, self.node, self.named), f)


if __name__ == '__main__':
    unittest.main()
