"""Relay 2 (Dec 1): the 2.2 MB PDF send that was refused, a display name, and what stays refused."""
import base64
from email.message import EmailMessage
from email.headerregistry import Address
from email import policy
from email.parser import BytesParser
import hashlib
from pathlib import Path
import tempfile
import unittest
import relay

PDF = b'%PDF-1.7\n' + bytes(range(256)) * 9000   # ~2.3 MB, like the approved attachment


class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.calls = []
        self.worker = relay.Relay(Path(self.temp.name), lambda w, r, p: self.calls.append((w, r)) or {})

    def message(self, name=None, files=((PDF, 'Report.pdf'),), sender=relay.ACCOUNT):
        m = EmailMessage(policy=policy.SMTP)
        m['From'] = Address(display_name=name, addr_spec=sender) if name else sender
        m['To'] = 'owner@example.com'; m['Subject'] = 'Files'; m['Message-ID'] = '<procurator-' + 'b' * 16 + '@' + relay.ACCOUNT.rsplit('@', 1)[1] + '>'
        m.set_content('See attached.')
        for data, filename in files:
            m.add_attachment(data, maintype='application', subtype='pdf', filename=filename)
        return m.as_bytes()

    def send(self, raw):
        return self.worker.execute({'action': 'send', 'id': 'b' * 16, 'raw': base64.b64encode(raw).decode(),
                                    'sha256': hashlib.sha256(raw).hexdigest(), 'password': 'private-app-password'})

    def test_two_pdfs_with_display_name_are_sent_intact(self):
        raw = self.message('the owner, MD', ((PDF, 'Report.pdf'), (b'%PDF-1.4 small', 'Note.pdf')))
        self.assertGreater(len(raw), 65536)
        self.assertEqual(self.send(raw)['status'], 'sent')
        wire = BytesParser(policy=policy.default).parsebytes(self.calls[0][0])
        self.assertEqual(wire['From'].addresses[0].display_name, 'the owner, MD')
        got = [(p.get_filename(), p.get_payload(decode=True)) for p in wire.iter_attachments()]
        self.assertEqual(got, [('Report.pdf', PDF), ('Note.pdf', b'%PDF-1.4 small')])

    def test_the_message_id_carries_the_accounts_own_domain(self):
        # Dec 3: an iCloud account can be @me.com or @mac.com; the broker writes the sender's own domain into the Message-ID.
        saved = relay.ACCOUNT
        try:
            relay.ACCOUNT = 'someone@me.com'
            raw = self.message(sender='someone@me.com')
            self.assertEqual(self.send(raw)['status'], 'sent')
            wrong = raw.replace(b'@me.com>', b'@icloud.com>')
            with self.assertRaisesRegex(ValueError, 'identity'):
                relay.validate({'action': 'send', 'id': 'b' * 16, 'raw': base64.b64encode(wrong).decode(), 'sha256': hashlib.sha256(wrong).hexdigest()})
        finally:
            relay.ACCOUNT = saved

    def test_accented_name_and_plain_text_still_work(self):
        self.assertEqual(self.send(self.message('the owner', files=()))['status'], 'sent')

    def test_still_refused(self):
        bad = [self.message(sender='other@icloud.com'), self.message('Evil <x@y.com>'),
               self.message(files=[(b'x', 'f%d.pdf' % i) for i in range(11)])]
        html = EmailMessage(policy=policy.SMTP); html['From'] = relay.ACCOUNT; html['To'] = 'o@example.com'; html['Subject'] = 's'
        html['Message-ID'] = '<procurator-' + 'b' * 16 + '@' + relay.ACCOUNT.rsplit('@', 1)[1] + '>'; html.set_content('<b>x</b>', subtype='html')
        bad.append(html.as_bytes())
        for raw in bad:
            with self.assertRaises(ValueError):
                self.send(raw)
        self.assertEqual(self.calls, [])

    def test_size_ceiling_and_check_reports_features(self):
        with self.assertRaises(ValueError):
            relay.validate({'action': 'send', 'id': 'b' * 16, 'raw': base64.b64encode(b'x' * (relay.MAX_BYTES + 1)).decode(), 'sha256': '0' * 64})
        ready = relay.Relay(Path(self.temp.name), lambda *a: {}).execute({'action': 'check', 'password': 'private-app-password'})
        self.assertEqual((ready['relay_version'], ready['features']), (4, ['attachments', 'display_name', 'threading', 'outcomes', 'recipients50']))


class Threading(unittest.TestCase):
    """Relay 3 (Dec 23): every iCloud reply since Dec 21 carried In-Reply-To and References and was refused before it was recorded."""
    setUp, message, send = Tests.setUp, Tests.message, Tests.send
    LONG = '<' + 'SN6PR0102MB3456A1B2C3D4E5F6A7B8C9D0E1F2A' + '@SN6PR0102MB3456.prod.exchangelabs.example.com>'   # Outlook length

    def reply(self, *lines):
        return b''.join(line.encode() + b'\r\n' for line in lines) + self.message(files=())

    def test_a_reply_is_sent_with_its_thread_headers_as_written(self):
        ids = ['<first-1@example.com>', self.LONG]
        raw = self.reply('In-Reply-To: ' + self.LONG, 'References: ' + '\r\n '.join(ids))
        self.assertEqual(self.send(raw)['status'], 'sent')
        wire = self.calls[0][0]
        self.assertIn(b'In-Reply-To: ' + self.LONG.encode() + b'\r\n', wire)      # not refolded, not turned into an encoded word
        self.assertNotIn(b'=?', wire.split(b'\r\n\r\n')[0])
        self.assertEqual(str(BytesParser(policy=policy.default).parsebytes(wire)['References']).split(), ids)

    def test_other_thread_headers_stay_refused(self):
        good = 'In-Reply-To: <a@example.com>'
        for lines in ((good, good), ('In-Reply-To: <a@example.com> <b@example.com>',), ('In-Reply-To: a@example.com',), ('In-Reply-To: ',),
                      ('References: ' + ' '.join('<%d@example.com>' % i for i in range(31)),), (good, 'X-Other: 1'), (good, 'Reply-To: x@example.com'),
                      ('References: <a@example.com> words',)):
            with self.assertRaises(relay.Refused):
                self.send(self.reply(*lines))
        self.assertEqual(self.calls, [])

    def test_a_refusal_is_recorded_nowhere_and_says_why_without_message_text(self):
        with self.assertRaisesRegex(relay.Refused, '^Unexpected email header.$'):
            self.send(self.reply('X-Other: 1'))
        self.assertEqual(self.worker.execute({'action': 'status', 'id': 'b' * 16})['status'], 'not_recorded')
        saved = relay.validate
        try:
            def leaky(request): raise ValueError('bad header: someone@example.com wrote <secret>')
            relay.validate = leaky
            with self.assertRaisesRegex(relay.Refused, '^The message did not pass the relay checks.$'):
                self.send(self.message(files=()))
        finally:
            relay.validate = saved


class AppleStandIn:
    """A mail server on this machine for the relay's own sending code: it takes or refuses what a test asks for."""
    def __init__(self, mode='ok', refuse=()):
        import socketserver, threading
        outer = self
        self.mode, self.refuse, self.got = mode, set(refuse), []

        class Handler(socketserver.StreamRequestHandler):
            def say(self, text):
                self.wfile.write(text.encode() + b'\r\n')
                self.wfile.flush()

            def handle(self):
                self.say('220 stand-in')
                rcpts = []
                while True:
                    line = self.rfile.readline().decode('utf-8', 'replace').rstrip('\r\n')
                    if not line:
                        return
                    word = line.upper()
                    if word.startswith('EHLO'):
                        self.wfile.write(b'250-stand-in\r\n250-8BITMIME\r\n250 AUTH PLAIN LOGIN\r\n')
                        self.wfile.flush()
                    elif word.startswith('AUTH'):
                        self.say('535 5.7.8 refused' if outer.mode == 'password' else '235 ok')
                    elif word.startswith('MAIL FROM'):
                        self.say('550 5.7.1 refused' if outer.mode == 'sender' else '250 ok')
                    elif word.startswith('RCPT TO'):
                        addr = line[line.index('<') + 1:line.index('>')]
                        if outer.mode == 'later':
                            self.say('450 4.2.0 try later')
                        elif addr in outer.refuse:
                            self.say('550 5.1.1 unknown')
                        else:
                            rcpts.append(addr)
                            self.say('250 ok')
                    elif word == 'DATA':
                        self.say('354 go')
                        data = []
                        while True:
                            part = self.rfile.readline()
                            if not part or part == b'.\r\n':
                                break
                            data.append(part[1:] if part.startswith(b'.') else part)
                        if outer.mode == 'drop':
                            return
                        if outer.mode == 'message':
                            self.say('552 5.3.4 refused')
                            continue
                        outer.got.append((rcpts, b''.join(data)))
                        self.say('250 queued')
                    elif word == 'QUIT':
                        self.say('221 bye')
                        return
                    else:
                        self.say('250 ok')

        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True
        self.server = Server(('127.0.0.1', 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Outcomes(unittest.TestCase):
    """Relay 4 (Dec 23): a send Apple's server certainly did not take is "not_sent" with the reason. Before, a revoked password, a
    refused message or a server that could not be reached all ended "send_uncertain" for ever. Only a connection lost after the
    message text was handed over is unknown. The relay's real sending code talks to a mail server on this machine."""
    message = Tests.message

    def relay(self, mode='ok', refuse=(), port=None):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.apple = AppleStandIn(mode, refuse)
        self.addCleanup(self.apple.close)
        saved = (relay.SMTP_HOST, relay.SMTP_PORT, relay.smtplib.SMTP.starttls)
        self.addCleanup(lambda: (setattr(relay, 'SMTP_HOST', saved[0]), setattr(relay, 'SMTP_PORT', saved[1]), setattr(relay.smtplib.SMTP, 'starttls', saved[2])))
        relay.SMTP_HOST, relay.SMTP_PORT = '127.0.0.1', port or self.apple.port
        relay.smtplib.SMTP.starttls = lambda self, **kw: (220, b'ready')      # the stand-in speaks plainly; everything else is the real code
        return relay.Relay(Path(self.temp.name))

    def request(self, raw=None):
        raw = raw or self.message(files=())
        return {'action': 'send', 'id': 'b' * 16, 'raw': base64.b64encode(raw).decode(), 'sha256': hashlib.sha256(raw).hexdigest(), 'password': 'private-app-password'}

    def test_a_good_send_arrives_whole(self):
        worker = self.relay()
        self.assertEqual(worker.execute(self.request())['status'], 'sent')
        self.assertEqual(len(self.apple.got), 1)
        self.assertIn(b'See attached.', self.apple.got[0][1])

    def test_certain_failures_are_not_sent_with_a_reason_and_never_tried_again(self):
        for mode, reason in (('password', 'app-specific password'), ('sender', 'refused the sender (code 550)'), ('later', 'refused every recipient (code 450)'),
                             ('message', 'refused the message (code 552)')):
            with self.subTest(mode):
                worker = self.relay(mode)
                first = worker.execute(self.request())
                self.assertEqual(first['status'], 'not_sent')
                self.assertIn(reason, first['receipt']['reason'])
                self.apple.mode = 'ok'
                self.assertEqual(worker.execute(self.request()), first)                                # the same ID is final
                self.assertEqual(worker.execute({'action': 'status', 'id': 'b' * 16}), first)
                self.assertEqual(self.apple.got, [])

    def test_an_unreachable_server_is_not_sent(self):
        import socket
        free = socket.socket()
        free.bind(('127.0.0.1', 0))
        port = free.getsockname()[1]
        free.close()
        out = self.relay(port=port).execute(self.request())
        self.assertEqual((out['status'], out['receipt']['reason']), ('not_sent', "Apple's mail server could not be reached."))

    def test_a_connection_lost_after_the_text_was_handed_over_stays_unknown(self):
        worker = self.relay('drop')
        self.assertEqual(worker.execute(self.request())['status'], 'send_uncertain')
        self.apple.mode = 'ok'
        self.assertEqual(worker.execute(self.request())['status'], 'send_uncertain')                  # never sent a second time
        self.assertEqual(self.apple.got, [])

    def test_one_refused_recipient_is_a_partial_send(self):
        raw = self.message(files=()).replace(b'To: owner@example.com', b'To: owner@example.com, gone@example.com')
        out = self.relay(refuse=['gone@example.com']).execute(self.request(raw))
        self.assertEqual((out['status'], out['receipt']['refused_recipients']), ('partially_sent', ['gone@example.com']))

    def test_fifty_recipients_and_no_more(self):
        many = lambda n: self.message(files=()).replace(b'To: owner@example.com', b'To: ' + b', '.join(b'p%d@example.com' % i for i in range(n)))
        worker = self.relay()
        self.assertEqual(worker.execute(self.request(many(50)))['status'], 'sent')
        self.assertEqual(len(self.apple.got[0][0]), 50)
        with self.assertRaises(relay.Refused):
            relay.Relay(Path(self.temp.name) / 'other').execute(self.request(many(51)))

    def test_the_check_says_why_it_is_unavailable(self):
        out = self.relay('password').execute({'action': 'check', 'password': 'private-app-password'})
        self.assertEqual(out['status'], 'unavailable')
        self.assertIn('app-specific password', out['reason'])


if __name__ == '__main__':
    unittest.main()
