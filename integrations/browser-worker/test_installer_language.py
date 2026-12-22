"""web 0.58.8: the Mac and Windows installers speak the computer's language (English or Spanish), and one key or --lang switches it.

Run here: the installers' own language lines with stand-ins for macOS `defaults` and Windows PowerShell. Read here: every line that a
person sees is written in both languages. The Windows file is parsed by PowerShell where there is one (GitHub's runners have it);
nothing here runs an installer whole."""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAC, WSL, PS1 = HERE / 'install-mac.sh.in', HERE / 'install-wsl.sh.in', HERE / 'winpkg' / 'procurator-windows.ps1.in'
SPANISH = re.compile(r'[áéíóúñ¿¡]|\b(el|la|los|las|de|del|una?|su|en|esta|para|ya|no|con|y|se|o|desde)\b', re.I)


def lang_block(path):
    return re.search(r'^if \[ "\$\{1:-\}" = "--lang" \].*?^p\(\) \{[^\n]*\n', path.read_text(), re.S | re.M).group(0)


class ShellInstallers(unittest.TestCase):
    def language(self, path, args=(), system='', env=None):
        """What the installer's language lines settle on, on a computer whose own language is `system`."""
        with tempfile.TemporaryDirectory() as d:
            for name, text in (('defaults', '(\n    "%s",\n    "fr-US"\n)' % system), ('powershell.exe', system + '\r')):
                f = Path(d) / name
                f.write_text('#!/bin/bash\n' + ("cat <<'X'\n%s\nX\n" % text if system else 'exit 1\n'))
                f.chmod(0o755)
            script = 'set -euo pipefail\n' + lang_block(path) + 'p "english" "español"\necho "left:$#:${1:-}"\n'
            e = {'PATH': d + ':/usr/bin:/bin', 'HOME': d, **(env or {})}
            r = subprocess.run(['bash', '-c', script, 'x', *args], env=e, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            return r.stdout.split('\n')[:2]

    def test_the_computers_language_then_the_choice(self):
        for path in (MAC, WSL):
            with self.subTest(path.name):
                self.assertEqual(self.language(path, system='es-EC'), ['español', 'left:0:'])
                self.assertEqual(self.language(path, system='es-419'), ['español', 'left:0:'])
                self.assertEqual(self.language(path, system='en-US'), ['english', 'left:0:'])
                self.assertEqual(self.language(path, system='pt-BR'), ['english', 'left:0:'])
                self.assertEqual(self.language(path, system='en-US', args=['--lang', 'es']), ['español', 'left:0:'])
                self.assertEqual(self.language(path, system='es-MX', args=['--lang', 'en', '--remove']), ['english', 'left:1:--remove'])
                self.assertEqual(self.language(path, system='es-MX', env={'PROCURATOR_LANG': 'en'}), ['english', 'left:0:'])
                self.assertEqual(self.language(path, env={'LANG': 'es_EC.UTF-8'}), ['español', 'left:0:'], 'no answer from the system: the terminal')
                self.assertEqual(self.language(path), ['english', 'left:0:'])

    def test_every_line_a_person_reads_is_written_twice(self):
        for path in (MAC, WSL, HERE / 'macpkg' / 'setup-procurator.command'):
            text = path.read_text().replace('\\\n', ' ')
            pairs = re.findall(r'(?<![\w-])p "((?:[^"\\]|\\.)*)"\s+"((?:[^"\\]|\\.)*)"', text)
            self.assertEqual(len(pairs), len(re.findall(r'(?<![\w-])p "', text)), path.name + ': a p with one text')
            self.assertGreaterEqual(len(pairs), 5)
            for en, es in pairs:
                self.assertNotEqual(en, es)
                self.assertRegex(es, SPANISH, es)
                self.assertEqual(sorted(re.findall(r'\$\{?\w+', en)), sorted(re.findall(r'\$\{?\w+', es)), 'the same data in both: ' + en)
            # an echo that is left prints only a command or versions
            for line in re.findall(r'^\s*echo "([^"\n]*)"', text, re.M):
                self.assertRegex(line, r'^(\s*(sudo |bash |\$ENROLL|\$\()|deb |\\\$|\s*$)', path.name)


class WindowsFile(unittest.TestCase):
    def test_every_message_is_written_twice(self):
        text = PS1.read_text()
        lines = [l.strip() for l in text.split('\n') if re.search(r'(^|[{;] ?)(Say|Stop-Setup) ', l.strip())]
        self.assertGreater(len(lines), 18)
        for l in lines:
            call = re.search(r'(?:Say|Stop-Setup) (.*)', l).group(1)
            parts = re.findall(r"\((?:'(?:[^']|'')*'|[^()'])*\)|'(?:[^']|'')*'", call)
            self.assertGreaterEqual(len(parts), 2, l)

    def test_the_language_reaches_ubuntu_and_the_administrator_window(self):
        text = PS1.read_text()
        self.assertEqual(text.count("('PROCURATOR_LANG=' + $L)"), 2)
        self.assertIn("'\" elevated ' + $L + '\"'", text)

    @unittest.skipUnless(shutil.which('pwsh'), 'no PowerShell on this machine')
    def test_powershell_reads_it(self):
        for f in (PS1, HERE / 'dist' / 'PROCURATOR-for-Windows.cmd'):
            body = f.read_text(encoding='utf8')
            with tempfile.TemporaryDirectory() as d:
                part = Path(d) / 'part.ps1'
                part.write_text(body[body.index('#PS1START'):], encoding='utf8')
                r = subprocess.run(['pwsh', '-NoProfile', '-Command', "$e=$null;$t=$null;[void][System.Management.Automation.Language.Parser]::ParseFile('%s',[ref]$t,[ref]$e);"
                                    "$e | ForEach-Object { $_.ToString() }; exit $e.Count" % part], capture_output=True, text=True, timeout=120)
                self.assertEqual((r.returncode, r.stdout.strip()), (0, ''), f.name)


class MacPackage(unittest.TestCase):
    def test_both_languages_have_both_screens(self):
        res = HERE / 'macpkg' / 'resources'
        for n in ('welcome.html', 'conclusion.html'):
            self.assertFalse((res / n).exists(), 'a screen outside the .lproj folders would be shown in every language')
            for lang in ('en', 'es'):
                self.assertIn('Set Up PROCURATOR' if n == 'conclusion.html' else 'Google Chrome', (res / (lang + '.lproj') / n).read_text())

    def test_the_setup_window(self):
        f = HERE / 'macpkg' / 'setup-procurator.command'
        self.assertEqual(subprocess.run(['bash', '-n', str(f)]).returncode, 0)
        self.assertTrue(os.access(f, os.X_OK))
        text = f.read_text()
        self.assertIn('export PROCURATOR_LANG="$L"', text)
        self.assertLess(text.index('export PROCURATOR_LANG="$L"'), text.index('bash "$R/worker/install-procurator-browser-mac.sh"'))


if __name__ == '__main__':
    unittest.main()
