import mail_test_env  # noqa: F401  (0.47.6: fixture owner settings, before the broker loads)
import imaplib
import json
import socket
import ssl
import unittest

import mail_errors


class Explain(unittest.TestCase):
    def kind(self, error, action='icloud_list'):
        return mail_errors.explain(error, action)

    def test_auth_failure_tells_owner_to_replace_app_password(self):
        kind, msg = self.kind(imaplib.IMAP4.error(b'[AUTHENTICATIONFAILED] Authentication failed.'))
        self.assertEqual(kind, 'auth')
        self.assertIn('app-specific password', msg)
        self.assertIn('iCloud', msg)

    def test_account_in_args_names_icloud(self):
        ctx = mail_errors.context_of({'action': 'list', 'args': {'account': 'icloud', 'query': 'secret words'}})
        self.assertEqual(ctx, 'list icloud')
        self.assertIn('iCloud', mail_errors.explain(socket.timeout('timed out'), ctx)[1])

    def test_classes(self):
        cases = [(socket.timeout('timed out'), 'timeout'), (TimeoutError(), 'timeout'), (ssl.SSLError('bad'), 'tls'),
                 (socket.gaierror(-2, 'Name or service not known'), 'network'), (ConnectionRefusedError(), 'network'),
                 (FileNotFoundError('/var/lib/x'), 'not_configured'), (PermissionError('x'), 'permissions'),
                 (KeyError('password'), 'bad_settings'), (imaplib.IMAP4.error('BAD command'), 'imap'),
                 (RuntimeError('iCloud folders could not be listed.'), 'provider'), (ZeroDivisionError(), 'internal')]
        for error, want in cases:
            self.assertEqual(self.kind(error)[0], want, repr(error))

    def test_never_echoes_secrets_or_raw_server_text(self):
        for error in [imaplib.IMAP4.error('LOGIN failed for owner@example.com password=abcd-efgh-ijkl-mnop'), KeyError('abcd-efgh-ijkl-mnop')]:
            msg = self.kind(error)[1]
            self.assertNotIn('abcd-efgh', msg)
            self.assertNotIn('@example.com', msg)

    def test_runtime_error_with_address_is_not_echoed(self):
        self.assertEqual(self.kind(RuntimeError('failed for someone@example.com'))[0], 'internal')


class Log(unittest.TestCase):
    def test_log_line_scrubs_and_locates(self):
        try:
            raise imaplib.IMAP4.error('LOGIN someone@example.com password: hunter2 app abcd-efgh-ijkl-mnop')
        except Exception as error:
            line = mail_errors.log_line('icloud_list', 'a1b2c3', error)
        self.assertIn('ref=a1b2c3', line)
        self.assertIn('error', line)
        self.assertIn('test_mail_errors.py', line)
        for leaked in ('someone@example.com', 'hunter2', 'abcd-efgh'):
            self.assertNotIn(leaked, line)


class Handler(unittest.TestCase):
    def test_broker_handler_uses_explain(self):
        with open(__file__.replace('test_mail_errors.py', 'broker.py')) as f:
            source = f.read()
        self.assertIn('mail_errors.explain(error, context)', source)
        self.assertIn("'error_kind': kind", source)
        self.assertNotIn("except Exception:\n                        result = {'ok': False, 'error': 'Mail operation could not complete.", source)


if __name__ == '__main__':
    unittest.main()
