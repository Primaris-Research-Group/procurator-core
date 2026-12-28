"""0.59.13: any file into the owner's own chat (chat_file.py, Broker.chat_file, Provider.telegram_document).
The upload is read back by a small stand-in Telegram server over HTTP, so what is compared is what would really arrive."""
import hashlib, http.server, io, json, os, shutil, socket, sys, tempfile, threading, time, unittest, urllib.error, urllib.request, zipfile
from email.parser import BytesParser
from pathlib import Path
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import broker as B
import chat_file as C
import connectors
import i18n
from test_broker import Provider

PDF = b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n' + b'x' * 40
PNG = b'\x89PNG\r\n\x1a\n' + b'\0' * 64


def archive(**files):
    z = io.BytesIO()
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as f:
        for n, d in files.items():
            f.writestr(n.replace('__', '/').replace('_dot_', '.'), d)
    return z.getvalue()


class Pauses:
    """The broker's clock with its pauses noted instead of waited. Only the broker's: with time.sleep itself replaced, the pauses of
    subprocess (a PDF being read in the background) were counted too, and the check on the owner's server failed (Dec 27)."""
    def __init__(self, noted): self.sleep = noted.append
    def __getattr__(self, name): return getattr(time, name)


class Telegram:
    """api.telegram.org/bot…/sendDocument, as far as this needs it. answers: what to say instead of ok, one per request."""
    def __init__(self):
        self.got, self.answers, outer = [], [], self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_POST(self):
                raw = self.rfile.read(int(self.headers['Content-Length']))
                m = BytesParser().parsebytes(b'Content-Type: ' + self.headers['Content-Type'].encode() + b'\r\n\r\n' + raw)
                form = {}
                for p in m.get_payload():
                    name = p.get_param('name', header='content-disposition')
                    form[name] = p.get_payload(decode=True)
                    if name == 'document':
                        head = raw[:raw.index(b'\r\n\r\n', raw.index(b'name="document"'))].decode('utf-8')
                        form['filename'], form['type'] = head.split('filename="')[1].split('"')[0], head.rsplit('Content-Type: ', 1)[1]
                form['path'] = self.path
                outer.got.append(form)
                code, body = outer.answers.pop(0) if outer.answers else (200, {'ok': True, 'result': {'message_id': 77}})
                if code == 'hang up':
                    self.connection.shutdown(socket.SHUT_RDWR); return
                out = json.dumps(body).encode()
                self.send_response(code); self.send_header('Content-Length', str(len(out))); self.end_headers(); self.wfile.write(out)
        self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.real = urllib.request.build_opener(urllib.request.ProxyHandler({})).open

    def urlopen(self, req, timeout=None):
        req.full_url = req.full_url.replace('https://api.telegram.org', 'http://127.0.0.1:%d' % self.srv.server_port)
        return self.real(req, timeout=timeout)

    def close(self):
        self.srv.shutdown(); self.srv.server_close()


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.dir = Path(d.name)
        (self.dir / 'run' / 'inbox').mkdir(parents=True)
        (self.dir / '.env').write_text('TELEGRAM_BOT_TOKEN=123:abc\n')
        self.tg = Telegram(); self.addCleanup(self.tg.close)
        self.slept = []
        for p in (mock.patch.object(B, 'RUN', self.dir / 'run'), mock.patch.object(B, 'BASE', self.dir), mock.patch.object(B, 'OWNER', '42'),
                  mock.patch.object(B, 'keys_off', lambda: False), mock.patch.object(B, 'time', Pauses(self.slept)),
                  mock.patch.object(B.urllib.request, 'urlopen', self.tg.urlopen), mock.patch.dict(os.environ, {'PROCURATOR_MEDIA_ROOT': str(self.dir / 'media')})):
            p.start(); self.addCleanup(p.stop)
        self.p = Provider()
        self.p.telegram_document = lambda *a, **k: B.Provider.telegram_document(mock.Mock(telegram_document=lambda *x, **y: B.Provider.telegram_document(None, *x, **y)), *a, **k)
        self.b = B.Broker(self.dir / 'browser.sqlite3', self.p)
        self.lib = self.b.library_parts()
        self.b.library_notifier.send = lambda t: None
        self.addCleanup(lambda: [s['timer'].cancel() for s in list(self.b.library_notifier.pending.values()) if s.get('timer')])
        # A PDF without text is read in the background: wait for the reader, or it writes into the folder while it is being emptied
        # (Dec 27, the owner's server and Python 3.12: "Directory not empty"; the same rule as test_library_autosave_broker.py).
        self.addCleanup(lambda: [t.join(60) for t in threading.enumerate() if '_ocr' in t.name])

    def keep(self, data, name, at=None, **over):
        if name.lower().endswith('.pdf') and not shutil.which('pdftotext'):
            self.skipTest('pdftotext not installed here (the server has it)')   # like test_library_autosave_broker.py
        it = self.lib.capture(data, name, a={'use_chat': True, **over})
        if at:
            import calendar, time
            with self.lib.db() as db: db.execute('UPDATE items SET created=? WHERE id=?', (calendar.timegm(time.strptime(at, '%Y-%m-%d')), it['id']))
        return it['id']

    def inbox(self, data):
        n = os.urandom(16).hex() + '.bin'
        (self.dir / 'run' / 'inbox' / n).write_bytes(data)
        return n

    def ask(self, privileged=False, **a):
        return self.b.call('chat_file', {'scope': 'chat', 'direct': True, **a}, privileged)


class Sending(Base):
    def test_every_kind_of_library_file_arrives_as_it_was_stored(self):
        files = {'Resume AI clinical.pdf': PDF, 'photo.png': PNG, 'part.dwg': b'AC1032' + os.urandom(3000), 'model.STEP': b'ISO-10303-21;\nHEADER;\n' + b'#1=X;\n' * 50,
                 'site.zip': archive(index_dot_html='<h1>hi</h1>', src__a_dot_py='print(1)\n'), 'board.kicad_pcb': b'(kicad_pcb (version 20240108))\n', 'plan.md': b'# Plan\r\n', 'data.csv': b'a;b\r\n1;2\r\n',
                 'old.xls': b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1' + os.urandom(900), 'main.php': '<?php echo "ñ";'.encode('latin-1'), 'cfg.json': b'{"b":1,  "a":2}'}
        for name, data in files.items():
            r = self.ask(item=self.keep(data, name))
            got = self.tg.got[-1]
            self.assertEqual((r['sent'], got['filename'], hashlib.sha256(got['document']).digest()), (True, name, hashlib.sha256(data).digest()), name)
            self.assertEqual((got['chat_id'], got['disable_content_type_detection'], got['path']), (b'42', b'true', '/bot123:abc/sendDocument'))
        self.assertRegex(self.tg.got[-1]['caption'].decode(), r'^From your library, added 20\d\d-\d\d-\d\d$')
        self.assertEqual(len(self.tg.got), len(files))
        rows = [e for e in self.b.activity.search({'query': 'File sent into the chat', 'days': 2, 'limit': 50}).get('entries', [])]
        self.assertEqual({e['title'] for e in rows}, {'File sent into the chat: ' + n for n in files}, 'every file sent is in the activity log')

    def test_a_build_archive_goes_in_is_read_goes_with_a_build_and_comes_back_unchanged(self):
        """The weekend's engineering files (0.59.8, X 0.3.11) and this release on the same .zip."""
        z = archive(firmware__main_dot_c='int main(void){return 0;}\n', README_dot_md='# Pump controller\n', drawings__pump_dot_dwg=os.urandom(5000))
        n = self.inbox(z)
        it = self.b.call('library_capture', {'file': n, 'name': 'pump controller.zip', 'origin_ref': 'r1'}, True)['item']
        self.assertEqual(it['kind'], 'archive')
        self.assertIn('int main', self.b.call('library_read', {'item': it['id'], 'part': 1}, False)['text'] + self.b.call('library_read', {'item': it['id'], 'part': 2}, False)['text'])
        before = self.b.call('library_reference', {'items': [it['id']], 'export': True}, True)['items'][0]
        self.assertEqual((self.dir / 'run' / 'inbox' / before['file']).read_bytes(), z)
        self.assertTrue(self.ask(item=it['id'])['sent'])
        self.assertEqual((self.tg.got[-1]['document'], self.tg.got[-1]['filename']), (z, 'pump controller.zip'))
        after = self.b.call('library_reference', {'items': [it['id']], 'export': True}, True)['items'][0]
        self.assertEqual({k: v for k, v in after.items() if k != 'file'}, {k: v for k, v in before.items() if k != 'file'}, 'the plan a build is approved with names the same file')
        self.assertTrue((self.dir / 'run' / 'inbox' / before['file']).exists(), 'a file waiting for a build is not taken by a file sent to the chat')

    def test_an_encrypted_library_sends_the_open_file(self):
        try: import cryptography  # noqa: F401
        except ImportError: self.skipTest('cryptography is not installed')
        iid = self.keep(PDF, 'sealed.pdf'); self.b.call('library_encrypt', {'op': 'on'}, True)
        self.assertNotEqual((self.lib.root / 'files' / hashlib.sha256(PDF).hexdigest()).read_bytes(), PDF)
        self.ask(item=iid)
        self.assertEqual(self.tg.got[-1]['document'], PDF)

    def test_a_media_ref_is_sent_and_a_changed_one_is_not(self):
        store = self.b.social_parts()['media']; ref = store.put(PDF, 'Resume.pdf', source='library')['ref']
        self.assertTrue(self.ask(media=ref)['sent'])
        self.assertEqual((self.tg.got[-1]['document'], self.tg.got[-1]['caption']), (PDF, b'From your library'))
        (Path(store.root) / hashlib.sha256(PDF).hexdigest()).write_bytes(PDF + b'!')
        with self.assertRaisesRegex(ValueError, 'sha256|changed'): self.ask(media=ref)
        self.assertEqual(len(self.tg.got), 1)

    def test_a_file_from_the_inbox_and_nothing_else_from_the_disk(self):
        n = self.inbox(b'cells')
        r = self.ask(file=n, name='Presupuesto año "2026" ñandú.xlsx', source='drive', date='2026-12-20')
        self.assertEqual((r['name'], self.tg.got[-1]['filename'], self.tg.got[-1]['caption'].decode()), ('Presupuesto año 2026 ñandú.xlsx',) * 2 + ('From your Google Drive, last changed 2026-12-20',))
        self.assertFalse((self.dir / 'run' / 'inbox' / n).exists())
        for bad in ('../../.env', '/etc/passwd', '.env', n, 'a' * 32 + '.bin', ['x'], {'a': 1}):
            with self.assertRaises(ValueError): self.ask(file=bad, name='x')
        link = 'b' * 32 + '.bin'; (self.dir / 'run' / 'inbox' / link).symlink_to(self.dir / '.env')
        with self.assertRaises(ValueError): self.ask(file=link, name='x')
        self.assertTrue((self.dir / '.env').exists()); self.assertEqual(len(self.tg.got), 1)

    def test_the_chat_is_the_owners_whatever_is_asked(self):
        self.ask(item=self.keep(PDF, 'a.pdf'), chat_id='999', to='someone@example.com', destination='999')
        self.assertEqual(self.tg.got[-1]['chat_id'], b'42')
        with self.assertRaises(ValueError): self.ask(item='lib_000000000000')
        with self.assertRaises(ValueError): self.ask()
        with self.assertRaises(ValueError): self.ask(item=self.keep(PNG, 'b.png'), media='m_' + '0' * 24)

    def test_health_files_only_when_the_owner_asks_in_the_chat_and_unshared_files_not_at_all(self):
        iid = self.keep(PDF, 'labs.pdf')
        with self.lib.db() as db: db.execute("UPDATE items SET labels='[\"health\"]', use_packets=1 WHERE id=?", (iid,))
        for over in ({'direct': False}, {'direct': 'yes'}, {'scope': 'packets'}):
            with self.assertRaisesRegex(ValueError, 'health'): self.ask(item=iid, **over)
        self.assertEqual(self.tg.got, [])
        self.assertTrue(self.ask(item=iid)['sent'])
        hid = self.keep(b'private notes here', 'hidden.txt')
        self.b.call('library_update', {'item': hid, 'use_chat': False}, True)
        with self.assertRaisesRegex(ValueError, 'not shared'): self.ask(item=hid)
        self.assertEqual(self.ask(find='hidden')['total'], 0)

    def test_the_same_file_twice_at_once_is_one_file_and_a_loop_stops(self):
        clock = [1000.0]; iid = self.keep(PDF, 'a.pdf')
        self.assertTrue(self.ask(item=iid)['sent']); self.b._chat_files.now = lambda: clock[0]; self.b._chat_files.sent = [(1000.0, hashlib.sha256(PDF).hexdigest())]
        r = self.ask(item=iid); self.assertTrue(r['already']); self.assertEqual(len(self.tg.got), 1)
        clock[0] += 61; self.ask(item=iid); self.assertEqual(len(self.tg.got), 2, 'asked for again a minute later: sent again')
        for i in range(C.PER_WINDOW - 2): self.ask(file=self.inbox(b'%d' % i), name='%d.txt' % i)
        with self.assertRaisesRegex(ValueError, 'ten minutes'): self.ask(file=self.inbox(b'one more'), name='x.txt')
        clock[0] += 601; self.assertTrue(self.ask(file=self.inbox(b'one more'), name='x.txt')['sent'])

    def test_what_telegram_says_is_what_the_assistant_hears(self):
        iid = self.keep(PDF, 'a.pdf')
        self.tg.answers = [(400, {'ok': False, 'description': 'Bad Request: file must be non-empty'})]
        with self.assertRaisesRegex(ValueError, 'Not sent: .*file must be non-empty'): self.ask(item=iid)
        self.tg.answers = [(429, {'ok': False, 'parameters': {'retry_after': 3}}), (200, {'ok': True, 'result': {'message_id': 5}})]
        self.assertTrue(self.ask(item=iid)['sent'], 'a refusal does not block the next try, and a short flood wait is waited out')
        self.assertEqual(self.slept, [4]); self.assertEqual(self.tg.got[-1]['document'], PDF)
        self.tg.answers = [('hang up', None)]
        r = self.ask(item=self.keep(PNG, 'b.png')); self.assertEqual(r['sent'], 'unknown'); self.assertIn('do not send it again', r['note'])
        with mock.patch.object(B.urllib.request, 'urlopen', side_effect=urllib.error.URLError(ConnectionRefusedError())):
            with self.assertRaisesRegex(ValueError, 'could not be reached'): self.ask(item=self.keep(b'hello there', 'c.txt'))

    def test_size(self):
        with mock.patch.object(C, 'LIMIT', 100):
            with self.assertRaisesRegex(ValueError, '50 MB'): self.ask(file=self.inbox(b'x' * 101), name='big.bin')
            self.assertTrue(self.ask(file=self.inbox(b'x' * 100), name='ok.bin')['sent'])
        with self.assertRaisesRegex(ValueError, 'empty'): self.ask(file=self.inbox(b''), name='none.txt')
        big = os.urandom(1024) * 1024 * 24      # 24 MB, larger than anything the reader takes
        self.assertTrue(self.ask(file=self.inbox(big), name='assembly.step')['sent']); self.assertEqual(len(self.tg.got[-1]['document']), len(big))


class OnTheDashboard(Base):
    """Owner, Dec 27, 10:46: the files on request in the Telegram chat and also in the library on the dashboard."""
    def test_a_file_sent_from_drive_or_the_chat_is_in_the_library_too(self):
        dwg = b'AC1032' + os.urandom(2000)
        r = self.ask(file=self.inbox(dwg), name='bracket.dwg', source='drive', date='2026-12-20')
        it = self.lib.item(r['library'])
        self.assertEqual((it['title'], it['source'], it['drive_status'], self.lib.original_bytes(it['id'])[0]), ('bracket.dwg', 'drive', 'skipped', dwg), 'and it is not copied back into Drive')
        self.assertIn('in the library on the dashboard', r['note'])
        # Found in the lab: asked for by name again, the kept copy went out, not the file as it is in Drive now.
        ident = '1AbCdEfGhIjKlMnOpQrStUvWxYz012345'
        for v in (b'version one', b'version two'): self.ask(file=self.inbox(v), name='Meeting notes.docx', source='drive', drive_id=ident)
        f = self.ask(find='meeting notes'); self.assertEqual((f['pick'], f['total'], f['files'][0]['where']), ('https://drive.google.com/open?id=' + ident, 1, 'Google Drive'))
        self.assertEqual(self.ask(find='bracket')['pick'], it['id'])
        self.ask(file=self.inbox(b'odd'), name='odd.txt', source='drive', drive_id='../../x'); self.assertRegex(self.ask(find='odd')['pick'], '^lib_')
        clip = b'\x00\x00\x00\x18ftypmp42' + os.urandom(300)
        r = self.ask(file=self.inbox(clip), name='site walk.mp4', source='chat'); self.assertEqual(self.lib.item(r['library'])['source'], 'telegram')
        n = self.lib.status()['items']
        self.assertTrue(self.ask(item=r['library'])['already']); self.assertEqual(self.lib.status()['items'], n, 'a library file is not stored twice')

    def test_the_owners_switches_and_the_librarys_limit_decide(self):
        self.b.call('library_setting', {'key': 'auto', 'value': False}, True)
        r = self.ask(file=self.inbox(b'one two three'), name='a.txt', source='drive'); self.assertEqual((r['sent'], r['library']), (True, False)); self.assertNotIn('dashboard', r['note'])
        self.b.call('library_setting', {'key': 'auto', 'value': True}, True)
        self.assertFalse(self.ask(file=self.inbox(b'made by the assistant'), name='b.txt', source='workspace')['library'])
        with mock.patch('library.MAX_UPLOAD', 10):
            r = self.ask(file=self.inbox(b'eleven bytes'), name='c.txt', source='drive'); self.assertTrue(r['sent']); self.assertIn('25 MB', r['library_note'])
        self.assertEqual(self.lib.status()['items'], 0)

    def test_the_dashboard_keeps_any_file_and_sends_any_file(self):
        import base64
        step = b'\x00\x01binary' + os.urandom(500)
        it = self.b.call('library_add', {'data_b64': base64.b64encode(step).decode(), 'name': 'gear.sldprt', 'use_chat': '0'}, True)
        self.assertEqual(it['status'], 'stored_only')
        with self.assertRaisesRegex(ValueError, 'not shared'): self.ask(item=it['id'])
        with self.assertRaisesRegex(ValueError, 'not shared'): self.b.call('chat_file', {'item': it['id'], 'scope': 'owner'}, False)
        self.assertTrue(self.b.call('chat_file', {'item': it['id'], 'scope': 'owner'}, True)['sent'], 'his own button on the dashboard')
        self.assertEqual((self.tg.got[-1]['document'], self.tg.got[-1]['filename']), (step, 'gear.sldprt'))
        import base64 as b64
        self.assertEqual(b64.b64decode(self.b.call('library_download', {'item': it['id']}, True)['data_b64']), step)


class Finding(Base):
    def setUp(self):
        super().setUp()
        self.flor = self.keep(PDF + b'1', 'Pat Doe resume South Florida primary care.pdf', '2026-12-15')
        self.word = self.keep(archive(word__document_dot_xml='<x/>'), 'Pat Doe resume.docx', '2026-12-16')
        self.ai = self.keep(PDF + b'2', 'Pat Doe resume AI clinical.pdf', '2026-12-17')
        self.keep(b'%PDF-1.4 x', 'Currículum en español.pdf', '2026-11-01')

    def test_the_owners_words(self):
        pick = lambda w: self.ask(find=w)['pick']
        self.assertEqual(pick('my latest resume pdf'), self.ai)
        self.assertEqual(pick('South Florida resume'), self.flor)
        self.assertEqual(pick('Pat Doe resume.docx'), self.word)
        self.assertEqual(pick('pat doe resume'), self.word, 'a whole name beats the longer ones')
        self.assertIsNotNone(pick('curriculum español')); self.assertIsNotNone(pick('CURRÍCULUM'))
        r = self.ask(find='resume pdf')
        self.assertIsNone(r['pick']); self.assertEqual([f['file'] for f in r['files']], [self.ai, self.flor], 'two match: a list, newest first')
        self.assertEqual(self.ask(find='budget 2027'), {'pick': None, 'total': 0, 'words': ['budget', '2027'], 'files': []})
        # The lab: "send me the budget Excel" found nothing, because no name holds the word "excel".
        x = self.keep(b'PK\x05\x06' + bytes(18), 'Budget 2027.xlsx', '2026-12-10'); v = self.keep(b'\x00\x00\x00\x18ftypmp42' + b'\x01' * 40, 'site walk.mp4', '2026-12-11'); d = self.keep(b'AC1032' + os.urandom(50), 'pump rev C.dwg', '2026-12-12')
        for w, want in {'budget excel': x, 'the budget spreadsheet': x, 'site video': v, 'pump drawing': d, 'resume word': self.word, 'budget powerpoint': x}.items(): self.assertEqual(pick(w), want, w)
        self.assertEqual(self.ask(find='kitchen excel')['words'], ['kitchen'], 'what Drive is asked for')
        self.assertEqual(self.tg.got, [], 'looking sends nothing')

    def test_files_of_the_chat_and_of_drive_join_the_list_once(self):
        also = [{'file': '/m/a', 'name': 'Pat Doe resume AI clinical.pdf', 'at': '2026-12-17 00:00', 'size': len(PDF) + 1, 'where': 'this chat'}, {'file': '/m/b', 'name': 'voice note.ogg', 'at': '2026-12-26T10:00:00Z', 'size': 5}, {'file': 3}, 'x']
        self.assertEqual(self.ask(find='resume AI', also=also)['total'], 1)
        self.assertEqual(self.ask(find='the voice note', also=also)['pick'], '/m/b')
        self.assertEqual(self.ask(find='resume', also=[{'file': 'D' * 30, 'name': 'Resume 2019.pdf', 'at': '2019-01-01', 'size': 1}], library=False)['pick'], 'D' * 30)
        self.assertEqual(self.ask(find='the last file', also=also)['pick'], '/m/b')


class Words(unittest.TestCase):
    def test_names(self):
        for (n, m), want in {('Q1 vendor comparison', 'text/markdown'): 'Q1 vendor comparison.md', ('Pat Doe M.D. resume', 'application/pdf'): 'Pat Doe M.D. resume.pdf', ('a.PDF', 'application/pdf'): 'a.PDF',
                             ('../../etc/x.sh', ''): 'x.sh', ('a\r\nX: "b".txt', 'text/plain'): 'a X b .txt', ('', ''): 'file', ('main.py', 'text/plain'): 'main.py', ('Makefile', 'text/plain'): 'Makefile.txt',
                             ('photo.jpeg', 'image/jpeg'): 'photo.jpeg', ('plano\u202egpj.exe', ''): 'plano gpj.exe', ('part.sldprt', 'application/octet-stream'): 'part.sldprt', ('case.3mf', 'text/plain'): 'case.3mf', ('board.kicad_pcb', 'text/plain'): 'board.kicad_pcb', ('notes v2.1', 'text/plain'): 'notes v2.1.txt'}.items():
            self.assertEqual(C.file_name(n, m), want, n)
        long = C.file_name('x' * 300 + '.docx'); self.assertTrue(long.endswith('.docx') and len(long) == 120)

    def test_captions_in_spanish(self):
        with mock.patch.object(i18n, 'language', lambda: 'es'):
            for s in ('library', 'drive', 'chat', 'workspace', 'email'):
                for d in ('2026-12-16', ''):
                    c = C.caption(s, d)
                    if c:
                        self.assertNotEqual(i18n.out(c), c)
                        if d in c: self.assertIn(d, i18n.out(c))

    def test_the_tool_is_declared_and_the_model_socket_takes_the_action(self):
        reg = connectors.Registry()
        self.assertFalse(reg.gate('chat_file', False, 'web')); self.assertTrue(reg.gate('library_reference', False, 'web'), 'the build hand-over stays the owner socket\'s')



class Google(unittest.TestCase):
    """google_api.py: a file for the chat may be up to 50 MB, one that is read stays at 20 MB, and Word, Excel and PowerPoint can be asked for."""
    def api(self, body, status=200):
        import google_api as g
        self.asked = []
        class OAuth:
            def access_token(self, *a): return 't'
        a = g.GoogleApi(OAuth(), http=lambda m, u, h, d, t, limit=None: (self.asked.append((u, limit)), (status, body))[1])
        a.account = lambda f: {'alias': 'main'}
        return a, g

    def test_size_and_formats(self):
        api, g = self.api(b'x' * (21 * 1024 * 1024)); fid = '1AbCdEfGhIjKlMnOpQrStUvWxYz012345'
        with self.assertRaisesRegex(ValueError, '20 MB; it cannot be read'): api.run(['drive', 'download', fid, '--out', '-'], 'read')
        self.assertEqual(len(api.run(['drive', 'download', fid, '--out', '-', '--large'], 'read')), 21 * 1024 * 1024); self.assertEqual(self.asked[-1][1], g.SEND_FILE)
        for f in ('docx', 'xlsx', 'pptx', 'pdf'): api.run(['drive', 'download', fid, '--format', f, '--out', '-', '--large'], 'read'); self.assertIn('/export?mimeType=', self.asked[-1][0])
        with self.assertRaises(ValueError): api.run(['drive', 'download', fid, '--format', 'exe', '--out', '-'], 'read')
        with self.assertRaises(ValueError): api.run(['drive', 'get', fid, '--large'], 'read')
        api, g = self.api(b'{"error":{"code":403,"errors":[{"reason":"exportSizeLimitExceeded"}],"message":"This file is too large to be exported."}}', 403)
        with self.assertRaisesRegex(ValueError, 'does not convert a file this large'): api.run(['drive', 'download', fid, '--format', 'pdf', '--out', '-', '--large'], 'read')


if __name__ == '__main__':
    unittest.main()
