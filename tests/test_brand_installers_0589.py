"""0.58.9: the installers open with PROCURATOR's name and, in the Mac package, its logo."""
import os
import re
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MACPKG = ROOT / 'integrations' / 'browser-worker' / 'macpkg'
INSTALL = (ROOT / 'bin' / 'install.sh').read_text()


def brand(env=None, lang='en', args="'Server setup' 'Instalación del servidor'"):
    pick = re.search(r'^pick\(\).*$', INSTALL, re.M).group(0)
    func = INSTALL[INSTALL.index('\nbrand() {'):INSTALL.index('\n}\n', INSTALL.index('\nbrand() {')) + 3]
    return subprocess.run(['bash', '-c', 'set -euo pipefail\nILANG=%s\n%s%s\nbrand %s' % (lang, pick, func, args)], capture_output=True, text=True, env={'PATH': os.environ['PATH'], **(env or {})}, check=True).stdout


class Server(unittest.TestCase):
    def test_the_name_and_what_the_window_does_in_plain_text_when_it_is_not_a_terminal(self):
        self.assertEqual(brand(), '\n  PROCURATOR\n  Server setup\n\n')
        self.assertEqual(brand(lang='es'), '\n  PROCURATOR\n  Instalación del servidor\n\n')

    @unittest.skipUnless(sys.platform == 'linux', 'util-linux script')
    def test_the_brands_amber_in_a_terminal(self):
        pick = re.search(r'^pick\(\).*$', INSTALL, re.M).group(0)
        func = INSTALL[INSTALL.index('\nbrand() {'):INSTALL.index('\n}\n', INSTALL.index('\nbrand() {')) + 3]
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        f = Path(d.name) / 'top.sh'
        f.write_text('%s%s\nbrand Installed Instalado\n' % (pick, func))
        try:
            out = subprocess.run(['script', '-qec', 'bash ' + str(f), '/dev/null'], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL).stdout
        except FileNotFoundError:
            self.skipTest('no script command')
        self.assertIn('\033[1mPROCURATOR\033[0m', out)
        self.assertIn('\033[38;5;214mInstalled\033[0m', out)

    def test_it_is_shown_once_at_the_start_and_at_the_end(self):
        self.assertEqual(INSTALL.count('brand "Server setup'), 2, 'with the language question, or before the first check')
        self.assertIn('[[ $BRANDED -eq 1 ]] || brand "Server setup"', INSTALL)
        self.assertEqual(INSTALL.count('brand "Installed" "Instalado"'), 2)


class Mac(unittest.TestCase):
    def test_the_package_shows_the_logo_on_a_light_and_on_a_dark_mac(self):
        build = (MACPKG / 'build-mac-pkg.sh').read_text()
        for tag, name in (('background', 'background.png'), ('background-darkAqua', 'background-dark.png')):
            self.assertIn('<%s file="%s" mime-type="image/png" alignment="bottomleft" scaling="none"/>' % (tag, name), build)
            head = (MACPKG / 'resources' / name).read_bytes()[:26]
            self.assertEqual(head[:8], b'\x89PNG\r\n\x1a\n')
            self.assertEqual(struct.unpack('>II', head[16:24]), (300, 300))
            self.assertEqual(head[25], 6, 'a transparent ground')

    def test_its_screens_can_be_read_on_both(self):
        for lang in ('en', 'es'):
            for n in ('welcome', 'conclusion'):
                s = (MACPKG / 'resources' / (lang + '.lproj') / (n + '.html')).read_text()
                self.assertIn('color-scheme:light dark', s)
                self.assertIn('@media (prefers-color-scheme:dark){body{color:#D9DEE8}', s)
                self.assertIn('<html lang="%s">' % lang, s)

    def test_the_windows_that_follow(self):
        self.assertIn("printf '\\n  %sPROCURATOR%s\\n'", (MACPKG / 'setup-procurator.command').read_text())
        self.assertIn("Write-Host '  PROCURATOR'", (MACPKG.parent / 'winpkg' / 'procurator-windows.ps1.in').read_text())


class Relay(unittest.TestCase):
    def test_its_page_is_whole_in_itself(self):
        sys.path.insert(0, str(ROOT / 'integrations' / 'oauth-relay'))
        try:
            import relay
        finally:
            sys.path.pop(0)
        page = relay.PAGE % 'Not found.'
        self.assertIn('Not found.', page)
        self.assertIn('viewBox="0 0 761 761"', page, 'the logo')
        self.assertIsNone(re.search(r'(src|href)=|url\(|@import', page), 'the relay serves no files and its policy allows none')
        self.assertEqual((ROOT / 'integrations' / 'oauth-relay' / 'mark.svg').read_bytes(), (ROOT / 'integrations' / 'web' / 'assets' / 'procurator-mark.svg').read_bytes())


if __name__ == '__main__':
    unittest.main()
