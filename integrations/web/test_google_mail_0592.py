"""0.59.2, bug 28: a school or work Gmail without app passwords had no way in. It is read with a Google sign-in of its own, asked only by
its own button, through the same mail tools. Both services' own code runs here, against the stand-in Google (fake_google.py)."""
import json
import os
import sys
import unittest
import urllib.parse as up
from email.message import EmailMessage
from pathlib import Path
from unittest import mock

import google_api as G
import page_i18n
from fake_google import FakeGoogle, GMAIL_READ
from oauth_store import OAuthError
from test_google_api_0591 import Base as GoogleBase, FULL, NOW, connect, store
import test_dashboard_google_0591 as Card0591

MAIL = Path(__file__).resolve().parents[1] / 'mail'
SCHOOL, HOME = 'ana@school.example', 'me@example.com'
READ = ['openid', 'email', 'profile', GMAIL_READ]
BACK = 'https://box.example.org/assistant/dashboard/oauth/callback'
AT = int(NOW * 1000)


def letter(subject, sender='Decanato <decano@school.example>', body='Hola, Ana.', attach=None, to=SCHOOL):
    m = EmailMessage()
    m['From'], m['To'], m['Subject'], m['Date'], m['Message-ID'] = sender, to, subject, 'Tue, 22 Dec 2026 15:00:00 -0500', '<%s@x.example>' % abs(hash(subject))
    m.set_content(body)
    if attach:
        m.add_attachment(attach[1], maintype='application', subtype='pdf', filename=attach[0])
    return m.as_bytes()


class Base(GoogleBase):
    def two(self, first=True):
        """The owner's own Google, then the school's Gmail for reading only. Each has its own token."""
        self.google, self.school = FakeGoogle(FULL, 'tok-home'), FakeGoogle(READ, 'tok-school')
        self.store = store(self.dir)
        self.asked = []
        if first: self.sign_in(HOME, FULL, 'tok-home', None)
        self.sign_in(SCHOOL, READ, 'tok-school', 'gmail_read')
        http = lambda method, url, headers, data=None, timeout=60, limit=None: (self.school if headers['Authorization'].endswith('school') else self.google)(method, url, headers, data, timeout, limit)
        return G.GoogleApi(self.store, state=self.dir, inbox=self.dir / 'inbox', http=http, now=lambda: NOW, tz='America/Bogota')

    def sign_in(self, address, scopes, token, purpose):
        self.store.post = lambda url, data: {'access_token': token, 'refresh_token': 'r', 'expires_in': '3600000000', 'scope': ' '.join(scopes)}
        self.store.identities = {'google': lambda t: [{'external_id': address, 'display': address, 'kind': 'person'}]}
        q = dict(up.parse_qsl(up.urlsplit(self.store.begin('google', BACK, purpose)['url']).query))
        self.asked.append(q['scope'].split())
        return self.store.complete(q['state'], '4/0AbCdEf-sample-code')


class TheSignIn(Base):
    def test_it_asks_for_one_permission_and_only_by_its_own_button(self):
        a = self.two()
        self.assertEqual(self.asked[1], READ)
        self.assertNotIn(GMAIL_READ, self.asked[0], 'the ordinary sign-in still does not ask to read mail')
        st = a.status()
        self.assertEqual((st['address'], st['accounts'], [m['address'] for m in st['mail']]), (HOME, [HOME], [SCHOOL]))
        self.assertTrue(all(st['features'].values()))

    def test_the_school_account_alone_is_not_google_connected(self):
        st = self.two(first=False).status()
        self.assertEqual((st['connected'], st['address'], len(st['mail'])), (False, None, 1))
        with self.assertRaisesRegex(G.GoogleError, 'not connected yet'): G.GoogleApi(self.store, state=self.dir, http=self.school, now=lambda: NOW).account('calendar')

    def test_the_shared_client_and_made_up_kinds_are_refused(self):
        s = store(self.dir)
        for bad in ('everything', '', ['gmail_read'], {'x': 1}):
            with self.assertRaisesRegex(OAuthError, 'not available'): s.begin('google', BACK, bad)
        s.provider = lambda p: s.providers[p]                              # the shared client is there, the server's own is not
        with mock.patch.object(type(s), 'own_client_id', lambda self, p: None), self.assertRaisesRegex(OAuthError, "own Google client first"): s.begin('google', BACK, 'gmail_read')

    def test_a_school_that_blocks_the_app_is_said_in_plain_words(self):
        s = store(self.dir)
        for code, words in (('admin_policy_enforced', 'only its administrator can change that'), ('access_denied', 'only the school or company can change that'), ('org_internal', 'audience to External'), ('server_error', r'did not grant access \(server_error\)')):
            q = dict(up.parse_qsl(up.urlsplit(s.begin('google', BACK, 'gmail_read')['url']).query))
            with self.assertRaisesRegex(OAuthError, words): s.complete(q['state'], None, code)
        self.assertRegex(str(G.refusal(400, b'{"error":{"message":"Mail service not enabled"}}', 'mail', False)), 'not switched on for this account by the school')

    def test_only_the_mail_service_may_ask_and_only_to_read(self):
        a = self.two()
        with self.assertRaisesRegex(ValueError, 'Owner only'): a.call('google_mail', {'op': 'labels', 'alias': 'ana-school-example'})
        alias = a.status()['mail'][0]['alias']
        for bad in ({'op': 'send'}, {'op': 'raw', 'id': '../x'}, {'op': 'list', 'limit': 500}, {'op': 'list', 'limit': 5, 'label': 'a b'}):
            with self.assertRaises(ValueError): a.call('google_mail', {'alias': alias, **bad}, True)
        with self.assertRaisesRegex(ValueError, 'not connected for reading'): a.call('google_mail', {'op': 'labels', 'alias': 'me'}, True)
        with self.assertRaisesRegex(ValueError, 'not connected any more'): a.call('google_mail', {'op': 'labels', 'alias': 'x'}, True)
        self.assertEqual({m for m, *_ in self.school.calls}, set())


class TheMailTools(Base):
    """mail_imap_* on that mailbox, through the mail service's own code."""
    def setUp(self):
        super().setUp()
        sys.path.insert(0, str(MAIL)); self.addCleanup(sys.path.remove, str(MAIL))
        for name in ('gmail_reader', 'icloud_reader', 'icloud_mail'):
            if name in sys.modules and str(MAIL) not in str(getattr(sys.modules[name], '__file__', '')): del sys.modules[name]
        import gmail_reader
        self.R = gmail_reader; self.a = self.two(); self.alias = self.a.status()['mail'][0]['alias']

    def reader(self, numbers='numbers.sqlite3', now=lambda: 1766000000):
        ask = lambda op, **args: json.loads(json.dumps(self.a.call('google_mail', {'op': op, 'alias': self.alias, **args}, True)))
        return self.R.GmailReader(ask, self.alias, self.dir / numbers, 'America/Bogota', now)

    def fill(self, n):
        return [self.school.add_mail(letter('Aviso %d' % i, body='Texto %d' % i), AT - i * 60000, ['INBOX'] + (['UNREAD'] if i % 2 == 0 else [])) for i in range(n)]

    def test_the_newest_first_then_older_pages_with_no_gap_and_no_repeat(self):
        self.fill(12); r = self.reader(); seen, before, validity = [], None, None
        for _ in range(9):
            page = r.browse(limit=5, before_uid=before, uidvalidity=validity)
            seen += [m['subject'] for m in page['untrusted_email_data']]; before, validity = page['next_before_uid'], page['uidvalidity']
            if not page['has_more']: break
            self.school.add_mail(letter('Llega ahora'), AT + 60000)                     # a new one meanwhile shifts nothing
        self.assertEqual(seen, ['Aviso %d' % i for i in range(12)])
        self.assertEqual([m['unread'] for m in r.browse(limit=3, filters={'subject': 'Aviso'})['untrusted_email_data']], [True, False, True])

    def test_messages_of_the_same_second_are_all_listed_once(self):
        for i in range(6): self.school.add_mail(letter('Igual %d' % i), AT)
        r = self.reader(); a = r.browse(limit=4); b = r.browse(limit=4, before_uid=a['next_before_uid'], uidvalidity=a['uidvalidity'])
        self.assertEqual(sorted(m['subject'] for m in a['untrusted_email_data'] + b['untrusted_email_data']), ['Igual %d' % i for i in range(6)])

    def test_a_search_in_the_tools_words(self):
        self.fill(3); self.school.add_mail(letter('Matrícula "2027" OR nada', sender='Registro <registro@school.example>', body='Pago antes del lunes'), AT - 3 * 86400000, ['INBOX'])
        r = self.reader(); find = lambda **f: [m['subject'] for m in r.browse(filters=f)['untrusted_email_data']]
        self.assertEqual(find(**{'from': 'registro@school.example'}), ['Matrícula "2027" OR nada']); self.assertEqual(find(text='Pago lunes'), ['Matrícula "2027" OR nada'])
        self.assertEqual(find(before='2026-12-20'), ['Matrícula "2027" OR nada']); self.assertEqual(len(find(since='2026-12-22')), 3); self.assertEqual(find(unread=False), ['Aviso 1', 'Matrícula "2027" OR nada'])
        self.assertEqual(find(text='-in:spam OR from:x'), [])
        with self.assertRaises(ValueError): r.browse(filters={'folder': 'x'})

    def test_one_message_in_full_and_its_attachment(self):
        self.school.add_mail(letter('Silabo', body='Línea uno\n' + 'x' * 30000, attach=('silabo.pdf', b'%PDF-1 sample')), AT)
        r = self.reader(); row = r.browse()['untrusted_email_data'][0]; v = r.validity
        page = r.browse(message_uid=row['uid'], uidvalidity=v)['untrusted_email_data'][0]
        self.assertTrue(page['body'].startswith('Línea uno')); self.assertFalse(page['body_complete']); self.assertTrue(page['unread'], 'reading marks nothing as read')
        rest = r.browse(message_uid=row['uid'], uidvalidity=v, offset=page['next_offset'])['untrusted_email_data'][0]
        self.assertTrue(rest['body_complete']); self.assertIn('mail_imap_attachments (same mailbox, folder_id', page['attachments_hint'])
        self.assertEqual(r.attachments('inbox', v, row['uid'])['attachments'][0]['filename'], 'silabo.pdf')
        self.assertEqual(r.attachment('inbox', v, row['uid'], 1)['data'], b'%PDF-1 sample')
        self.assertEqual({m for m, *_ in self.school.calls}, {'GET'})

    def test_folders_are_its_labels(self):
        self.fill(1); self.school.add_mail(letter('Tarea'), AT, ['Label_7']); self.school.add_mail(letter('Premio'), AT, ['SPAM'])
        r = self.reader(); f = {x['name']: x['folder_id'] for x in r.folders()['folders']}
        self.assertEqual(list(f), ['Inbox', 'All Mail', 'Cursos/Física', 'Sent', 'Spam'])
        names = lambda k: [m['subject'] for m in r.browse(folder_id=f[k])['untrusted_email_data']]
        self.assertEqual((names('Cursos/Física'), names('Spam'), sorted(names('All Mail')), names('Sent')), (['Tarea'], ['Premio'], ['Aviso 0', 'Tarea'], []))
        with self.assertRaisesRegex(ValueError, 'no longer available'): r.browse(folder_id='f_' + '0' * 16)

    def test_a_number_always_means_the_same_message(self):
        self.fill(2); r = self.reader(); first = r.browse()['untrusted_email_data']; again = self.reader().browse()['untrusted_email_data']
        self.assertEqual([m['uid'] for m in first], [m['uid'] for m in again])
        fresh = self.reader('another.sqlite3', now=lambda: 1766999999)
        with self.assertRaisesRegex(ValueError, 'UIDVALIDITY changed'): fresh.browse(message_uid=first[0]['uid'], uidvalidity=r.validity)
        with self.assertRaisesRegex(ValueError, 'not from this mailbox'): r.browse(message_uid='999', uidvalidity=r.validity)
        self.school.mail.clear()
        with self.assertRaisesRegex(ValueError, 'not found'): r.browse(message_uid=first[0]['uid'], uidvalidity=r.validity)

    def test_too_large_is_said(self):
        self.fill(1); self.school.mail[0]['size'] = 40 * 1048576; r = self.reader(); u = r.browse()['untrusted_email_data'][0]['uid']
        with self.assertRaisesRegex(ValueError, 'This email is 40 MB'): r.browse(message_uid=u, uidvalidity=r.validity)

    def test_the_mailbox_name(self):
        for a, want in ((SCHOOL, 'gmail-ana-school'), ('maria.jose.p@mail.college.example', 'gmail-maria-jose-p-mail'), ('A' * 70 + '@' + 'b' * 60 + '.example', 'gmail-' + 'a' * 22 + '-' + 'b' * 14), ('@', 'gmail-x-x')):
            self.assertEqual(self.R.mailbox_id(a), want); self.assertRegex(want, r'^(gmail|yahoo|aol)-[a-z0-9-]{1,40}$')


class TheCard(Card0591.Card):
    test_from_nothing_to_working = test_a_server_with_its_own_google_program_is_left_alone = None

    def test_the_button_and_the_school_mailbox(self):
        h = self.dash.google_card('s')
        self.assertRegex(h, r'"purpose":"gmail_read"}\' data-msg="#google-msg" disabled>Connect a Gmail for reading'); self.assertIn('needs step 1 first', h)
        self.post('google', 'client', client_id=Card0591.CID, client_secret='GOCSPX-abcdefgh'); connect(self.store)
        Base.sign_in(mock.Mock(store=self.store, asked=[]), SCHOOL, READ, 'tok-2', 'gmail_read')
        h = self.dash.google_card('s'); ids = {g['display']: g['id'] for g in self.store.list()['grants']}
        self.assertIn('<b>me@example.com</b>', h); self.assertIn('reading</span> <b>%s</b>' % SCHOOL, h); self.assertIn('>Connect another<', h)
        self.assertEqual([h.count('{"grant":"%s"}' % i) for i in ids.values()], [1, 1], 'each account has its own Disconnect')
        self.assertLess(h.index(ids['me@example.com']), h.index(ids[SCHOOL]))
        es = page_i18n.pages('es').page(h)
        self.assertIn('Leer un Gmail con el inicio de sesión de Google', es)
        for w in ('Connect another', 'Disconnect this Gmail', '>reading<'): self.assertNotIn(w, es)


if __name__ == '__main__':
    unittest.main()
