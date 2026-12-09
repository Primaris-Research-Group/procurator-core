"""0.57.0: the three things that turned the first member install (Dec 3) into a manual one, and the upgrade over the hand fix.

  1. compose.private.yaml made PROCURATOR_OWNER_ID mandatory; a new box has none until the setup page pairs an owner, so the
     gateway refused its configuration on every fresh install.
  2. `curl … | sudo bash` stopped without a word after "Gateway configured": docker compose run read the rest of the piped script.
  3. `setup-builder.sh --enroll-browser` refused in a core checkout (it wanted PROCURATOR-X's worker.py).
And: that member's server carries a hand-edited compose.private.yaml, which this release changes; the upgrade must settle it.

The real installer is never run here beyond its argument check: the fresh-install gate (.github/workflows/install-gate.yml and
bin/install-gate.sh) runs it whole on a new machine.
"""
import importlib.util
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / 'bin' / 'install.sh'


def sh(cmd, cwd=None, env=None, data=None):
    return subprocess.run(cmd, cwd=cwd, env=env, input=data, capture_output=True, text=True, timeout=60)


class ComposeTests(unittest.TestCase):
    def test_nothing_a_new_box_lacks_is_mandatory(self):
        """What exists before the gateway is first configured: the .env bin/initialize.py writes. Every ${NAME:?…} in a compose
        file must be one of those names. The owner id (set by pairing) and the public address (absent with --no-proxy and no
        domain) are not."""
        init = (ROOT / 'bin' / 'initialize.py').read_text()
        at_first_start = set(re.findall(r'"([A-Z][A-Z0-9_]+)=', init))
        self.assertIn('OPENCLAW_GATEWAY_TOKEN', at_first_start)
        found = {}
        for f in sorted(ROOT.glob('compose*.yaml')):
            if f.name == 'compose.upstream.yaml':
                continue                                  # OpenClaw's own file, used as shipped
            for name in re.findall(r'\$\{([A-Z0-9_]+):\?', f.read_text()):
                found.setdefault(name, f.name)
        self.assertTrue(found, 'the check reads the files')
        late = {n: f for n, f in found.items() if n not in at_first_start}
        self.assertEqual(late, {}, 'mandatory in compose but not set on a new box: the gateway would refuse its configuration')
        private = (ROOT / 'compose.private.yaml').read_text()
        self.assertIn('${PROCURATOR_OWNER_ID:-}', private)
        self.assertIn('${PROCURATOR_PUBLIC_BASE:-}', private)


class PipedInstallerTests(unittest.TestCase):
    def test_shell_syntax(self):
        for f in ('install.sh', 'assistant', 'setup-builder.sh'):
            self.assertEqual(sh(['bash', '-n', str(ROOT / 'bin' / f)]).returncode, 0, f)

    def test_every_step_is_inside_main_and_main_is_the_last_line(self):
        lines = INSTALL.read_text().split('\n')
        while lines and not lines[-1].strip():
            lines.pop()
        self.assertEqual(lines[-1], 'main "$@" </dev/null; exit $?', 'one line: bash has read the whole script before anything runs')
        start = lines.index('main() {')
        self.assertEqual(lines[-3], '}')
        depth_zero = [l for l in lines[:start] if l and not l.startswith(('#', ' ', '\t', '}'))]
        # before main: the shebang's set line and function definitions only
        self.assertEqual([l for l in depth_zero if not re.match(r'^(set -euo pipefail|[a-z_]+\(\)\s*\{.*)$', l)], [])

    def test_piped_whole_it_runs_and_piped_cut_short_it_runs_nothing(self):
        """--edition bogus is refused by the first check in main (before the root check, so this is safe as any user): seeing that
        refusal proves main ran from a pipe; not seeing it from a script cut in half proves nothing runs until all of it arrived."""
        text = INSTALL.read_text()
        whole = sh(['bash', '-s', '--', '--edition', 'bogus'], data=text)
        self.assertEqual(whole.returncode, 1)
        self.assertIn('--edition is standard', whole.stderr)
        cut = sh(['bash', '-s', '--', '--edition', 'bogus'], data=text[:len(text) * 2 // 3])
        self.assertNotEqual(cut.returncode, 0)
        self.assertNotIn('--edition is standard', cut.stderr + cut.stdout, 'a download cut off half way must not start installing')
        self.assertNotIn('Installing packages', cut.stdout)

    def test_a_step_that_reads_its_input_cannot_eat_the_script(self):
        """The Dec 3 failure in small: a script piped to bash whose first step drains standard input. With the body in main and
        main's input at /dev/null (the installer's shape) the steps after it still run."""
        body = 'main() {\ncat >/dev/null\necho after-the-greedy-step\n}\n\nmain "$@" </dev/null; exit $?\n'
        self.assertIn('after-the-greedy-step', sh(['bash'], data=body).stdout)
        flat = 'cat >/dev/null\necho after-the-greedy-step\n'
        self.assertNotIn('after-the-greedy-step', sh(['bash'], data=flat).stdout, 'the old shape loses the rest, which is what this guards')

    def test_gateway_configuration_reads_nothing(self):
        spec = importlib.util.spec_from_file_location('configure_gateway_0570', ROOT / 'bin' / 'configure-gateway.py')
        cg = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cg)
        seen = {}
        real = cg.subprocess.run
        cg.subprocess.run = lambda cmd, **kw: seen.update(kw) or 'ran'
        try:
            self.assertEqual(cg.runner(['docker', 'compose', 'ps']), 'ran')
        finally:
            cg.subprocess.run = real
        self.assertIs(seen['stdin'], subprocess.DEVNULL)
        self.assertIn('run = live_runner(runner)', (ROOT / 'bin' / 'configure-gateway.py').read_text())
        self.assertIn('python3 bin/configure-gateway.py --timezone "$TZ_NAME" </dev/null', INSTALL.read_text())
        self.assertIn('stdin=subprocess.DEVNULL', (ROOT / 'integrations' / 'web' / 'setup_core.py').read_text())


def function_text(name):
    m = re.search(r'^%s\(\) \{.*?^\}$' % re.escape(name), INSTALL.read_text(), re.S | re.M)
    return m.group(0)


class LocalEditTests(unittest.TestCase):
    """settle_local_edits, taken from install.sh as written, against real repositories."""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        t = Path(self.td.name)
        self.up, self.box = t / 'upstream', t / 'box'
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@example.com',
                        GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@example.com')
        self.up.mkdir()
        self.git(self.up, 'init', '-q', '-b', 'main')
        (self.up / 'compose.private.yaml').write_text('services:\n  gw:\n    environment:\n      PROCURATOR_OWNER_ID: ${PROCURATOR_OWNER_ID:?set PROCURATOR_OWNER_ID in .env}\n      OTHER: 1\n')
        (self.up / 'notes.txt').write_text('one\n')
        (self.up / 'tool.sh').write_text('#!/bin/sh\necho hi\n')
        self.git(self.up, 'add', '-A')
        self.git(self.up, 'commit', '-qm', 'old release')
        self.git(t, 'clone', '-q', str(self.up), str(self.box))
        # the new release changes the compose file and tool.sh
        (self.up / 'compose.private.yaml').write_text('services:\n  gw:\n    environment:\n      # optional now\n      PROCURATOR_OWNER_ID: ${PROCURATOR_OWNER_ID:-}\n      OTHER: 1\n')
        (self.up / 'tool.sh').write_text('#!/bin/sh\necho hello\n')
        self.git(self.up, 'commit', '-qam', 'new release')
        self.git(self.box, 'fetch', '-q', 'origin', 'main')
        self.script = 'set -euo pipefail\nsay() { echo "==> $*"; }\n' + function_text('settle_local_edits') + '\nsettle_local_edits "$1" main\n'

    def git(self, cwd, *args):
        r = sh(['git'] + list(args), cwd=str(cwd), env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def settle(self):
        return sh(['bash', '-c', self.script, 'settle', str(self.box)], env=self.env)

    def pull(self):
        return sh(['git', 'pull', '-q', '--ff-only', 'origin', 'main'], cwd=str(self.box), env=self.env)

    def test_the_known_hand_fix_is_set_aside_and_the_update_applies(self):
        f = self.box / 'compose.private.yaml'
        f.write_text(f.read_text().replace(':?set PROCURATOR_OWNER_ID in .env}', ':-}'))       # the Dec 3 sed
        self.assertNotEqual(self.pull().returncode, 0, 'without the guard git refuses to update over the edit')
        r = self.settle()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('hand fix for the owner id', r.stdout)
        copies = list(self.box.glob('compose.private.yaml.edited-*'))
        self.assertEqual(len(copies), 1)
        self.assertIn('${PROCURATOR_OWNER_ID:-}', copies[0].read_text(), 'the edited file is kept')
        self.assertEqual(self.pull().returncode, 0)
        self.assertIn('# optional now', f.read_text())

    def test_another_edit_the_update_touches_stops_it_and_changes_nothing(self):
        (self.box / 'tool.sh').write_text('#!/bin/sh\necho mine\n')
        r = self.settle()
        self.assertEqual(r.returncode, 1)
        self.assertIn('tool.sh', r.stderr)
        self.assertIn('Keep a copy', r.stderr)
        self.assertIn('Nothing was changed', r.stderr)
        self.assertEqual((self.box / 'tool.sh').read_text(), '#!/bin/sh\necho mine\n')

    def test_a_compose_edit_beyond_the_owner_id_is_not_guessed_at(self):
        f = self.box / 'compose.private.yaml'
        f.write_text(f.read_text().replace('OTHER: 1', 'OTHER: 2'))
        r = self.settle()
        self.assertEqual(r.returncode, 1)
        self.assertIn('compose.private.yaml', r.stderr)
        self.assertEqual(list(self.box.glob('compose.private.yaml.edited-*')), [])
        self.assertIn('OTHER: 2', f.read_text())

    def test_edits_the_update_does_not_touch_and_mode_changes_are_left_alone(self):
        (self.box / 'notes.txt').write_text('mine\n')
        os.chmod(self.box / 'tool.sh', 0o755)          # the installer itself changes modes
        r = self.settle()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('notes.txt', r.stdout)
        self.assertNotIn('tool.sh', r.stdout + r.stderr)
        self.assertEqual(self.pull().returncode, 0)
        self.assertEqual((self.box / 'notes.txt').read_text(), 'mine\n')

    def test_a_clean_checkout_says_nothing(self):
        r = self.settle()
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, '', ''))

    def test_the_installer_calls_it_before_the_pull(self):
        text = INSTALL.read_text()
        self.assertLess(text.index('settle_local_edits "$DEST" "$BRANCH" || exit 1'), text.index('pull -q --ff-only origin "$BRANCH"'))
        self.assertLess(text.index('fetch -q origin "$BRANCH"'), text.index('settle_local_edits "$DEST" "$BRANCH" || exit 1'))


class ServerCommandTests(unittest.TestCase):
    def test_procurator_wrapper_and_commands(self):
        text = INSTALL.read_text()
        self.assertIn('cat > /usr/local/bin/procurator <<', text)
        self.assertIn('create it on the phone you will sign in with', text)
        a = (ROOT / 'bin' / 'assistant').read_text()
        for cmd in ('passkey-link)', 'setup-link)', 'machine)', 'version)'):
            self.assertIn(cmd, a)
        self.assertIn('exec python3 integrations/web/passkeys.py link "$@"', a)
        out = sh(['bash', str(ROOT / 'bin' / 'assistant'), 'help']).stdout
        self.assertIn('passkey-link', out)
        self.assertIn("machine add NAME 'KEY'", out)
        self.assertRegex(sh(['bash', str(ROOT / 'bin' / 'assistant'), 'version']).stdout, r'^PROCURATOR \d+\.\d+\.\d+')

    def test_enroll_browser_needs_only_the_relay(self):
        s = (ROOT / 'bin' / 'setup-builder.sh').read_text()
        first = s.index('[[ -f integrations/builder/build-relay.py ]] ||')
        worker = s.index('[[ -f integrations/builder/worker.py ]] ||')
        self.assertLess(first, s.index('if [[ "${1:-}" == "--enroll-browser" ]]'))
        self.assertGreater(worker, s.index('if [[ "${1:-}" == "--enroll-browser" ]]'), 'the worker is required only on the code-builder path')
        self.assertNotIn('integrations/builder/worker.py && -f', s)
        for f in ('install-mac.sh.in', 'install-wsl.sh.in'):
            self.assertIn("sudo procurator machine add $NAME '$PUB'", (ROOT / 'integrations' / 'browser-worker' / f).read_text(), f)


if __name__ == '__main__':
    unittest.main()
