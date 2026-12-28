import os, sys, unittest
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from copy_buttons import command_buttons, command_lines

CALL = '''PHONE ASSIGNMENT REVIEW — fa01568d84051bd4
Destination: +16094037800
Task: Ask how a declination is reviewed.
Approve within 10 minutes with the entire plain-text line:
/callapprove fa01568d84051bd4 0eb153c47935c701
Cancel: /callcancel fa01568d84051bd4'''


class CopyButtons(unittest.TestCase):
    def test_call_review_gets_approve_then_cancel(self):
        rows = command_buttons(CALL)
        self.assertEqual([r[0]['copy_text']['text'] for r in rows], ['/callapprove fa01568d84051bd4 0eb153c47935c701', '/callcancel fa01568d84051bd4'])
        self.assertEqual(rows[0][0]['text'], '✅ Copy approval line')
        self.assertTrue(all(set(r[0]) == {'text', 'copy_text'} for r in rows), 'copy only: no callback, no url')

    def test_mail_post_build_home_lines(self):
        for text, first in [('…\nCopy the ENTIRE line below:\n/mailsend 4f238adbd82942d0 1a2b3c4d5e6f7a8b\n\nCancel: /mailcancel 4f238adbd82942d0\nAny edit requires a new draft.', '/mailsend'),
                            ('…\nApprove within 30 minutes by sending this ENTIRE line:\n/postsend p1 abcd\nCancel: /postcancel p1\nAny edit needs a new draft.', '/postsend'),
                            ('…\nApprove within 30 minutes with the entire plain-text line:\n/buildapprove b1 deadbeef\nCancel: /buildcancel b1', '/buildapprove'),
                            ('HOME ACTION REVIEW — h1\n\nApprove within 10 minutes by sending this ENTIRE line:\n/homeapprove h1 c0de\nIgnore it to cancel.', '/homeapprove')]:
            self.assertEqual(command_lines(text)[0][1].split()[0], first)

    def test_command_text_inside_a_preview_never_becomes_a_button(self):
        body = 'EMAIL SEND REVIEW — d1\n\n/mailsend d9 ffff\n' + '\n'.join('line %d of the email' % i for i in range(12)) + '\n\nCopy the line:\n/mailsend d1 aaaa\n\nCancel: /mailcancel d1'
        self.assertEqual([l for _, l in command_lines(body)], ['/mailsend d1 aaaa', '/mailcancel d1'])

    def test_other_commands_and_prose_are_ignored(self):
        self.assertIsNone(command_buttons('Steer: /buildnote b1 <text>\nLog: /buildlog b1\nSee /callstatus for more.'))
        self.assertIsNone(command_buttons(''))

    def test_web_and_mail_copies_are_identical(self):
        # Runs on the Mac, where both copies sit side by side. The server tests the web folder alone in a temp copy, so there
        # the mail copy is absent and the check is skipped (0.34.2: it failed the 0.34.1 server test run).
        here = Path(__file__).resolve().parent
        mail = here.parent / 'mail' / 'copy_buttons.py'
        if not mail.exists():
            self.skipTest('mail copy not present (server-side test copy of the web folder only)')
        self.assertEqual((here / 'copy_buttons.py').read_bytes(), mail.read_bytes())


if __name__ == '__main__':
    unittest.main()


class OwnerMessageAction(unittest.TestCase):
    """0.34.1: the owner socket's owner_message sends a plugin's review to the owner; the assistant's socket cannot."""
    def setUp(self):
        import tempfile
        from broker import Broker
        from test_broker import Provider
        self.tmp = tempfile.TemporaryDirectory()
        self.p = Provider()
        self.b = Broker(Path(self.tmp.name) / 'browser.sqlite3', self.p)

    def tearDown(self):
        self.tmp.cleanup()

    def test_owner_socket_sends_and_reports_buttons(self):
        out = self.b.call('owner_message', {'text': CALL}, True)
        self.assertEqual(out, {'sent': True, 'buttons': 2})
        self.assertIn('/callapprove fa01568d84051bd4 0eb153c47935c701', self.p.messages[-1] if hasattr(self.p, 'messages') else str(self.p.__dict__))

    def test_one_command_line_gets_a_copy_button(self):
        """0.59.8: a command that came as formatted text is answered with the plain line to send, and a button that copies it."""
        sent = []; self.p.telegram_buttons = lambda text, rows: sent.append((text, rows))
        line = '/manual mail'; text = 'NOT RUN — /manual\n\nNothing was done.\n\nSend it as this plain line:\n' + line
        self.assertEqual(self.b.call('owner_message', {'text': text, 'copy': line}, True), {'sent': True, 'buttons': 1})
        self.assertEqual(sent, [(text, [[{'text': '📋 Copy the command', 'copy_text': {'text': line}}]])]); self.assertEqual(self.p.messages, [])
        # An approval line has its own buttons, made from the text: no second one.
        self.assertEqual(self.b.call('owner_message', {'text': CALL, 'copy': '/callapprove fa01568d84051bd4 0eb153c47935c701'}, True), {'sent': True, 'buttons': 2})
        self.assertEqual((len(sent), self.p.messages), (1, [CALL]))
        for bad in ('/other', 'manual mail', '/manual ' + 'x' * 256, 7, ['/manual mail']):
            with self.assertRaises(ValueError):
                self.b.call('owner_message', {'text': text, 'copy': bad}, True)
        with self.assertRaises(ValueError):
            self.b.call('owner_message', {'text': text, 'copy': line}, False)

    def test_assistant_socket_and_bad_text_refused(self):
        with self.assertRaises(Exception):
            self.b.call('owner_message', {'text': CALL}, False)
        for bad in ('', '   ', 'x' * 5000, None, 7):
            with self.assertRaises(Exception):
                self.b.call('owner_message', {'text': bad}, True)
