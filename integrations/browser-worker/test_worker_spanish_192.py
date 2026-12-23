"""1.9.2: what the worker asks and shows on the computer itself, in Spanish when the computer's language is Spanish: adding it (join),
vault-pair, vault-import and the two pages. English is what it was. Nothing here talks to a server."""
import ast
import io
import re
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import browser_worker as W
import vault_import as VI

HERE = Path(__file__).resolve().parent
FILL = lambda p: W.page_words(p.replace('__TOP__', W.LOCAL_TOP)).replace('__STYLE__', W.LOCAL_STYLE)


class In:
    """The computer's language, for the length of a test."""
    def __init__(self, es):
        self.es = es

    def __enter__(self):
        self.was = list(W._LANG); W._LANG[:] = [self.es]

    def __exit__(self, *a):
        W._LANG[:] = self.was


class Language(unittest.TestCase):
    def ask(self, env, **sys):
        was = list(W._LANG); W._LANG.clear()
        try:
            with mock.patch.dict(W.os.environ, env, clear=True), mock.patch.object(W, 'MAC', sys.get('mac', False)), \
                 mock.patch.object(W.os.path, 'exists', lambda p: sys.get('wsl', False)), \
                 mock.patch.object(W.subprocess, 'run', lambda cmd, **k: subprocess.CompletedProcess(cmd, 0, sys.get('says', ''), '')):
                return W.spanish()
        finally:
            W._LANG[:] = was

    def test_the_installers_choice_then_the_computers_then_the_terminals(self):
        self.assertTrue(self.ask({'PROCURATOR_LANG': 'es', 'LANG': 'en_US.UTF-8'}))
        self.assertFalse(self.ask({'PROCURATOR_LANG': 'en', 'LANG': 'es_EC.UTF-8'}))
        self.assertTrue(self.ask({'LANG': 'en_US.UTF-8'}, mac=True, says='(\n    "es-419",\n    "en-US"\n)'))
        self.assertFalse(self.ask({'LANG': 'es_EC.UTF-8'}, mac=True, says='(\n    "en-US",\n    "es-419"\n)'))
        self.assertTrue(self.ask({}, wsl=True, says='es-MX\r\n'))
        self.assertFalse(self.ask({'LANG': 'es_EC.UTF-8'}, wsl=True, says='en-US\r\n'))
        self.assertTrue(self.ask({'LANG': 'es_EC.UTF-8'}))
        self.assertFalse(self.ask({}))


class Lines(unittest.TestCase):
    def used(self):
        """Every text given to tr() or TR(), read from the source."""
        out = set()
        for f in ('browser_worker.py', 'vault_import.py'):
            for n in ast.walk(ast.parse((HERE / f).read_text())):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ('tr', 'TR') and n.args:
                    for c in ast.walk(n.args[0]):
                        if isinstance(c, ast.Constant) and isinstance(c.value, str) and len(c.value) > 3 and not (isinstance(n.args[0], ast.IfExp) and c is getattr(n.args[0].test, 'comparators', [None])[0]):
                            out.add(c.value)
        return out - {'state', 'declined'}

    def test_every_line_has_its_spanish(self):
        used = self.used()
        self.assertGreater(len(used), 50)
        self.assertEqual(sorted(x for x in used if x not in W.ES), [])

    def test_the_same_data_in_the_same_order(self):
        for en, es in W.ES.items():
            self.assertEqual(re.findall(r'%[ds]', en), re.findall(r'%[ds]', es), en)
            self.assertNotEqual(en, es)
            self.assertEqual((en[:1] == ' ', en[-1:] == ' '), (es[:1] == ' ', es[-1:] == ' '), en)

    def test_why_an_entry_or_a_file_is_not_taken(self):
        for v in VI.FLAG_WORDS.values():
            self.assertIn(v, W.ES)
        plain = [m for m in re.findall(r"ImportError_\('((?:[^'\\]|\\.)*)'\)", (HERE / 'vault_import.py').read_text()) if '%' not in m]
        self.assertEqual([m for m in plain if m not in W.ES], [])

    def test_yes_is_yes(self):
        with In(False):
            self.assertTrue(W.says_yes(' Yes ')); self.assertFalse(W.says_yes('si')); self.assertFalse(W.says_yes('')); self.assertFalse(W.says_yes('y'))
            self.assertTrue(W.says_yes('', default=True)); self.assertTrue(W.says_yes('y', default=True)); self.assertFalse(W.says_yes('n', default=True)); self.assertFalse(W.says_yes('s', default=True))
        with In(True):
            for a in ('sí', 'Si', 'SÍ', 'yes'):
                self.assertTrue(W.says_yes(a), a)
            for a in ('', 'no', 's', 'n', 'siempre'):
                self.assertFalse(W.says_yes(a), a)
            self.assertTrue(W.says_yes('s', default=True)); self.assertFalse(W.says_yes('no', default=True))


class Join(unittest.TestCase):
    """The join line. 1.9.3: a line that does not work is explained and asked for again (Dec 22: it was asked for once)."""
    LINE = '203-0-113-10.sslip.io K7Q4-9MZD-2WXH'

    def run_join(self, es, answers, http=None, argv=()):
        asks, out, given = [], io.StringIO(), iter(answers)

        def ask(q):
            asks.append(q)
            try:
                return next(given)
            except StopIteration:
                raise EOFError
        def refuse(url, body=None, timeout=25):
            raise RuntimeError('no server in this test')
        with tempfile.TemporaryDirectory() as d:
            key = Path(d) / 'key'; Path(str(key) + '.pub').write_text('ssh-ed25519 AAAA test\n')
            with In(es), redirect_stdout(out), mock.patch.object(W, 'load_config', lambda: {'relay': ['ssh', '-i', str(key), 'root@not-joined.invalid']}), \
                    mock.patch.object(W, 'vault_machine', lambda: mock.Mock(pair_offer=lambda m, o: ('v', 'f' * 64))):
                rc = W.cmd_join(list(argv), ask=ask, wait=lambda s: None, http=http or refuse)
        return rc, asks, out.getvalue()

    def test_a_wrong_line_is_answered_in_the_computers_language(self):
        for es, asked, said in ((False, 'Paste the join line', 'That is not a join line'), (True, 'Pegue la línea del panel', 'Esa no es la línea del panel')):
            rc, asks, out = self.run_join(es, ['x'] * 9)
            self.assertEqual((rc, len(asks)), (1, 5))
            self.assertIn(asked, asks[0]); self.assertIn(said, out)

    def test_each_mistake_is_named_and_the_right_line_then_works(self):
        seen = []

        def http(url, body=None, timeout=25):
            seen.append((url, (body or {}).get('code')))
            if len(seen) == 1:
                raise RuntimeError('That join code is not the one on the dashboard (it may have expired). Check it and try again.')
            return {}                                      # past the line: the rest of joining has its own tests
        rc, asks, out = self.run_join(True, ['K7Q4-9MZD-2WXH', '203-0-113-10.sslip.io', 'mi servidor K7Q4', self.LINE.replace('2WXH', 'ZZZZ'), 'https://' + self.LINE], http=http)
        self.assertEqual((rc, len(asks)), (1, 5))
        for words in ('Eso es solo el código', 'Falta el código después', 'no parece correcta: mi', 'Ese código no es el del panel'):
            self.assertIn(words, out)
        self.assertEqual([c for _, c in seen], ['K7Q4-9MZD-ZZZZ', 'K7Q4-9MZD-2WXH'])
        self.assertTrue(seen[1][0].startswith('https://203-0-113-10.sslip.io/'))

    def test_it_stops_when_nobody_answers_or_the_server_says_wait(self):
        self.assertEqual(self.run_join(False, [])[:2][0], 1)
        rc, asks, out = self.run_join(False, [self.LINE] * 5, http=lambda *a, **k: (_ for _ in ()).throw(RuntimeError('Too many tries from this address. Wait an hour.')))
        self.assertEqual((rc, len(asks)), (1, 1)); self.assertIn('Wait an hour', out)
        rc, asks, out = self.run_join(False, [], argv=['K7Q4-9MZD-2WXH'])      # a line given on the command, wrong: asked for, not dropped
        self.assertEqual(len(asks), 1); self.assertIn('That is only the code', out)


class Pages(unittest.TestCase):
    NAMES = ('REVIEW_PAGE', 'IMPORT_PAGE2', 'PAIR_PAGE')

    def test_english_is_untouched(self):
        with In(False):
            for n in self.NAMES:
                self.assertEqual(FILL(getattr(W, n)), getattr(W, n).replace('__TOP__', W.LOCAL_TOP).replace('__STYLE__', W.LOCAL_STYLE))

    def test_every_piece_is_used_and_nothing_is_left_in_english(self):
        whole = ''.join(getattr(W, n).replace('__TOP__', W.LOCAL_TOP) for n in self.NAMES)
        self.assertEqual([en for en, _ in W.PAGE_ES if en not in whole], [])
        with In(True):
            for n in self.NAMES:
                page = FILL(getattr(W, n))
                self.assertIn('<html lang="es">', page)
                left = [t for t in re.findall(r">([^<>{}=;]{3,})<", page) if re.search(r'\b(the|your|you|this|and|open|approve|file|computer|passwords?|select|search|close)\b', t, re.I)]
                self.assertEqual(left, [], n)

    @unittest.skipUnless(shutil.which('node'), 'no node here')
    def test_the_pages_program_still_reads(self):
        with In(True), tempfile.TemporaryDirectory() as d:
            for n in self.NAMES:
                f = Path(d) / (n + '.js')
                f.write_text(re.search(r'<script>(.*)</script>', FILL(getattr(W, n)), re.S).group(1).replace('__TOKEN__', '"t"').replace('__WORDS__', '{}').replace('__DATA__', '{"rows":[],"summary":{}}'))
                r = subprocess.run(['node', '--check', str(f)], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, n + r.stderr[:300])

    def test_the_code_stands_out_in_both_languages(self):
        with In(True):
            self.assertIn("/C(?:ode|ódigo): ([A-Z0-9-]+)/", FILL(W.IMPORT_PAGE2))


class Words(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'no node here')
    def test_the_drivers_reader_and_press_rules(self):
        """signin_words.test.cjs needs no Chrome; it runs from here so that GitHub's Python job runs it too."""
        r = subprocess.run(['node', '--test', 'signin_words.test.cjs'], cwd=HERE, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, '\n'.join(re.findall(r'^not ok .*$', r.stdout, re.M)) or r.stderr[-800:])


class Installers(unittest.TestCase):
    def test_no_note_that_the_questions_are_in_english(self):
        for f in ('install-mac.sh.in', 'install-wsl.sh.in'):
            text = (HERE / f).read_text()
            self.assertNotIn('salen en inglés', text)
            self.assertIn('"$BASE/signin_words.cjs" "$BASE/signin_words.json"', text)


if __name__ == '__main__':
    unittest.main()
