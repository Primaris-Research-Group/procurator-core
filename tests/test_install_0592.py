"""0.59.2: what the first tester install (Dec 22) asked of the server installer.

  6. an add-on that does not take the new release is found before anything changes, not halfway through
 12. the warning about the setup link stands above the link and its QR code
 13. a new setup link comes with its QR code too
 15. two installers never run at once, and lines pasted twice do not answer the last question
 16. the private-state lines speak the installer's language

The functions are taken from install.sh as written; the installer itself is run only up to its first checks."""
import json
import os
import pty
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / 'bin' / 'install.sh'


def function_text(name):
    return re.search(r'^%s\(\) \{.*?^\}$' % re.escape(name), INSTALL.read_text(), re.S | re.M).group(0)


def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=60, **kw)


class AddonsFit(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.box = Path(td.name) / 'box'
        web = self.box / 'integrations' / 'web'
        (web / 'addons').mkdir(parents=True)
        shutil.copy(ROOT / 'integrations' / 'web' / 'addons.py', web / 'addons.py')
        self.addon = web / 'addons' / 'x.json'
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@example.com', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@example.com')
        self.git = lambda *a: self.assertEqual(sh(['git', '-C', str(self.box), *a], env=env).returncode, 0, a)
        self.git('init', '-q', '-b', 'main')

    def release(self, version):
        (self.box / 'RELEASE.json').write_text(json.dumps({'version': version}))
        self.git('add', 'RELEASE.json')
        self.git('commit', '-qm', version)

    def ask(self):
        r = sh(['bash', '-c', 'set -euo pipefail\n' + function_text('addons_that_do_not_fit') + '\naddons_that_do_not_fit "$1" HEAD', 'x', str(self.box)])
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_only_an_addon_that_does_not_take_the_new_release_is_named(self):
        self.release('0.60.0')
        self.assertEqual(self.ask(), '', 'no add-on on this server')
        self.addon.write_text(json.dumps({'title': 'PROCURATOR-X: code builds', 'requires': {'core': '>=0.59.0 <0.60.0', 'layer_api': 1}}))
        self.assertEqual(self.ask().split('\t'), ['PROCURATOR-X', '>=0.59.0 <0.60.0', '0.60.0'])
        self.release('0.59.2')
        self.assertEqual(self.ask(), '')

    def test_what_it_cannot_read_never_blocks_an_upgrade(self):
        self.addon.write_text('{not json')
        self.release('0.60.0')
        self.assertEqual(self.ask(), '')

    def test_it_is_asked_before_anything_changes(self):
        text = INSTALL.read_text()
        block = text[text.index('"Actualizando el código en $DEST"'):]
        order = [block.index(x) for x in ('fetch -q origin "$BRANCH"', 'addons_that_do_not_fit "$DEST"', 'checkout -q -- integrations/web-plugin/addons.mjs', 'settle_local_edits "$DEST" "$BRANCH" ||', 'pull -q --ff-only')]
        self.assertEqual(order, sorted(order))
        # stopped at a file edited by hand: the add-on's generated files go back in place, so "nothing was changed" is true
        self.assertIn('settle_local_edits "$DEST" "$BRANCH" || { (cd "$DEST" && regenerate_addons) || true; exit 1; }', text)


class TheLink(unittest.TestCase):
    LINK = 'https://203-0-113-10.sslip.io/assistant/dashboard/setup/' + 'T' * 43

    def show(self, lang):
        pre = 'ILANG=%s; DEST=%s\npick() { if [[ "$ILANG" == es ]]; then printf "%%s" "${2:-$1}"; else printf "%%s" "$1"; fi; }\ntell() { printf "%%s\\n" "$(pick "$@")"; }\n' % (lang, ROOT)
        text = INSTALL.read_text()
        fn = re.search(r'^show_link\(\) \{.*?^\}$', text, re.S | re.M).group(0)
        r = sh(['bash', '-c', pre + fn + '\nshow_link "$1"', 'x', self.LINK])
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_the_warning_comes_first_and_the_code_is_there(self):
        for lang, warn, scan in (('en', 'becomes the owner of this server', 'Scan the code'), ('es', 'será el propietario de este servidor', 'Escanee el código')):
            out = self.show(lang)
            self.assertLess(out.index(warn), out.index(self.LINK))
            self.assertLess(out.index(self.LINK), out.index(scan))
            self.assertGreater(out.count('█') + out.count('▀') + out.count('▄'), 200, 'the QR code')
            self.assertIn('sudo procurator setup-link', out)

    def test_both_ways_to_a_link_use_it(self):
        text = INSTALL.read_text()
        self.assertEqual(len(re.findall(r'^\s+show_link "\$LINK"', text, re.M)), 2)
        self.assertEqual(text.count('qr.terminal('), 1)


class OneAtATime(unittest.TestCase):
    @unittest.skipUnless(os.geteuid() == 0 and shutil.which('flock'), 'the installer runs as root')
    def test_a_second_installer_stops_and_does_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            lock = Path(d) / 'lock'
            with open(lock, 'w') as f:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX)
                for args, want in ((['--lang', 'es'], 'ya está trabajando en este servidor'), (['--lang', 'en'], 'already running on this server')):
                    r = sh(['bash', str(INSTALL), '--local', *args], env=dict(os.environ, PROCURATOR_INSTALL_LOCK=str(lock)))
                    self.assertEqual(r.returncode, 1)
                    self.assertIn(want, r.stderr)
                    self.assertNotIn('==>', r.stdout)

    def test_lines_pasted_twice_do_not_answer_the_last_question(self):
        text = INSTALL.read_text()
        a = text.index('  EXTRA=0\n')
        block = text[a:text.index("  printf '\\n%s '", a)]
        script = 'set -euo pipefail\nsay() { echo "SAID $1"; }\n' + 'sleep 1\n' + block + 'printf "ASK "; read -r -t 5 CHOICE </dev/tty || true; echo "GOT[$CHOICE]"\n'
        pid, fd = pty.fork()
        if pid == 0:
            os.execvp('bash', ['bash', '-c', script])
        os.write(fd, b'curl -fsSL https://example.com/install.sh -o install.sh\nsudo bash install.sh --lang es\n')
        out, sent, end = b'', False, time.time() + 15
        while time.time() < end:
            if select.select([fd], [], [], 0.3)[0]:
                try:
                    b = os.read(fd, 4096)
                except OSError:
                    break
                if not b:
                    break
                out += b
            if b'ASK ' in out and not sent:
                os.write(fd, b't\n')
                sent = True
        os.waitpid(pid, 0)
        self.assertIn(b'were ignored (2)', out)
        self.assertIn(b'GOT[t]', out)


class PrivateState(unittest.TestCase):
    def test_it_speaks_the_installers_language(self):
        for lang, want, never in (('es', 'Se crearon los datos privados', 'Private .env'), ('en', 'Private .env and state created', 'Se crearon')):
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / 'bin').mkdir()
                shutil.copy(ROOT / 'bin' / 'initialize.py', Path(d) / 'bin')
                r = sh([sys.executable, str(Path(d) / 'bin' / 'initialize.py')], env=dict(os.environ, PROCURATOR_LANG=lang))
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn(want, r.stdout)
                self.assertNotIn(never, r.stdout)
                token = re.search(r'TOKEN=(\w+)', (Path(d) / '.env').read_text()).group(1)
                self.assertNotIn(token, r.stdout)
        self.assertIn('PROCURATOR_LANG="$ILANG" python3 bin/initialize.py', INSTALL.read_text())


if __name__ == '__main__':
    unittest.main()
