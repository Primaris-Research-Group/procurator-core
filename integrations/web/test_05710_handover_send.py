"""0.57.10: /handover send and /handover brief (handover.py Handover.markdown, brief_text, send; broker.telegram_file with a content type and a
flood wait). Owner (Dec 14): "a new command, /handover send T-122, that has the bot post the pack into your Telegram chat as a file ... On
your iPhone you'd tap the file, then Share, then ChatGPT. A /handover brief T-122 could also send just the handoff note as text."
Invented data only."""
import io
import json
import os
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest import mock

import broker as B
import handover as CW
from test_handover_0572 import Env, job

REDIRECT = 'https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQExample-Token_abc123=='


class Sent:
    def __init__(self, fail=None):
        self.files, self.fail = [], fail

    def __call__(self, data, name, caption, mime):
        if self.fail:
            raise RuntimeError(self.fail)
        self.files.append({'data': bytes(data), 'name': name, 'caption': caption, 'mime': mime})


class Pack(unittest.TestCase):
    def setUp(self):
        self.e = Env()
        self.sent = Sent()
        self.e.cw.send_file = self.sent
        self.e.work.put(job(5))
        self.e.work.put(job(7, setup={'health': True, 'agent': 'health-records'}, title='Lab results'))
        self.e.rs.record('google_search', 'Ohio HB 123 magistrate limit', 'T-5', card='g#12')
        self.e.rs.record('web_read', REDIRECT, 'T-5', card='g#12')            # a task opened a link from the card's source list
        self.e.rs.record('web_read', 'https://legis.example.gov/hb123', 'T-5')
        self.e.mi.keep_page('https://legis.example.gov/hb123', 'HB 123 as passed', 'Section 3. The limit is twenty-five thousand dollars. ' * 50)
        self.e.cw.configure({'on': True})
        self.e.cw.handoff('T-5')
        self.e.cw.give_back('T-5', 'Codex', 'g1', 'Answered the open questions and returned a cited continuation.',
                            '# T-5 continuation\n\n## Answers\n\n1. The limit is $25,000 (S1).', [
                                {'question': 'Enrolled text of Ohio HB 123', 'answer': 'On the clerk site', 'status': 'open', 'sources': ['S1']}])

    def test_markdown_holds_every_part_and_outside_work(self):
        md = self.e.cw.markdown('T-5')
        for h in ('## Contents', 'Handoff note', 'Findings', 'Report', 'Verifier report', 'Outside work', 'Notes', 'Sources', 'Research trail', 'Re-run list'):
            self.assertIn(h, md)
        self.assertIn('C1 from Codex', md)
        self.assertIn('not checked by PROCURATOR', md)
        self.assertIn('Answered the open questions', md)
        self.assertIn('[open] Enrolled text of Ohio HB 123 → On the clerk site', md)
        self.assertIn('#### T-5 continuation', md)                      # the returned text's headings sit under the file's own
        self.assertIn('##### Answers', md)
        self.assertIn('Ohio HB 123 magistrate limit', md)
        self.assertNotIn('AB12CD', md)                                   # the approval code in the report is removed
        self.assertIn('[code removed]', md)

    def test_google_result_links_are_replaced_by_their_card(self):
        p = self.e.cw.build('T-5')
        self.assertNotIn('vertexaisearch', json.dumps(p))                # 0.58.0: no pack carries the link, by any route
        self.assertIn(REDIRECT, json.dumps(self.e.rs.trail(task='T-5')))  # the trail record itself is unchanged
        md = self.e.cw.markdown('T-5')
        self.assertNotIn('vertexaisearch', md)
        self.assertIn('[Google result link removed; see card g#12 on the dashboard]', md)
        self.assertNotIn('vertexaisearch', self.e.cw.brief_text('T-5'))
        z = zipfile.ZipFile(io.BytesIO(self.e.cw.export('T-5', strip_google=True)))
        for n in z.namelist():
            self.assertNotIn(b'vertexaisearch', z.read(n), n)
        self.assertNotIn(b'vertexaisearch', zipfile.ZipFile(io.BytesIO(self.e.cw.export('T-5'))).read('pack.json'))   # 0.58.0: the dashboard Download too

    def test_send_posts_one_markdown_file(self):
        r = self.e.cw.call('handover_send', {'id': 'T-5'}, True)
        self.assertEqual(r['format'], 'md')
        self.assertEqual(r['file'], 'T-5-handover-pack.md')
        f = self.sent.files[0]
        self.assertEqual(f['name'], 'T-5-handover-pack.md')
        self.assertTrue(f['mime'].startswith('text/markdown'))
        self.assertLessEqual(len(f['caption']), 1000)
        self.assertIn('1 piece of outside work', f['caption'])
        self.assertIn('Share', f['caption'])
        self.assertEqual(r['bytes'], len(f['data']))
        self.assertIn(b'C1 from Codex', f['data'])
        self.assertNotIn(b'vertexaisearch', f['data'])
        self.assertEqual(self.e.cw.recent_calls(1)[0]['tool'], 'send_md')

    def test_send_zip(self):
        r = self.e.cw.send('T-5', 'zip')
        f = self.sent.files[0]
        self.assertEqual((r['file'], f['mime']), ('T-5-handover-pack.zip', 'application/zip'))
        z = zipfile.ZipFile(io.BytesIO(f['data']))
        self.assertIn('outside.md', z.namelist())
        self.assertIn('page text PROCURATOR kept', f['caption'])

    def test_a_matter_pack_gets_a_plain_file_name(self):
        r = self.e.cw.send('matter:lease-dispute')
        self.assertEqual(r['file'], 'matter-lease-dispute-handover-pack.md')

    def test_like_download_it_needs_no_handoff_and_works_with_handover_off(self):
        self.e.cw.end('T-5')
        self.e.cw.configure({'on': False})
        self.e.work.put(job(6))
        self.e.cw.send('T-6')
        self.assertEqual(len(self.sent.files), 1)
        self.assertIn('Not handed off.', self.e.cw.brief_text('T-6'))

    def test_health_task_and_unknown_task_send_nothing(self):
        for pid in ('T-7', 'T-99'):
            with self.assertRaises(ValueError):
                self.e.cw.send(pid)
        with self.assertRaises(ValueError):
            self.e.cw.brief_text('T-7')
        self.assertEqual(self.sent.files, [])

    def test_bad_format_and_bad_id(self):
        with self.assertRaisesRegex(ValueError, 'md .* or zip'):
            self.e.cw.send('T-5', 'pdf')
        with self.assertRaisesRegex(ValueError, 'Name a task'):
            self.e.cw.send('T5; rm -rf')

    def test_owner_socket_only(self):
        for action in ('handover_send', 'handover_brief'):
            with self.assertRaisesRegex(ValueError, 'owner'):
                self.e.cw.call(action, {'id': 'T-5'}, False)
        self.assertEqual(self.sent.files, [])

    def test_no_sender_and_a_refused_file_point_to_the_dashboard(self):
        self.e.cw.send_file = None
        with self.assertRaisesRegex(ValueError, 'Download'):
            self.e.cw.send('T-5')
        self.e.cw.send_file = Sent(fail='Telegram refused the file (429: Too Many Requests)')
        with self.assertRaisesRegex(ValueError, 'did not take the file .*429.*Download'):
            self.e.cw.send('T-5')
        self.assertFalse(self.e.cw.recent_calls(1)[0]['ok'])

    def test_too_large_for_telegram(self):
        with mock.patch.object(CW, 'SEND_MAX', 100):
            with self.assertRaisesRegex(ValueError, 'more than Telegram takes'):
                self.e.cw.send('T-5')
        self.assertEqual(self.sent.files, [])

    def test_brief_fits_one_message(self):
        t = self.e.cw.call('handover_brief', {'id': 'T-5'}, True)['text']
        self.assertIn('T-5 · Venue research 5', t)
        self.assertIn('Handoff note:', t)
        self.assertIn('Settled', t)
        self.assertIn('C1 from Codex', t)
        self.assertIn('Answered the open questions', t)
        self.assertIn('Handed off, open until', t)
        self.assertIn('/handover send T-5', t)
        self.assertLessEqual(len(t), 4096)
        with self.e.cw.db() as db:
            db.execute('UPDATE handoffs SET note=? WHERE id=?', ('Still open: ' + 'a very long open question about venue; ' * 400, 'T-5'))
        t = self.e.cw.brief_text('T-5')
        self.assertLessEqual(len(t), CW.BRIEF_MAX)
        self.assertIn(' …', t)
        self.assertTrue(t.endswith('/handover send T-5 zip).'))

    def test_open_questions_listed_when_the_note_does_not_list_them(self):
        with self.e.cw.db() as db:
            db.execute('UPDATE handoffs SET note=? WHERE id=?', ('Owner note: look at the clerk site first.', 'T-5'))
        d = job(5)
        d['result_findings'].append({'question': 'Is the enrolled text signed?', 'status': 'open'})
        self.e.work.put(d)
        t = self.e.cw.brief_text('T-5')
        self.assertIn('Open questions:', t)
        self.assertIn('Is the enrolled text signed?', t)


class TelegramFile(unittest.TestCase):
    """broker.Provider.telegram_file: the content type, and one wait when Telegram asks for it (HTTP 429)."""
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        Path(self.d.name, '.env').write_text('TELEGRAM_BOT_TOKEN=123:abc\n')
        for p in (mock.patch.object(B, 'keys_off', lambda: False), mock.patch.object(B, 'BASE', Path(self.d.name)),
                  mock.patch.object(B, 'OWNER', '42'), mock.patch.object(B.time, 'sleep', self.slept)):
            p.start()
            self.addCleanup(p.stop)
        self.sleeps, self.requests = [], []

    def tearDown(self):
        self.d.cleanup()

    def slept(self, s):
        self.sleeps.append(s)

    def ok(self, *answers):
        answers = list(answers)

        def urlopen(req, timeout=None):
            self.requests.append(req)
            a = answers.pop(0)
            if isinstance(a, Exception):
                raise a
            return io.BytesIO(json.dumps(a).encode())
        return mock.patch.object(B.urllib.request, 'urlopen', urlopen)

    def flood(self, wait):
        return urllib.error.HTTPError('https://api.telegram.org', 429, 'Too Many Requests', {},
                                      io.BytesIO(json.dumps({'ok': False, 'description': 'Too Many Requests: retry after %d' % wait,
                                                             'parameters': {'retry_after': wait}}).encode()))

    def test_content_type_and_file_name(self):
        with self.ok({'ok': True}):
            B.Provider().telegram_file(b'# Pack', 'T-122-handover-pack.md', 'caption', mime='text/markdown; charset=utf-8')
        body = self.requests[0].data
        self.assertIn(b'filename="T-122-handover-pack.md"', body)
        self.assertIn(b'Content-Type: text/markdown; charset=utf-8', body)
        self.assertTrue(self.requests[0].full_url.endswith('/sendDocument'))

    def test_an_unknown_type_goes_as_plain_text_and_the_default_is_unchanged(self):
        with self.ok({'ok': True}, {'ok': True}):
            B.Provider().telegram_file(b'x', 'a.txt', 'c', mime='application/x-sh')
            B.Provider().telegram_file(b'x', 'review.txt', 'c')
        for r in self.requests:
            self.assertIn(b'Content-Type: text/plain; charset=utf-8', r.data)

    def test_a_flood_refusal_is_waited_out_once(self):
        with self.ok(self.flood(3), {'ok': True}):
            B.Provider().telegram_file(b'x', 'a.md', 'c', mime='text/markdown; charset=utf-8')
        self.assertEqual(self.sleeps, [4])
        self.assertEqual(len(self.requests), 2)
        with self.ok(self.flood(3), self.flood(3)):
            with self.assertRaisesRegex(RuntimeError, '429'):
                B.Provider().telegram_file(b'x', 'a.md', 'c')
        with self.ok(self.flood(60)):                        # a long wait is not waited here: the owner is told
            with self.assertRaisesRegex(RuntimeError, '429'):
                B.Provider().telegram_file(b'x', 'a.md', 'c')
        self.assertEqual(self.sleeps, [4, 4])


class BrokerWiring(unittest.TestCase):
    def test_the_broker_gives_handover_the_owner_chat_with_the_content_type(self):
        files = []

        class P(B.Provider):
            def telegram_file(self, data, filename, caption, mime='text/plain; charset=utf-8'):
                files.append((filename, mime))

        class Old(B.Provider):
            def telegram_file(self, data, filename, caption):
                files.append((filename, 'old'))
        for prov in (P, Old):
            with tempfile.TemporaryDirectory() as d:
                b = B.Broker(Path(d) / 't.sqlite3', prov())
                self.assertIsNotNone(b.handover.send_file)
                b.handover_send_file(b'x', 'T-1-handover-pack.md', 'c', 'text/markdown; charset=utf-8')
        self.assertEqual(files, [('T-1-handover-pack.md', 'text/markdown; charset=utf-8'), ('T-1-handover-pack.md', 'old')])


if __name__ == '__main__':
    unittest.main()
