"""mail 0.9.8 (Dec 1): a long email was refused ("body: must not have more than 2200 characters"). A long email is reviewed in
up to 4 Telegram messages, every character exactly; the /mailsend line only in the last part; a failed part leaves the draft
unapproved."""
import mail_test_env  # noqa: F401
import importlib.util
import random
import tempfile
import unittest
from pathlib import Path

from test_broker import Fake


def load():
    spec = importlib.util.spec_from_file_location('mailbroker0980', Path(__file__).with_name('broker.py'))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def rebuild(m, parts):
    """The email text the owner reads, put back together from the parts' own markers."""
    out = ''
    for i, text in enumerate(parts):
        body = text.split('\n\n', 1)[1]
        if 'ends at a line break' in body:
            out += body.rsplit('\n\n— part', 1)[0] + '\n'
        elif 'ends INSIDE a line' in body:
            out += body.rsplit('\n\n— part', 1)[0]
        else:
            out += body.rsplit('\n\nThis review is', 1)[0] if 'This review is' in body else body.rsplit('\n\nCopy the ENTIRE', 1)[0]
    return out


class Long(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.m = load(); self.p = Fake(); self.p.icloud_ready = True
        self.b = self.m.Broker(Path(self.tmp.name) / 'mail.db', self.p)
        para = ('Please review both documents and tell me how they may change the plan, the schedule, the budget, '
                'or the other points we discussed. ')
        self.body = 'Hi Alex,\n\n' + '\n\n'.join(para * 3 for _ in range(14)) + '\n\nThank you,\nSam'
        self.args = {'request_id': 'alex-long-0001', 'account': 'icloud', 'to': ['alex@example.com'], 'subject': 'Re: Follow up', 'body': self.body}

    def test_a_long_email_is_accepted_and_reviewed_in_parts_exactly(self):
        self.assertGreater(len(self.body), 2200)
        d = self.b.call('create', self.args)
        self.b.call('review', {'id': d['id']})
        parts = self.p.reviews
        self.assertTrue(2 <= len(parts) <= 4, len(parts))
        for i, text in enumerate(parts, 1):
            self.assertLessEqual(self.m.units(text), 4096)
            self.assertIn('part %d of %d' % (i, len(parts)), text.split('\n')[0])
        self.assertEqual(sum('/mailsend' in t for t in parts), 1); self.assertIn('/mailsend', parts[-1])
        self.assertIn('read all %d before approving' % len(parts), parts[-1])
        self.assertEqual(rebuild(self.m, parts), self.m.preview(self.b.call('get', {'id': d['id']})['draft']))
        self.assertEqual(self.b.call('send', {'id': d['id'], 'hash': d['hash']}, True)['status'], 'sent')

    def test_a_short_email_is_still_one_message(self):
        d = self.b.call('create', {**self.args, 'request_id': 'alex-short-01', 'body': 'Hi Alex,\n\nWednesday at 4 works.\n\nSam'})
        self.b.call('review', {'id': d['id']})
        self.assertEqual(len(self.p.reviews), 1); self.assertNotIn('part 1 of', self.p.reviews[0])

    def test_blank_lines_and_a_line_longer_than_a_part_survive_exactly(self):
        m = self.m; random.seed(7)
        words = ['alpha', 'beta', 'gamma', 'ñandú', 'emoji🙂', 'x' * 30]
        text = '\n'.join(' '.join(random.choice(words) for _ in range(random.randint(0, 40))) for _ in range(25)) + '\n\n\n' + 'L' * 4200 + '\n\nend'
        parts = m.review_parts('a' * 16, text, '\n\nCopy the ENTIRE line below\n/mailsend x y')
        self.assertEqual(rebuild(m, parts), text)
        self.assertTrue(any('ends INSIDE a line' in p for p in parts))

    def test_too_long_is_refused_at_draft_time_and_a_failed_part_leaves_it_unapproved(self):
        with self.assertRaisesRegex(ValueError, '1–12000 characters'):
            self.b.call('create', {**self.args, 'request_id': 'alex-huge-001', 'body': 'x ' * 7000})
        d = self.b.call('create', self.args)
        sent = []
        def flaky(text):
            if sent: raise TimeoutError()
            sent.append(text)
        self.p.telegram = flaky
        with self.assertRaises(Exception):
            self.b.call('review', {'id': d['id']})
        with self.assertRaisesRegex(ValueError, 'fresh exact-content Telegram review'):
            self.b.call('send', {'id': d['id'], 'hash': d['hash']}, True)


if __name__ == '__main__':
    unittest.main()
