"""0.34.3 (Nov 11): ChatGPT Library reading through the project reader; Claude has no account-wide library;
no site sign-in for chatgpt.com/claude.ai (the bot told the owner the Library needed a separate login)."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from broker import Broker
from test_project_sources import Cloud
import site_policy


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.p = Cloud(); self.b = Broker(Path(self.tmp.name) / 'browser.db', self.p)
        up = patch('broker.url', side_effect=lambda v: (v, 'https://chatgpt.com')); up.start(); self.addCleanup(up.stop)
        self.b.url_validator = lambda v: (v, 'https://chatgpt.com')

    def fake(self, out):
        real = type(self.p).run
        return patch.object(self.p, 'run', autospec=False, side_effect=lambda sess, op, **kw: real(self.p, sess, op, **kw) if op in ('init', 'snapshot') else out)

    def connect(self):
        self.b.call('project_connect', {'service': 'chatgpt'}, True); self.b.call('project_ready', {'service': 'chatgpt'}, True)
        with self.b.db() as db:
            db.execute('UPDATE project_sources SET updated=?', (time.time() - 10,))

    def test_library_needs_the_project_login_not_a_site_login(self):
        with self.assertRaisesRegex(ValueError, '/projectconnect chatgpt'):
            self.b.call('project_library', {'service': 'chatgpt'})
        st = self.b.call('project_status', {})['sources'][0]
        self.assertIn('ChatGPT Library', st['scope']); self.assertIn('never needed', st['login'])

    def test_library_list_goes_to_the_library_page_with_a_name_filter(self):
        self.connect()
        out = {'ok': True, 'library': {'files': [{'name': 'Oct13 timeline.docx', 'type': 'docx'}], 'total_seen': 7, 'matching': 1, 'source': 'site_data', 'complete': True}}
        with self.fake(out) as runner:
            r = self.b.call('project_library', {'service': 'chatgpt', 'query': ' Oct13 '})
        op, kw = runner.call_args[0][1], runner.call_args[1]
        self.assertEqual(op, 'chatgpt_library'); self.assertEqual(kw['read_url'], 'https://chatgpt.com/library')
        self.assertEqual(kw['query'], 'Oct13'); self.assertTrue(kw['project_scope'])
        self.assertEqual(r['status'], 'library_list'); self.assertEqual(r['library']['files'][0]['name'], 'Oct13 timeline.docx')
        self.assertFalse(r['file_access_verified']); self.assertEqual(self.p.acts, 0)

    def test_library_rejects_project_and_chat_arguments(self):
        self.connect()
        for k, v in [('url', 'https://chatgpt.com/library'), ('project_name', 'Hospitalco'), ('chat_url', 'https://chatgpt.com/c/abcdefgh')]:
            with self.assertRaisesRegex(ValueError, 'account-wide'):
                self.b.call('project_library', {'service': 'chatgpt', k: v})

    def test_library_file_read_and_cached_pages(self):
        self.connect()
        text = 'Library file text. ' * 40
        out = {'ok': True, 'file': {'name': 'Notes.md', 'content': text[:100], 'visible_text_chars': len(text), 'sha256': 'b' * 64, 'project_url': 'https://chatgpt.com/library', 'library': True}}
        with self.fake(out) as runner:
            r = self.b.call('project_library_file', {'service': 'chatgpt', 'file_name': 'Notes.md', 'max_chars': 100})
        self.assertEqual(runner.call_args[0][1], 'chatgpt_library_file'); self.assertEqual(runner.call_args[1]['file_name'], 'Notes.md')
        self.assertEqual(r['status'], 'file_read'); self.assertTrue(self.b.call('project_status', {})['sources'][0]['file_access_verified'])
        with self.assertRaisesRegex(ValueError, 'sha256'):
            self.b.call('project_library_file', {'service': 'chatgpt', 'file_name': 'Notes.md', 'offset': 100})

    def test_library_original_office_file_is_extracted_on_the_server(self):
        self.connect()
        import base64, io, zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            z.writestr('[Content_Types].xml', '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
            z.writestr('word/document.xml', '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Recollection summary draft</w:t></w:r></w:p></w:body></w:document>')
        out = {'ok': True, 'original': {'kind': 'docx', 'bytes_b64': base64.b64encode(buf.getvalue()).decode(), 'size': len(buf.getvalue())}}
        with self.fake(out):
            r = self.b.call('project_library_file', {'service': 'chatgpt', 'file_name': 'Summary.docx'})
        self.assertEqual(r['status'], 'file_read'); self.assertIn('Recollection summary draft', r['file']['content'])
        with patch.object(self.p, 'run', side_effect=AssertionError('served from the extracted copy')):
            again = self.b.call('project_library_file', {'service': 'chatgpt', 'file_name': 'Summary.docx'})
        self.assertEqual(again['file']['sha256'], r['file']['sha256'])

    def test_library_failure_reports_the_reason(self):
        self.connect()
        with self.fake({'ok': False, 'kind': 'library_unavailable', 'error_stage': 'chatgpt_library', 'note': 'x'}):
            r = self.b.call('project_library', {'service': 'chatgpt'})
        self.assertEqual(r['status'], 'library_unavailable'); self.assertEqual(r['error_stage'], 'chatgpt_library')

    def test_claude_has_no_account_library_and_says_where_files_are(self):
        r = self.b.call('project_library', {'service': 'claude'})
        self.assertEqual(r['status'], 'no_library'); self.assertIn('per project', r['note']); self.assertEqual(self.p.created, 0)

    def test_a_site_login_for_chatgpt_or_claude_is_his_to_make(self):
        for host in ('chatgpt.com', 'claude.ai', 'www.chatgpt.com'):
            self.assertEqual(site_policy.policy(host)['mode'], 'browser')      # 0.59.14: no website is closed by a built-in list
        self.b.call('webpolicy_set', {'domain': 'claude.ai', 'mode': 'read_only'}, True)      # his own rule still closes one
        with self.assertRaisesRegex(ValueError, 'No signed-in browsing on claude.ai'):
            self.b.sites.call('site_connect', {'site': 'claude', 'url': 'https://claude.ai/login'}, True)
        # the project reader itself still opens (it never goes through the site policy)
        self.b.call('project_connect', {'service': 'claude'}, True)


if __name__ == '__main__':
    unittest.main()
