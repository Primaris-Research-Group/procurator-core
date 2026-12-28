"""0.59.15 (Dec 27, an intake packet on a signing site): what the browser downloads is in the owner's library, the file itself, and can go
into his chat; a PDF open in the browser and a file in a home computer's Downloads folder can be saved too (web_files.py)."""
import json
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import broker
import web_files as W
from broker import Broker
from test_broker import Provider, control

SITE = 'https://sign.example.com'
PDF = b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n' + b'p' * 60
CSV = b'name,amount\nA,1\n'


@unittest.skipUnless(shutil.which('pdftotext'), 'pdftotext not installed here (the server has it)')
class Base(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.run_dir = Path(self.tmp.name) / 'run'; (self.run_dir / 'inbox').mkdir(parents=True)
        m = mock.patch.object(broker, 'RUN', self.run_dir); m.start(); self.addCleanup(m.stop)
        self.p = Provider(); self.b = Broker(Path(self.tmp.name) / 'b.sqlite3', self.p)
        self.b.set_owner_json('browser_relaxed', True)
        self.sid = self.b.call('open', {'request_id': 'files-open-1', 'url': 'practice'})['id']
        with self.b.db() as db: db.execute('UPDATE sessions SET origin=?,url=?,practice=0 WHERE id=?', (SITE, SITE + '/sign/app', self.sid))
        m = mock.patch.object(broker.socket, 'getaddrinfo', return_value=[(2, 1, 6, '', ('93.184.216.34', 443))]); m.start(); self.addCleanup(m.stop)
        self.sent, self.files, self.kw, self.save = [], [], [], None
        self.p.telegram_document = lambda data, name, caption, mime: self.sent.append((bytes(data), name, mime))
        self.lib = self.b.library_parts(); self.b.library_notifier.send = lambda t: None
        # A PDF without text is read in the background: wait for the reader, or it writes into the folder while it is being emptied.
        self.addCleanup(lambda: [t.join(60) for t in threading.enumerate() if '_ocr' in t.name])
        real = self.p.run

        def run(s, operation, **kw):
            if operation == 'act':
                self.kw.append(kw)
                rows = []
                for n, (name, data, more) in enumerate(self.files):
                    if data is not None: Path(kw['download_to'][n]).write_bytes(data)
                    rows.append({'name': name, 'bytes': len(data or b''), 'pages': 0, 'read': True, 'saved_as': name, 'error': None, **({'slot': n} if data is not None else {}), **more})
                return {'ok': True, 'snapshot': {**self.p.snap, 'text': '[This step downloaded a file. Its text follows]\nTERMS\n\n--- the page ---\nReview', 'downloads': rows}, 'progress': {}, 'fills': []}
            if operation == 'save_file':
                return self.save(kw['save_to'])
            return real(s, operation, **kw)
        m = mock.patch.object(self.p, 'run', run); m.start(); self.addCleanup(m.stop)
        self.p.snap.update({'url': SITE + '/sign/app', 'title': 'Review and sign documents', 'text': 'Review', 'controls': [control('e1', 'button', 'Download')], 'driver': '0.51.0'})

    def press(self, rid='download-0001'):
        p = self.b.call('prepare', {'id': self.sid, 'request_id': rid, 'fresh_read': True, 'steps': [{'kind': 'click', 'ref': 'e1'}]})
        return self.b.call('review', {'id': p['id']})

    def inbox(self): return sorted(x.name for x in (self.run_dir / 'inbox').iterdir())


class Downloaded(Base):
    def test_it_is_in_the_library_and_goes_into_the_chat_as_the_file_it_is(self):
        self.files = [('Complete_with_Sign_Intake_Packet_- (1).pdf', PDF, {}), ('list.csv', CSV, {})]
        out = self.press(); snap = out['result']['snapshot']
        self.assertEqual(out['status'], 'completed')
        one, two = (d['library'] for d in snap['downloads'])
        self.assertEqual(self.lib.original_bytes(one)[0], PDF); self.assertEqual(self.lib.original_bytes(two)[0], CSV)
        it = self.lib.item(one); self.assertEqual((it['title'], it['source']), ('Complete_with_Sign_Intake_Packet_- (1).pdf', 'web'))
        self.assertTrue(snap['text'].startswith('["Complete_with_Sign_Intake_Packet_- (1).pdf" is in the owner\'s library now, item ' + one), snap['text'][:200])
        self.assertIn('call chat_send_file with item=' + one, out['result']['note']); self.assertIn('TERMS', snap['text'])
        self.assertNotIn('slot', snap['downloads'][0]); self.assertEqual(self.inbox(), [])
        r = self.b.call('chat_file', {'item': one})
        self.assertEqual((r['sent'], self.sent[0][0], self.sent[0][1]), (True, PDF, 'Complete_with_Sign_Intake_Packet_- (1).pdf'))
        self.assertEqual(self.b.call('chat_file', {'find': 'intake packet'})['pick'], one)      # found by its words later

    def test_the_same_file_twice_is_one_item(self):
        self.files = [('a.pdf', PDF, {})]
        a = self.press()['result']['snapshot']['downloads'][0]['library']; b = self.press('download-0002')['result']['snapshot']['downloads'][0]['library']
        self.assertEqual(a, b)

    def test_an_old_browser_program_is_named_and_nothing_is_promised(self):
        f = self.b.web_files(); s = {**self.b.session(self.sid), 'provider_id': 'home:pc:x'}
        r = f.after_step(s, {'ok': True, 'snapshot': {'url': SITE, 'text': 'page', 'downloads': [{'name': 'a.pdf', 'saved_as': 'a.pdf', 'error': None}]}}, f.slots(s))
        self.assertFalse(r['snapshot']['downloads'][0]['library'])
        self.assertIn('on the owner\'s PC is too old to send files: it needs version 1.9.8', r['note']); self.assertIn('Do not offer to copy', r['note'])

    def test_too_large_and_unfinished_are_said(self):
        self.files = [('big.zip', None, {'not_sent': 'too_large'}), ('slow.zip', None, {'error': 'not_finished', 'saved_as': None})]
        note = self.press()['result']['note']
        self.assertIn('larger than the 25 MB', note); self.assertIn('had not finished downloading', note)

    def test_a_health_portal_keeps_nothing_by_itself(self):
        with self.b.db() as db: db.execute("UPDATE sessions SET health='Example Clinic' WHERE id=?", (self.sid,))
        self.assertEqual(self.b.web_files().slots(self.b.session(self.sid)), [])

    def test_a_step_without_a_download_is_as_before(self):
        out = self.press(); self.assertEqual(self.inbox(), []); self.assertNotIn('library', out['result'].get('note') or '')
        self.assertEqual(len(self.kw[0]['download_to']), 3)
        self.assertTrue(all(W.re.fullmatch(r'web-[a-f0-9]{32}\.bin', Path(x).name) for x in self.kw[0]['download_to']))


class OpenInTheTab(Base):
    def test_the_pdf_in_the_tab(self):
        self.save = lambda to: (Path(to).write_bytes(PDF), {'ok': True, 'file': {'name': '', 'title': 'Agreement 2027', 'bytes': len(PDF)}, 'url': SITE + '/x'})[1]
        r = self.b.call('web_save_file', {'from': 'page', 'id': self.sid})
        self.assertEqual((r['saved'], r['name']), (True, 'Agreement 2027.pdf')); self.assertEqual(self.lib.original_bytes(r['item'])[0], PDF)
        self.assertIn('chat_send_file with item=' + r['item'], r['note']); self.assertEqual(self.inbox(), [])

    def test_no_pdf_is_open(self):
        self.save = lambda to: {'ok': False, 'kind': 'no_document', 'url': SITE}
        r = self.b.call('web_save_file', {'from': 'page', 'id': self.sid})
        self.assertFalse(r['saved']); self.assertIn('press it', r['note']); self.assertIn('saved in the library by itself', r['note'])


class OnTheComputer(Base):
    def setUp(self):
        super().setUp()
        self.have = [('Complete_Intake_Packet_- (1).pdf', PDF, 200), ('Complete_Intake_Packet_.pdf', PDF + b'2', 100), ('budget.xlsx', b'PK\x03\x04x', 50)]
        self.version = '1.9.8'
        L = self.b.lanes
        for name, f in (('machines', lambda: [{'name': 'pc', 'online': True, 'version': self.version, 'last_seen_s': 1}]), ('pick_machine', lambda site=None, want=None: {'name': 'pc', 'online': True, 'version': self.version}),
                        ('submit', self.submit)):
            m = mock.patch.object(L, name, f); m.start(); self.addCleanup(m.stop)

    def submit(self, machine, op, payload, timeout=0, grace=0):
        self.assertEqual((machine, op), ('pc', 'downloads'))
        if payload.get('name'):
            data = next(d for n, d, _ in self.have if n == payload['name']); Path(payload['to']).write_bytes(data)
            return json.dumps({'ok': True, 'file': {'name': payload['name'], 'bytes': len(data)}}), 'ok'
        words = W.chat_file.plain(payload['find']).split()
        rows = [{'name': n, 'bytes': len(d), 'at': t} for n, d, t in self.have if all(w in W.chat_file.plain(n) for w in words)]
        return json.dumps({'ok': True, 'total': len(rows), 'files': rows}), 'ok'

    def test_by_its_exact_name_then_into_the_chat(self):
        r = self.b.call('web_save_file', {'from': 'downloads', 'name': 'Complete_Intake_Packet_- (1).pdf', 'machine': 'pc'})
        self.assertTrue(r['saved']); self.assertEqual(self.lib.original_bytes(r['item'])[0], PDF)
        self.assertTrue(self.b.call('chat_file', {'item': r['item']})['sent']); self.assertEqual(self.sent[0][0], PDF)

    def test_words_that_fit_one_several_or_none(self):
        self.assertTrue(self.b.call('web_save_file', {'from': 'downloads', 'name': 'budget'})['saved'])
        several = self.b.call('web_save_file', {'from': 'downloads', 'name': 'intake packet'})
        self.assertFalse(several['saved']); self.assertEqual(len(several['files']), 2); self.assertIn('Several files', several['note'])
        none = self.b.call('web_save_file', {'from': 'downloads', 'name': 'passport'})
        self.assertFalse(none['saved']); self.assertEqual(len(none['files']), 3); self.assertIn('No file', none['note'])
        self.assertEqual(len(self.b.call('web_save_file', {'from': 'downloads'})['files']), 3)

    def test_an_old_program(self):
        self.version = '1.9.7'
        r = self.b.call('web_save_file', {'from': 'downloads', 'name': 'budget'})
        self.assertFalse(r['saved']); self.assertIn('needs version 1.9.8', r['note'])


if __name__ == '__main__':
    unittest.main()
