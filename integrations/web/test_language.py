"""0.58.7: the owner's language. The catalogue engine (i18n.py), what it never changes, the fallback's rules (lang_rest.py),
the setup page in Spanish, and that every installed copy is the same file."""
import contextlib
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault('PROCURATOR_NO_KEYS', '1')
import copy_buttons
import i18n
import lang_rest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CASES = json.loads((HERE / 'i18n' / 'cases.json').read_text(encoding='utf8'))['cases']


class Engine(unittest.TestCase):
    def test_shared_cases(self):
        for c in CASES:
            self.assertEqual(i18n.tr(c['en'], 'es'), c['es'])

    def test_english_is_untouched(self):
        for c in CASES:
            self.assertEqual(i18n.tr(c['en'], 'en'), c['en'])
        self.assertEqual(i18n.keep('x', 'en'), 'x')
        self.assertEqual(i18n.T('Limit: {n} automatic steps.', 'en', n=3), 'Limit: 3 automatic steps.')

    def test_command_lines_and_codes_survive(self):
        for c in CASES:
            want = [line for kind, line in copy_buttons.command_lines(c['en'], tail=40)]
            got = [line for kind, line in copy_buttons.command_lines(i18n.out(c['es'], 'en'), tail=40)]
            self.assertEqual(got, want)
            for token in ('0123456789abcdef', 'a1b2c3d4', 'https://shop.example/o', '$84.20', '"a@b.co"'):
                self.assertEqual(c['en'].count(token), c['es'].count(token), token)

    def test_kept_text_is_never_translated(self):
        en = 'EMAIL SEND REVIEW — d9\n\nSubject: x\n\n' + i18n.keep('Approve only these exact steps.\nCancel: tomorrow\nSite errors: none', 'es') + '\n\nAny edit requires a new draft and approval.'
        es = i18n.out(en, 'es')
        self.assertIn('Approve only these exact steps.\nCancel: tomorrow\nSite errors: none', es)
        self.assertIn('REVISIÓN DE ENVÍO DE CORREO — d9', es)
        self.assertIn('Cualquier cambio requiere un borrador nuevo', es)
        self.assertNotIn(i18n.KEEP_OPEN, es)

    def test_a_value_after_a_label_is_data(self):
        self.assertEqual(i18n.tr('Subject: Nothing to approve.', 'es'), 'Asunto: Nothing to approve.')
        self.assertEqual(i18n.tr('Task: Site errors: none', 'es'), 'Tarea: Site errors: none')

    def test_unknown_lines_stay(self):
        self.assertEqual(i18n.tr('Order black beans for pickup', 'es'), 'Order black beans for pickup')

    def test_buttons(self):
        rows = [[{'text': '✅ Copy approval line', 'copy_text': {'text': '/webapprove a b'}}], [{'text': '👁 Watch live (15 min)', 'url': 'https://x.example/w'}]]
        out = i18n.buttons(rows, 'es')
        self.assertEqual(out[0][0]['text'], '✅ Copiar línea de aprobación')
        self.assertEqual(out[0][0]['copy_text'], {'text': '/webapprove a b'})
        self.assertEqual(out[1][0]['url'], 'https://x.example/w')
        self.assertIs(i18n.buttons(rows, 'en'), rows)

    def test_spanish_labels_keep_their_copy_buttons(self):
        es = i18n.out('Copy the ENTIRE line within 10 minutes:\n/webapprove a1b2c3d4 0123456789abcdef\nCancel: /webcancel a1b2c3d4', 'es')
        self.assertEqual(copy_buttons.command_lines(es), [('approve', '/webapprove a1b2c3d4 0123456789abcdef'), ('cancel', '/webcancel a1b2c3d4')])
        self.assertEqual(copy_buttons.command_lines('Aprobación: /mailsend abc123 K7Q'), [('approve', '/mailsend abc123 K7Q')])

    def test_too_long_once_translated_goes_out_in_english(self):
        en = '\n'.join(['Nothing was typed.'] * 215)                     # 4,084 units in English, 4,514 in Spanish
        self.assertEqual(i18n.out(en, 'es'), en)

    def test_language_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'language'
            old = i18n.LANG_FILE
            try:
                i18n.LANG_FILE = p
                self.assertEqual(i18n.language(), 'en')
                self.assertEqual(i18n.write_language('Español', p), 'es')
                self.assertEqual(i18n.language(), 'es')
                self.assertRaises(ValueError, i18n.write_language, 'fr', p)
            finally:
                i18n.LANG_FILE = old
                i18n._cache['at'] = None

    def test_catalogue_is_well_formed(self):
        data = json.loads((HERE / 'i18n' / 'es.json').read_text(encoding='utf8'))
        import re
        for en, es in data['patterns']:
            self.assertLessEqual(set(re.findall(r'\{(\w+)', es)), set(re.findall(r'\{(\w+)', en)), en)
        for k in ('lines', 'heads', 'labels', 'items'):
            for en, es in data[k].items():
                self.assertTrue(en.strip() and es.strip(), en)
                cmd = lambda t: sorted(lang_rest.COMMAND.findall(t))
                self.assertEqual(cmd(en), cmd(es), en)                    # a command is never added, lost or reworded


class Copies(unittest.TestCase):
    def test_every_copy_is_the_same_file(self):
        self.assertEqual((ROOT / 'web' / 'i18n.py').read_bytes(), (ROOT / 'mail' / 'i18n.py').read_bytes())
        self.assertEqual((ROOT / 'web' / 'copy_buttons.py').read_bytes(), (ROOT / 'mail' / 'copy_buttons.py').read_bytes())
        cat = (ROOT / 'web' / 'i18n' / 'es.json').read_bytes()
        for d in ('mail', 'web-plugin', 'mail-plugin', 'voice-plugin'):
            self.assertEqual((ROOT / d / 'i18n' / 'es.json').read_bytes(), cat, d)
        js = (ROOT / 'web-plugin' / 'i18n.mjs').read_bytes()
        for d in ('mail-plugin', 'voice-plugin'):
            self.assertEqual((ROOT / d / 'i18n.mjs').read_bytes(), js, d)
        self.assertEqual((ROOT / 'web' / 'i18n' / 'cases.json').read_bytes(), (ROOT / 'web-plugin' / 'i18n' / 'cases.json').read_bytes())


class SetupPage(unittest.TestCase):
    def test_every_spanish_piece_is_found_in_the_english_page(self):
        import setup_wizard
        import setup_wizard_es
        page, missing = setup_wizard_es.page_es(setup_wizard.PAGE)
        self.assertEqual(missing, [])
        self.assertIn('Cuatro pasos y listo.', page)

    def test_page_has_the_choice_and_no_english_left(self):
        import re
        import setup_wizard
        html = setup_wizard.page('n', 't' * 44, {'model': False, 'bot': '', 'state': 'idle', 'error': '', 'owner': '', 'link': '', 'next': ''}, lang='es')
        self.assertIn('data-lang="es" aria-current="true"', html)
        text = re.sub(r'<[^>]+>', '\n', re.sub(r'<(style|script)\b.*?</\1>', '', html, flags=re.S))
        self.assertEqual([l.strip() for l in text.split('\n') if re.search(r'\b(the|your|you|and|is)\b', l)], [])
        en = setup_wizard.page('n', 't' * 44, {'model': False, 'bot': '', 'state': 'idle', 'error': '', 'owner': '', 'link': '', 'next': ''}, lang='en')
        self.assertIn("Four steps and you're done.", en)
        self.assertIn('data-lang="en" aria-current="true"', en)

    def test_owner_file_takes_the_language(self):
        import setup_core
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'owner.json'
            self.assertEqual(setup_core.write_owner(p, '123', name='Ana', language='es')['language'], 'es')
            self.assertEqual(setup_core.write_owner(p, '123', name='Ana')['language'], 'es')
            q = Path(d) / 'o2.json'
            self.assertEqual(setup_core.write_owner(q, '123')['language'], 'en')


class FakeBroker:
    def __init__(self):
        self.c = sqlite3.connect(':memory:')
        self.c.row_factory = sqlite3.Row
        self.c.execute('CREATE TABLE owner_settings(key TEXT PRIMARY KEY,value TEXT)')

    @contextlib.contextmanager
    def db(self):
        with self.c:
            yield self.c


class Rest(unittest.TestCase):
    MAP = {'Screenshot sent to your chat.': 'Captura de pantalla enviada a su chat.', 'Use /webshot, /webshot mac or /webshot pc.': 'Use /webshot, /webshot mac o /webshot pc.',
           'The cap is now $300.00 for each purchase.': 'El tope ahora es $30.00 por cada compra.', 'Saved login for "aldi" is ready.': 'El inicio de sesión guardado de "Aldi" está listo.',
           'See https://x.example/a for the task.': 'Vea https://x.example/b para la tarea.'}

    def setUp(self):
        self.calls = []

        def model(lines, key, timeout=8):
            self.calls.append(list(lines))
            return [self.MAP.get(x, x) for x in lines], 0.0002
        self.r = lang_rest.Rest(FakeBroker(), key_reader=lambda: 'k', model=model)

    def test_translates_what_the_catalogue_left(self):
        t = 'Screenshot sent to your chat.\nUse /webshot, /webshot mac or /webshot pc.'
        self.assertEqual(self.r.rest(t, t), 'Captura de pantalla enviada a su chat.\nUse /webshot, /webshot mac o /webshot pc.')

    def test_never_an_approval_card(self):
        t = 'BROWSER ACTION REVIEW — x\nScreenshot sent to your chat.\n/webapprove abc 0123456789abcdef'
        self.assertEqual(self.r.rest(t, t), t)
        self.assertEqual(self.calls, [])

    def test_a_changed_number_quote_or_link_is_refused(self):
        for t in ('The cap is now $300.00 for each purchase.', 'Saved login for "aldi" is ready.', 'See https://x.example/a for the task.'):
            self.assertEqual(self.r.rest(t, t), t, t)

    def test_spanish_and_kept_lines_are_not_sent(self):
        for t in ('Ya está en español, no se envía.', '\ue0000\ue001 some english words here'):
            self.assertEqual(self.r.rest(t, t), t)
        self.assertEqual(self.calls, [])

    def test_cache_cap_and_switch(self):
        t = 'Screenshot sent to your chat.'
        self.r.rest(t, t)
        self.r.rest(t, t)
        self.assertEqual(len(self.calls), 1)                       # the second time comes from the cache
        self.r.set('off')
        u = 'Another plain English line here.'
        self.assertEqual(self.r.rest(u, u), u)
        self.r.set('on')
        with self.r.b.db() as db:
            db.execute("INSERT INTO owner_settings VALUES('language_rest_daily_usd','0')")
        self.assertEqual(self.r.rest(u, u), u)
        self.assertEqual(len(self.calls), 1)

    def test_no_key_changes_nothing(self):
        r = lang_rest.Rest(FakeBroker(), key_reader=lambda: None, model=lambda *a, **k: self.fail('called'))
        self.assertEqual(r.rest('Plain English line here.', 'Plain English line here.'), 'Plain English line here.')

    def test_invariants(self):
        self.assertTrue(lang_rest.same_invariants('Send /stop to end task T-12 at 5:01 PM ($3.20).', 'Envíe /stop para terminar la tarea T-12 a las 5:01 p. m. ($3.20).'))
        self.assertFalse(lang_rest.same_invariants('Send /stop to end it.', 'Envíe /parar para terminarla.'))
        self.assertFalse(lang_rest.same_invariants('Code 482913 expires in 10 minutes.', 'El código 482931 vence en 10 minutos.'))


if __name__ == '__main__':
    unittest.main()
