"""0.58.8: the server installer asks English or Español first and goes on in it; --lang skips the question; the box keeps the choice.

The installer is never run past its argument check here (the fresh-install gate runs it whole, in English and with --lang es)."""
import json
import os
import pty
import re
import select
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / 'bin' / 'install.sh'
WEB = ROOT / 'integrations' / 'web'
sys.path.insert(0, str(WEB))


def in_a_terminal(args, typed=None, env=None):
    """The installer on a terminal of its own; --edition bogus stops it at the first check, after the language question."""
    pid, fd = pty.fork()
    if pid == 0:
        os.environ.update(env or {})
        os.execvp('bash', ['bash', str(INSTALL), *args])
    out, sent, end = b'', typed is None, time.time() + 20
    while time.time() < end:
        r, _, _ = select.select([fd], [], [], 0.3)
        if r:
            try:
                b = os.read(fd, 4096)
            except OSError:
                break
            if not b:
                break
            out += b
        if not sent and b'pulse Enter: ' in out:
            os.write(fd, typed.encode() + b'\n')
            sent = True
    os.waitpid(pid, 0)
    return out.decode()


class TheQuestion(unittest.TestCase):
    def test_asked_first_and_followed(self):
        if os.geteuid() != 0:                    # it installs as root only: anyone else is not asked, just refused
            out = in_a_terminal(['--edition', 'bogus'])
            self.assertNotIn('1) English', out)
            self.assertIn('--edition is standard', out)
            return
        es = in_a_terminal(['--edition', 'bogus'], '2')
        self.assertIn('2) Español', es)
        self.assertIn('ALTO:', es)
        self.assertIn('--edition es standard', es)
        en = in_a_terminal(['--edition', 'bogus'], '1')
        self.assertIn('--edition is standard', en)

    def test_lang_skips_it(self):
        for args, want in ((['--lang', 'es'], '--edition es standard'), (['--lang=español'], '--edition es standard'), (['--lang', 'es-EC'], '--edition es standard'), (['--lang', 'en'], '--edition is standard')):
            out = in_a_terminal([*args, '--edition', 'bogus'])
            self.assertNotIn('1) English', out, args)
            self.assertIn(want, out, args)
        self.assertIn('--lang is es', in_a_terminal(['--lang', 'fr']))

    def test_with_nobody_to_ask_it_goes_on_in_english(self):
        r = subprocess.run(['bash', '-s', '--', '--edition', 'bogus'], input=INSTALL.read_text(), capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 1)
        self.assertNotIn('Español', r.stdout)
        self.assertIn('--edition is standard', r.stderr)


class TheWrongComputer(unittest.TestCase):
    def test_on_a_mac_it_says_where_to_run_it_and_does_nothing(self):
        """Dec 21: the two lines were pasted into the Mac's own Terminal and stopped with "bad substitution". uname is a stand-in here."""
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'uname').write_text('#!/bin/sh\necho Darwin\n')
            (Path(d) / 'uname').chmod(0o755)
            env = dict(os.environ, PATH=d + ':' + os.environ['PATH'])
            for args in ([], ['--lang', 'es'], ['--repo', 'https://example.com/x.git', '--lang', 'es']):
                r = subprocess.run(['bash', str(INSTALL), *args], env=env, capture_output=True, text=True, timeout=30)
                self.assertEqual((r.returncode, r.stdout), (1, ''))
                self.assertIn('Nothing was changed here.', r.stderr)
                self.assertIn('Abra la consola de su servidor', r.stderr)
                self.assertNotIn('==>', r.stderr)

    def test_nothing_newer_than_the_macs_bash_comes_before_it(self):
        """macOS has bash 3.2: what runs before the check (function bodies are only read) must not use later syntax."""
        text = INSTALL.read_text()
        before = text[text.index('main() {'):text.index('RELEASE_PUBKEY=""')]
        self.assertIn('case "$(uname -s)" in', before)
        self.assertNotRegex(before, r',,\}|\^\^\}|declare -A|mapfile|readarray|&>>')


class TheWords(unittest.TestCase):
    def test_every_message_is_written_twice(self):
        text = INSTALL.read_text().replace('\\\n', ' ')
        n = 0
        for m in re.finditer(r'(?<![\w-])(say|fail|tell) "((?:[^"\\]|\\.)*)"([^\n]*)', text):
            if 'Español' in m.group(2):
                continue
            n += 1
            es = re.match(r'\s+"((?:[^"\\]|\\.)*)"', m.group(3))
            self.assertIsNotNone(es, 'no Spanish: ' + m.group(2)[:90])
            self.assertNotEqual(es.group(1), m.group(2))
            data = lambda s: sorted(re.findall(r'\$\{?[A-Za-z_]+', s))
            self.assertEqual(data(m.group(2)), data(es.group(1)), 'the same data in both: ' + m.group(2)[:90])
        self.assertGreater(n, 55)
        self.assertEqual(text.count('  Falta un paso — abra el enlace de abajo en su navegador.'), 1)

    def test_the_last_lines_the_gate_looks_for(self):
        text = INSTALL.read_text()
        self.assertIn('tell "Server commands: sudo procurator help', text)
        self.assertIn('"Comandos del servidor: sudo procurator help', text)


class TheBoxKeepsIt(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.d = Path(self.td.name)
        import i18n
        self.i18n = i18n
        old = (i18n.LANG_FILE, i18n.OWNER_FILE, os.environ.pop('PROCURATOR_LANGUAGE', None))
        i18n.LANG_FILE, i18n.OWNER_FILE = self.d / 'language', self.d / 'owner.json'

        def back():
            i18n.LANG_FILE, i18n.OWNER_FILE = old[0], old[1]
            i18n._cache['at'] = None
            os.environ.pop('PROCURATOR_LANGUAGE', None)
            if old[2] is not None:
                os.environ['PROCURATOR_LANGUAGE'] = old[2]
        self.addCleanup(back)

    def test_the_installers_choice_is_the_starting_language(self):
        i18n = self.i18n
        self.assertEqual((i18n.language(), i18n.installer_language()), ('en', None))
        os.environ['PROCURATOR_LANGUAGE'] = 'es'                    # instance.env, read by the web broker's unit
        self.assertEqual(i18n.language(), 'es')
        i18n.OWNER_FILE.write_text('{"language": "en"}')            # what the owner has since chosen wins
        self.assertEqual(i18n.language(), 'en')
        unit = (WEB / 'procurator-web.service').read_text()
        self.assertIn('EnvironmentFile=-/etc/procurator/instance.env', unit)
        text = INSTALL.read_text()
        self.assertIn('echo "PROCURATOR_LANGUAGE=${ILANG}"', text)
        self.assertRegex(text, r"KEEP=\$\(grep -E '[^']*\|LANGUAGE\)")

    def test_an_owner_who_never_touched_the_page_gets_the_installers_language(self):
        import setup_wizard as W
        self.assertEqual(W.Wizard.box_language(), '')
        os.environ['PROCURATOR_LANGUAGE'] = 'es'
        self.assertEqual(W.Wizard.box_language(), 'es')

    def test_procurator_language(self):
        import language_cli as L
        db = self.d / 'browser.sqlite3'
        con = sqlite3.connect(db)
        con.execute('CREATE TABLE owner_settings(key TEXT PRIMARY KEY,value TEXT)')
        con.execute("INSERT INTO owner_settings VALUES('site_policy','{}'),('language','en')")
        con.commit(); con.close()
        self.i18n.OWNER_FILE.write_text(json.dumps({'schema': 2, 'name': 'Ana', 'language': 'en', 'channels': [{'type': 'telegram', 'id': '5'}]}))
        os.chmod(self.i18n.OWNER_FILE, 0o640)
        self.assertEqual(L.save('español', db=db), 'es')
        con = sqlite3.connect(db)
        self.assertEqual(dict(con.execute('SELECT key,value FROM owner_settings')), {'site_policy': '{}', 'language': 'es'})
        con.close()
        d = json.loads(self.i18n.OWNER_FILE.read_text())
        self.assertEqual((d['language'], d['name'], d['channels']), ('es', 'Ana', [{'type': 'telegram', 'id': '5'}]))
        self.assertEqual(self.i18n.OWNER_FILE.stat().st_mode & 0o777, 0o640)
        self.assertEqual(self.i18n.LANG_FILE.read_text().strip(), 'es')
        with self.assertRaises(ValueError):
            L.save('fr', db=db)
        self.assertEqual(L.DB.name, 'browser.sqlite3')
        self.assertIn("Broker(STATE/'browser.sqlite3')", (WEB / 'broker.py').read_text(), 'the database the broker opens')
        self.assertIn('language|idioma)', (ROOT / 'bin' / 'assistant').read_text())


class TheTerminalSetup(unittest.TestCase):
    def test_every_sentence_is_written_twice(self):
        src = (ROOT / 'bin' / 'connect-accounts.py').read_text()
        body = src[src.index('def main('):]
        self.assertEqual(re.findall(r"(?:print|SystemExit|ask)\((?:'|\")\s*[A-Za-z\\]", body), [])
        pairs = re.findall(r"""\bt\((?:'((?:[^'\\]|\\.)*)'),\s*(?:'((?:[^'\\]|\\.)*)')\)""", src)
        self.assertGreater(len(pairs), 22)
        for en, es in pairs:
            self.assertNotEqual(es, en)
            self.assertEqual(en.count('%s'), es.count('%s'))

    def test_its_errors(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('connect_accounts_0588', ROOT / 'bin' / 'connect-accounts.py')
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        m.LANG[0] = 'es'
        try:
            m.core.verify_bot('nope')
        except m.core.SetupError as e:
            self.assertTrue(m.why(e).startswith('Eso no parece el token de un bot.'))


if __name__ == '__main__':
    unittest.main()
