"""0.34.2: iCloud sign-ins are governed (reuse, one retry, cooldown) so Apple's UNAVAILABLE throttle is not prolonged."""
import mail_test_env  # noqa: F401  (0.47.6: fixture owner settings, before the broker loads)
import imaplib
import json
import tempfile
import unittest
from pathlib import Path

import icloud_mail
import mail_errors

UNAVAILABLE = imaplib.IMAP4.error(b'[UNAVAILABLE] Service temporarily unavailable')


class FakeClient:
    def __init__(self, login_error=None):
        self.login_error, self.logins, self.closed, self.noops = login_error, 0, False, 0

    def login(self, user, password):
        self.logins += 1
        if self.login_error:
            raise self.login_error
        return 'OK', [b'ok']

    def noop(self):
        self.noops += 1
        return ('OK', [b'']) if not self.closed else (_ for _ in ()).throw(OSError('gone'))

    def logout(self):
        self.closed = True

    def shutdown(self):
        self.closed = True


class Clock:
    def __init__(self):
        self.t = 1000.0
        self.slept = []

    def now(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


CONFIG = {'username': 'u', 'password': 'p'}


class Governor(unittest.TestCase):
    def setUp(self):
        icloud_mail._drop()
        icloud_mail._SESSION.update(cool_until=0.0, strikes=0, last=0.0)
        self.clock = Clock()
        self.opened = []

    def opener(self, *errors):
        errors = list(errors)
        def make():
            c = FakeClient(errors.pop(0) if errors else None)
            self.opened.append(c)
            return c
        return make

    def session(self, opener):
        return icloud_mail._session(CONFIG, 'k', now=self.clock.now, sleep=self.clock.sleep, opener=opener)

    def test_reuses_a_fresh_session_instead_of_signing_in_again(self):
        o = self.opener()
        first = self.session(o)
        self.clock.t += 30
        icloud_mail._SESSION['last'] = self.clock.t - 10
        self.assertIs(self.session(o), first)
        self.assertEqual(len(self.opened), 1)

    def test_stale_session_is_closed_and_replaced(self):
        o = self.opener()
        first = self.session(o)
        self.clock.t += icloud_mail.IDLE_REUSE + 5
        second = self.session(o)
        self.assertIsNot(second, first)
        self.assertTrue(first.closed)

    def test_one_retry_then_success(self):
        c = self.session(self.opener(UNAVAILABLE))
        self.assertEqual(self.clock.slept, [icloud_mail.RETRY_WAIT])
        self.assertEqual(c.logins, 1)
        self.assertEqual(icloud_mail.session_status(self.clock.now)['refused_signins_in_a_row'], 0)

    def test_cooldown_stops_further_signins_and_grows(self):
        with self.assertRaises(icloud_mail.ICloudBusy) as caught:
            self.session(self.opener(UNAVAILABLE, UNAVAILABLE))
        self.assertEqual(caught.exception.retry_after, icloud_mail.COOLDOWNS[0])
        before = len(self.opened)
        with self.assertRaises(icloud_mail.ICloudBusy):
            self.session(self.opener())
        self.assertEqual(len(self.opened), before, 'no sign-in during the cooldown')
        self.clock.t += icloud_mail.COOLDOWNS[0] + 1
        with self.assertRaises(icloud_mail.ICloudBusy) as caught:
            self.session(self.opener(UNAVAILABLE, UNAVAILABLE))
        self.assertEqual(caught.exception.retry_after, icloud_mail.COOLDOWNS[1])
        self.clock.t += icloud_mail.COOLDOWNS[1] + 1
        self.session(self.opener())
        self.assertEqual(icloud_mail.session_status(self.clock.now), {'open': True, 'cooldown_seconds': 0, 'refused_signins_in_a_row': 0})

    def test_wrong_password_is_not_retried(self):
        with self.assertRaises(imaplib.IMAP4.error):
            self.session(self.opener(imaplib.IMAP4.error(b'[AUTHENTICATIONFAILED] Authentication failed.')))
        self.assertEqual(self.clock.slept, [])
        self.assertEqual(icloud_mail.session_status(self.clock.now)['cooldown_seconds'], 0)

    def test_busy_is_explained_without_blaming_the_password(self):
        kind, message = mail_errors.explain(icloud_mail.ICloudBusy(180), 'icloud_list')
        self.assertEqual(kind, 'busy')
        self.assertIn('about 3 minutes', message)
        self.assertIn('password is fine', message)
        self.assertEqual(mail_errors.explain(UNAVAILABLE, 'list icloud')[0], 'busy')


class Connect(unittest.TestCase):
    def setUp(self):
        icloud_mail._drop()
        icloud_mail._SESSION.update(cool_until=0.0, strikes=0, last=0.0)
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'icloud.json'
        self.path.write_text(json.dumps(CONFIG))
        self.made = []
        def opener(*a, **k):
            c = FakeClient()
            self.made.append(c)
            return c
        self.real = icloud_mail.imaplib.IMAP4_SSL
        icloud_mail.imaplib.IMAP4_SSL = opener

    def tearDown(self):
        icloud_mail.imaplib.IMAP4_SSL = self.real
        icloud_mail._drop()
        self.tmp.cleanup()

    def test_two_calls_one_signin_and_errors_drop_the_session(self):
        box = icloud_mail.ICloudMailbox(self.path)
        with box.connect():
            pass
        with box.connect():
            pass
        self.assertEqual(len(self.made), 1)
        with self.assertRaises(RuntimeError):
            with box.connect():
                raise RuntimeError('protocol trouble')
        self.assertTrue(self.made[0].closed)
        with box.connect():
            pass
        self.assertEqual(len(self.made), 2)

    def test_caller_value_error_keeps_the_session(self):
        box = icloud_mail.ICloudMailbox(self.path)
        with self.assertRaises(ValueError):
            with box.connect():
                raise ValueError('bad folder id')
        with box.connect():
            pass
        self.assertEqual(len(self.made), 1)

    def test_lock_is_released_after_errors(self):
        box = icloud_mail.ICloudMailbox(self.path)
        with self.assertRaises(KeyError):
            with box.connect():
                raise KeyError('x')
        self.assertTrue(icloud_mail._GATE.acquire(timeout=1))
        icloud_mail._GATE.release()


if __name__ == '__main__':
    unittest.main()
