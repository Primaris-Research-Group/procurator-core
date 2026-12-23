"""0.58.8: the box's pages in the owner's language (page_i18n.py), and the setup's errors. What must hold: only words change; what a
page sends, its ids, addresses, scripts and data do not; an English page is byte for byte what the code built."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault('PROCURATOR_NO_KEYS', '1')
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dashboard_assets as A
import dashboard_passkeys as DP
import dashboard_phone as DPH
import dashboard_routines as DRT
import dashboard_setup as DSU
import dashboard_vault as DV
import i18n
import page_i18n as P
import setup_core as C
import setup_wizard as W

HERE = Path(__file__).resolve().parent
CAT = json.loads((HERE / 'i18n' / 'pages_es.json').read_text(encoding='utf8'))
TOK = 'T' * 43


def skeleton(body):
    """Every tag of a page with the words a person reads taken out (the attributes page_i18n may translate)."""
    out = []
    for m in P.TOKEN.finditer(body):
        t = m.group(0)
        if t.startswith('<'):
            t = t[:t.index('>') + 1] if m.group(1) and m.group(1).lower() == 'script' else t
            out.append(re.sub(r'(<option\b[^>]*?) value="[^"]*">', r'\1>', P.ATTR.sub(lambda q: q.group(1) + '""', t)).replace('lang="es"', 'lang="en"'))
    return out


class Engine(unittest.TestCase):
    def setUp(self):
        self.p = P.Pages([{'text': {'Save': 'Guardar', 'never': 'nunca', 'Main model': 'Modelo principal', 'Delete it?': '¿Borrarlo?'},
                           'patterns': [['added {when} · last used {used}', 'añadida {when} · último uso {used}'], ['{n} days', '{n} días']],
                           'html': [['Press <b>Save</b> now', 'Pulse <b>Guardar</b> ahora']], 'js': {'Saved.': 'Guardado.', "It's done": "Ya 'está'"}}])

    def test_words_only(self):
        page = ('<html lang="en"><p id="Save" class="Save"> Save </p><a href="/Save" title="Save" data-post="/Save" data-body=\'{"a":"Save"}\' data-confirm="Delete it?">Save</a>'
                '<code>Save</code><pre>Save</pre><textarea>Save</textarea><input name="Save" value="Save" placeholder="Save"><!-- Save --><style>Save</style>')
        self.assertEqual(self.p.page(page), (
            '<html lang="es"><p id="Save" class="Save"> Guardar </p><a href="/Save" title="Guardar" data-post="/Save" data-body=\'{"a":"Save"}\' data-confirm="¿Borrarlo?">Guardar</a>'
            '<code>Save</code><pre>Save</pre><textarea>Save</textarea><input name="Save" value="Save" placeholder="Guardar"><!-- Save --><style>Save</style>'))

    def test_an_option_sends_what_it_sent(self):
        self.assertEqual(self.p.page('<option>Main model</option><option value="m">Main model</option><option selected>opus</option>'),
                         '<option value="Main model">Modelo principal</option><option value="m">Modelo principal</option><option selected>opus</option>')

    def test_placeholders_hold_data(self):
        self.assertEqual(self.p.page('<i>added Dec 1 · last used never</i>'), '<i>añadida 1 dic · último uso nunca</i>')
        self.assertEqual(self.p.page('<i>Mon Dec 21, 7:05 PM</i><i>Dec 1, 2026</i><i>May 5 trip</i>'), '<i>lun 21 dic, 7:05 PM</i><i>1 dic 2026</i><i>May 5 trip</i>')
        self.assertEqual(self.p.page('<i>30 days</i><i>My plan for 30 days</i>'), '<i>30 días</i><i>My plan for 30 days</i>', '{n} is a number: the end of a sentence of the owner is not ours')
        self.assertEqual(self.p.page('<i>added &lt;b&gt; · last used &amp;x</i>'), '<i>añadida &lt;b&gt; · último uso &amp;x</i>', 'what was escaped stays escaped')

    def test_scripts(self):
        got = self.p.page('<script nonce="Saved.">say("Saved.");say(\'Saved.\');x=Saved;say("It\'s done")</script>')
        self.assertEqual(got, '<script nonce="Saved.">say("Guardado.");say(\'Guardado.\');x=Saved;say("Ya \'está\'")</script>')

    def test_a_long_text_is_data_and_costs_nothing(self):
        import time
        t = time.perf_counter()
        body = '<p>' + 'added a · last used b · ' * 4000 + '</p>'
        self.assertEqual(self.p.page(body), body)
        self.assertLess(time.perf_counter() - t, 1)


class Pages(unittest.TestCase):
    def pages(self):
        yield '<html lang="en">' + ''.join(DP.passkey_page(k, TOK, on_file=[{'label': 'My phone', 'created': 1.7e9}], link='https://x.example.com/a')[1] for k in ('signin', 'enroll', 'add'))
        yield DP.passkey_page('signin', on_file=[])[1]
        import dashboard
        yield dashboard.signed_out_page('/vault')
        yield dashboard.login_page('/assistant/dashboard/login/' + TOK)
        yield dashboard.message_page('Not found.')

    def test_english_is_byte_for_byte(self):
        for b in self.pages():
            self.assertIs(P.page(b, 'en'), b)
        self.assertIs(P.answer('{"ok": false, "error": "Not found."}', 'en').__class__, str)

    def test_only_words_change(self):
        for b in self.pages():
            es = P.page(b, 'es')
            self.assertNotEqual(es, b)
            strip = lambda x: [t.replace('Mi teléfono', 'My phone').replace('Respaldo', 'Backup') for t in skeleton(x)]
            self.assertEqual(strip(es), strip(b))

    def test_the_passkey_page_has_no_english_left(self):
        """What a new Spanish owner meets in the first ten minutes: every sentence of the enroll, sign-in and plain pages."""
        cat = P.pages('es')
        for b in self.pages():
            for en, _es in cat.html:
                b = b.replace(en, '')
            for m in P.TOKEN.finditer(b):
                t = m.group(0)
                if not t.startswith('<') and P.WORD.search(t):
                    k = cat.key(P._html.unescape(t))
                    if k not in ('My phone', 'Chrome', 'PROCURATOR'):
                        self.assertIsNotNone(cat.phrase(k), k)

    @unittest.skipUnless(shutil.which('node'), 'no node')
    def test_every_script_still_parses(self):
        for name, js in (('assets', A.JS), ('passkeys', DP.JS), ('vault', DV.JS), ('routines', DRT.JS), ('setup', DSU.JS), ('phone', DPH.JS)):
            with tempfile.TemporaryDirectory() as d:
                f = Path(d) / 'a.js'
                f.write_text(P.pages('es').script(js))
                r = subprocess.run(['node', '--check', str(f)], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, name + ': ' + r.stderr[:300])
        got = P.pages('es').script(DP.JS)
        self.assertIn('Llave de acceso guardada.', got)
        for literal in ("'/passkey/enroll/begin'", "'/passkey/signin/finish'", "e.name==='NotAllowedError'", '/not enrolled here/i'):
            self.assertIn(literal, got)

    def test_answers(self):
        body = json.dumps({'ok': False, 'error': 'That passkey is not enrolled here (or was revoked).', 'code': 'Save', 'n': 1})
        d = json.loads(P.answer(body, 'es'))
        self.assertEqual(d['error'], 'Esa llave de acceso no está registrada aquí (o fue revocada).')
        self.assertEqual(d['error_en'], 'That passkey is not enrolled here (or was revoked).', "the page's script decides by the English words")
        self.assertEqual((d['code'], d['n'], d['ok']), ('Save', 1, False))
        self.assertEqual(P.answer('{"ok": true, "label": "Save"}', 'es'), '{"ok": true, "label": "Save"}')
        self.assertIn('Necesita su atención', json.loads(P.answer(json.dumps({'attention_html': '<h2>Needs your attention</h2>'}), 'es'))['attention_html'])

    def test_the_catalogue(self):
        for k in ('text', 'js'):
            for en, es in CAT[k].items():
                self.assertTrue(es.strip(), en)
                self.assertNotIn('{', re.sub(r'\{\{owner\.phone\}\}|\{n\}', '', es if k == 'text' else ''), en)
        for en, es in CAT['patterns']:
            self.assertEqual(sorted(set(P.PLACE.findall(en))), sorted(set(P.PLACE.findall(es))), en)
            fixed = P.PLACE.sub('', en)
            self.assertTrue(len(fixed.strip()) >= 7 or re.search(r'\{[nm]\}', en) or not en.startswith('{'), 'too little of our own words to be sure it is ours: ' + en)
        for en, es in CAT['text'].items():        # commands and addresses are the same in both
            for m in re.findall(r'(?<![\w<])/[a-z]{5,}\b|\bsudo [a-z-]+ [a-z-]+|https?://\S+', en):
                self.assertIn(m, es, en)


class SetupErrors(unittest.TestCase):
    def test_every_error_of_the_setup_is_known(self):
        seen = 0
        for f, start in (('setup_core.py', 'def read_env'), ('setup_wizard.py', 'class Wizard')):
            src = (HERE / f).read_text()
            src = src[src.index(start):]
            if f == 'setup_core.py':
                src = src[:src.index("GATEWAY_CONTAINER =")]
            for m in re.finditer(r"(?:SetupError\(|'error': |self\.error = 'error', |return None, \(?)'((?:[^'\\]|\\.)*)'", src):
                text = m.group(1).replace("\\'", "'").replace('%d', '503').replace('%s', 'docker compose up')
                if not text or ' ' not in text:
                    continue
                seen += 1
                self.assertNotEqual(i18n.tr(text, 'es'), text, 'an error of the setup with no Spanish')
        self.assertGreater(seen, 25)

    def test_the_page_answers_in_spanish(self):
        with tempfile.TemporaryDirectory() as d:
            old = i18n.LANG_FILE
            i18n.LANG_FILE = Path(d) / 'language'
            try:
                links = W.SetupLinks(d)
                tok = links.mint('https://box.example.com').rsplit('/', 1)[1]

                class Box:
                    env, owner_file = Path(d) / '.env', Path(d) / 'owner.json'
                w = W.Wizard(links, Box(), apply=lambda *a: None, opener=None)
                en = w.handle('POST', tok, 'model', {'key': 'bad'}, True)[1]['error']
                self.assertTrue(en.startswith('That does not look like an Anthropic API key.'))
                i18n.write_language('es', i18n.LANG_FILE)
                i18n._cache['at'] = None
                es = w.handle('POST', tok, 'model', {'key': 'bad'}, True)[1]['error']
                self.assertTrue(es.startswith('Eso no parece una clave de API de Anthropic.'), es)
                self.assertIn('sk-ant-', es)
                gone = w.handle('GET', 'x' * 43, 'status', {}, True)[1]['error']
                self.assertIn('sudo bash /opt/procurator/bin/install.sh --setup-link', gone)
                self.assertIn('venció', gone)
                self.assertIn('venció', W.blocked_page(w.allowed('x' * 43)[1]))
            finally:
                i18n.LANG_FILE = old
                i18n._cache['at'] = None


class TheAccountsPage(unittest.TestCase):
    """0.59.2, bug 16 of the first tester install: a connected mailbox said "Live" and "Sign in with Google to send" on a Spanish panel."""

    def test_nothing_a_person_reads_is_left_in_english(self):
        import html
        import types
        import accounts as AC
        import dashboard as D
        ok, at = {'state': 'ok'}, 1798000000

        def acct(p, services, status='connected', **k):
            return {'id': p + '-1', 'provider': p, 'email': 'a@example.com', 'status': status, 'checked': at, 'services': services, **k}
        rows = [acct('gmail', {'mail': {**ok, 'messages': 9}, 'send': {'state': 'blocked'}}),
                acct('icloud', {'mail': {**ok, 'messages': 1}, 'send': {'state': 'blocked'}, 'calendar': {**ok, 'calendars': ['Casa']}, 'contacts': {**ok, 'addressbooks': 2}},
                     tests={'read': {'ok': True, 'at': at, 'messages': 9, 'subjects': ['Hola']}, 'send': {'ok': True, 'at': at, 'to': 'a@example.com', 'route': 'google'}}),
                acct('yahoo', {'mail': {'state': 'bad', 'error': 'The server refused the password.'}, 'contacts': {**ok, 'addressbooks': 1}}, 'reconnect',
                     tests={'read': {'ok': False, 'at': at, 'error': 'no'}, 'send': {'ok': False, 'at': at, 'error': 'no'}})]
        with tempfile.TemporaryDirectory() as d:
            providers = AC.Accounts(d + '/accounts.sqlite3').list()['providers']
        me = types.SimpleNamespace(accounts=types.SimpleNamespace(list=lambda: {'accounts': rows, 'providers': providers}, default_send=lambda: 'icloud'),
                                   server_accounts=lambda: {'accounts': []}, google_send=lambda: False, server_accounts_card=lambda: '', mail_status=lambda: True,
                                   mail_owner=lambda *a: {'name': 'Pat'})
        page = P.page('<html lang="en">' + D.Dashboard.page_accounts(me), 'es')
        english = re.compile(r'\b(the|your|this|and|open|sign|send|live|working|via|inbox|address|connected|failed|passed|checked|not|with|from)\b', re.I)
        left = [' '.join(html.unescape(m.group(0)).split()) for m in P.TOKEN.finditer(page) if not m.group(0).startswith('<') and english.search(m.group(0))]
        self.assertEqual(left, [])
        self.assertIn('>activo<', page)
        self.assertIn('>para enviar, inicie sesión con Google<', page)


if __name__ == '__main__':
    unittest.main()
