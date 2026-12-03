"""0.50.3 (Nov 23, 5:29 AM): "open Outlook on my PC and check my emails" was answered with "the system blocks the browser on all
mail sites ... the only mailboxes I can read are iCloud and Gmail", and iCloud was read instead. Two causes: broker.url() refused
outlook.com and outlook.live.com with "browser access to mail sites is disabled", and the capability card and manual named only
Gmail and iCloud. These tests keep both from coming back (release blocker; the live half is deploy test A22)."""
import re
import unittest
from pathlib import Path

import site_policy
from broker import url, OUTLOOK_HOSTS

ROOT = Path(__file__).resolve().parent.parent          # integrations/
OUTLOOK_MAIL = ['https://outlook.office.com/mail/', 'https://outlook.live.com/mail/0/', 'https://outlook.cloud.microsoft/mail/',
                'https://outlook.office365.com/mail/inbox']
# Wording the model stretched (or could stretch) into "Outlook is blocked / not connected".
BANNED = re.compile(r'mail sites? (?:is|are) (?:disabled|blocked)|browser access to mail|both inboxes|only (?:two )?mailboxes|'
                    r'their own two accounts|blocks? (?:the browser on )?(?:all )?mail sites|no (?:mail )?connector for (?:your )?outlook', re.I)


def model_facing_files():
    """Text the main agent reads: plugin sources, broker/site-policy strings, shipped agent files (tests and comments excluded below)."""
    files = [p for p in (ROOT / 'web-plugin').glob('*.mjs') if '.test.' not in p.name]
    files += [ROOT / 'web' / n for n in ('broker.py', 'site_policy.py', 'site_logins.py', 'lanes.py')]
    files += sorted((ROOT / 'web' / 'agents' / 'builtin').glob('*.json'))
    files += [p for p in (ROOT / 'mail-plugin').glob('*.mjs') if '.test.' not in p.name]
    # Nov 23 deploy: the server's test copy held a file that is not UTF-8 (most likely a macOS "._" metadata file left by an
    # older deploy). Those are not code the model reads; skip them, and read the rest tolerantly.
    return [p for p in files if not p.name.startswith('._')]


def strip_comments(path, text):
    if path.suffix == '.py':
        return '\n'.join(line.split('#', 1)[0] if line.lstrip().startswith('#') or ' # ' in line or '   #' in line else line
                         for line in text.splitlines())
    if path.suffix == '.mjs':
        return '\n'.join(line for line in text.splitlines() if not line.lstrip().startswith('//'))
    return text


class OutlookOpensTests(unittest.TestCase):
    def test_outlook_mail_hosts_open_in_the_browser(self):
        for target in OUTLOOK_MAIL:
            with self.subTest(target=target):
                self.assertEqual(url(target, resolve=False)[1].split('//')[1], target.split('/')[2])

    def test_outlook_hosts_are_not_never_in_the_site_policy(self):
        for host in OUTLOOK_HOSTS:
            with self.subTest(host=host):
                self.assertNotEqual(site_policy.policy(host, {}, '/mail/')['mode'], 'never')
        # Gmail sits under the fixed google.com rule, but url() refuses it first with the Gmail-tools message (not "search pages").
        with self.assertRaisesRegex(ValueError, 'Gmail tools'):
            url('https://mail.google.com/mail/u/0/', resolve=False)

    def test_outlook_dot_com_points_to_the_real_addresses(self):
        for target in ['https://outlook.com/', 'https://www.outlook.com/owa']:
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, 'outlook.office.com/mail/.*outlook.live.com/mail/.*outlook_mail'):
                url(target, resolve=False)
        with self.assertRaisesRegex(ValueError, 'Safe Links'):
            url('https://nam12.safelinks.protection.outlook.com/?url=x', resolve=False)

    def test_gmail_and_icloud_refusals_name_the_tool_and_never_say_mail_sites_are_blocked(self):
        for target, tool in [('https://mail.google.com/mail/u/0/', 'gmail_search'), ('https://www.icloud.com/mail/', 'mail_icloud'),
                             ('https://mail.yahoo.com/', 'not connected')]:
            with self.subTest(target=target):
                with self.assertRaises(ValueError) as cm:
                    url(target, resolve=False)
                msg = str(cm.exception)
                self.assertIn(tool, msg)
                self.assertIn('outlook_mail', msg)
                self.assertIsNone(BANNED.search(msg), msg)


class ModelFacingTextTests(unittest.TestCase):
    def test_no_model_facing_text_says_mail_sites_are_blocked_or_names_only_two_mailboxes(self):
        hits = []
        for path in model_facing_files():
            if not path.exists():
                continue
            for n, line in enumerate(strip_comments(path, path.read_text(encoding='utf-8', errors='replace')).splitlines(), 1):
                m = BANNED.search(line)
                if m:
                    hits.append('%s:%d: %s' % (path.relative_to(ROOT), n, m.group(0)))
        self.assertEqual(hits, [])

    def test_capability_card_and_manual_name_outlook_mail_with_the_mailboxes(self):
        card = (ROOT / 'web-plugin' / 'capabilities.mjs').read_text(encoding='utf-8')
        email = next(line for line in card.splitlines() if line.startswith('• Email'))
        for word in ('Gmail', 'iCloud', 'Outlook', 'outlook_mail', 'never a browser task', 'never substitute'):
            self.assertIn(word, email)
        # 0.56.0: the manual is web-plugin/manual/*.md (support.mjs reads it).
        manual = (ROOT / 'web-plugin' / 'manual' / 'email.md').read_text(encoding='utf-8')
        self.assertRegex(manual, r'\*\*Outlook \(work mail\):\*\* read only, through `outlook_mail`[^\n]*never a browser task')
        self.assertIn('it never swaps in another mailbox', manual)
        self.assertRegex((ROOT / 'web-plugin' / 'manual' / 'status.md').read_text(encoding='utf-8'), r'\| Outlook reader in chat')

    def test_task_guidance_still_sends_outlook_reading_to_outlook_mail(self):
        tasks = (ROOT / 'web-plugin' / 'tasks.mjs').read_text(encoding='utf-8')
        self.assertIn('OUTLOOK MAIL: to find or read mail in Outlook, use outlook_mail', tasks)


if __name__ == '__main__':
    unittest.main()
