"""0.51.x: the AI chat store (aichats.py) and its place in the memory index. Invented chats only (matter lease-dispute)."""
import os
import tempfile
import unittest
from pathlib import Path

import aichats as A
import memory_index as M
from test_memory_index import FakeMatters

DAY = 86400
T0 = 1_790_000_000.0


def conv(n=4, owner='Can my landlord keep the lease deposit for repainting?', start=T0):
    turns = []
    for i in range(n):
        turns.append({'role': 'user' if i % 2 == 0 else 'assistant', 'text': owner if i == 0 else 'Turn %d about the deposit and the lease.' % i, 'ts': start + i * 60})
    return turns


class Store(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.t = [T0 + 10 * DAY]
        self.health = lambda text: 'HEALTHMARK' in text
        self.mem = M.MemoryIndex(os.path.join(d, 'm.sqlite3'), health=self.health, matters=FakeMatters(), now=lambda: self.t[0])
        self.s = A.ChatStore(os.path.join(d, 'aichats.sqlite3'), memindex=self.mem, now=lambda: self.t[0])
        self.mem.aichat_text = self.s.text_for_ref
        self.path = d

    def test_one_row_per_conversation_newer_wins_tie_goes_to_the_longer_copy(self):
        self.assertEqual(self.s.upsert('chatgpt', 'abc-123', conv(4), title='Deposit', updated=T0 + 300, source='export'), 'new')
        self.assertEqual(self.s.upsert('chatgpt', 'abc-123', conv(4), title='Deposit', updated=T0 + 300, source='mirror'), 'unchanged')
        self.assertEqual(self.s.upsert('chatgpt', 'abc-123', conv(2), title='Deposit', updated=T0 + 100, source='mirror'), 'unchanged', 'older copy')
        self.assertEqual(self.s.upsert('chatgpt', 'abc-123', conv(6), title='Deposit', updated=T0 + 300, source='mirror'), 'updated', 'tie: longer copy')
        self.assertEqual(self.s.upsert('chatgpt', 'abc-123', conv(4), title='Deposit', updated=T0 + 300, source='export'), 'unchanged', 'tie: shorter copy')
        self.assertEqual(self.s.upsert('chatgpt', 'abc-123', conv(8), title='Deposit', updated=T0 + 900, source='mirror'), 'updated')
        c = self.s.get('chatgpt', 'abc-123')
        self.assertEqual((c['n_turns'], c['source'], c['url']), (8, 'mirror', 'https://chatgpt.com/c/abc-123'))
        self.assertEqual(self.s.upsert('claude', 'abc-123', conv(2), title='Same id, other service'), 'new')
        st = self.s.status()['services']
        self.assertEqual((st['chatgpt']['conversations'], st['claude']['conversations']), (1, 1))

    def test_found_by_memory_search_read_whole_and_tagged_with_its_matter(self):
        self.s.upsert('claude', 'c0nv-1', conv(4), title='Lease deposit question', project='Housing', updated=T0 + 300)
        hits = self.mem.search('landlord deposit', limit=5)['hits']
        self.assertEqual(len(hits), 1)
        h = hits[0]
        self.assertEqual((h['source'], h['ref'], h['label'], h['link']), ('aichat', 'claude:c0nv-1', 'AI chat', 'https://claude.ai/chat/c0nv-1'))
        self.assertEqual(h.get('matter'), 'lease-dispute')
        r = self.mem.read(h['id'])
        self.assertIn('Claude conversation: Lease deposit question (project: Housing)', r['text'])
        self.assertIn('not verified fact', r['text'])
        self.assertIn('Owner (', r['text']); self.assertIn('Claude (', r['text'])
        self.assertEqual(self.mem.search('deposit', source='aichat')['hits'][0]['ref'], 'claude:c0nv-1')

    def test_a_long_chat_is_indexed_by_its_ends_and_read_in_full_in_pages(self):
        turns = [{'role': 'user' if i % 2 == 0 else 'assistant', 'text': ('MIDDLE-%d ' % i if 30 <= i < 170 else 'edge-%d ' % i) + 'x' * 300} for i in range(200)]
        self.s.upsert('chatgpt', 'long-1', turns, title='Long one', updated=T0)
        self.assertEqual(self.mem.search('MIDDLE-100')['hits'], [])
        self.assertTrue(self.mem.search('edge-195')['hits'])
        item = self.mem.search('edge-1')['hits'][0]['id']
        text, off = '', 0
        while True:
            r = self.mem.read(item, offset=off, max_chars=20000)
            text += r['text']
            if 'next_offset' not in r:
                break
            off = r['next_offset']
        self.assertIn('MIDDLE-100', text); self.assertIn('edge-199', text)

    def test_health_conversations_are_skipped_whole_and_counted(self):
        bad = conv(4) + [{'role': 'user', 'text': 'HEALTHMARK my lab results'}]
        self.assertEqual(self.s.upsert('gemini', 'g-health-1', bad, title='Labs'), 'skipped_health')
        self.assertIsNone(self.s.get('gemini', 'g-health-1'))
        self.assertEqual(self.mem.search('deposit')['hits'], [])
        self.assertEqual(self.s.status()['skipped_health'], {'gemini': 1})
        self.mem.health = lambda text: (_ for _ in ()).throw(RuntimeError('down'))      # the check cannot run: fail closed
        self.assertEqual(self.s.upsert('gemini', 'g-two', conv(2), title='x'), 'skipped_health')

    def test_forgotten_stays_gone_after_a_mirror_or_import_and_through_the_broker_path(self):
        self.s.upsert('chatgpt', 'gone-1', conv(4), title='Deposit', updated=T0)
        item = self.mem.search('deposit')['hits'][0]['id']
        r = self.mem.forget(item)
        for s, ref in r['refs']:
            if s == 'aichat':
                self.s.drop_ref(ref)
        self.assertIsNone(self.s.get('chatgpt', 'gone-1'))
        self.assertEqual(self.s.upsert('chatgpt', 'gone-1', conv(6), title='Deposit', updated=T0 + 999, source='mirror'), 'forgotten')
        self.assertEqual(self.mem.search('deposit')['hits'], [])
        self.assertEqual(self.s.forget('chatgpt', 'never-there')['forgotten'], 0)

    def test_kept_past_400_days_while_other_items_expire(self):
        self.s.upsert('chatgpt', 'old-1', conv(2, start=T0 - 900 * DAY), title='Old deposit chat', updated=T0 - 900 * DAY)
        self.mem.put('cited', 'https://example.com/x', 'an old deposit page', ts=T0 - 900 * DAY)
        self.mem.expire()
        refs = {h['ref'] for h in self.mem.search('deposit', limit=10)['hits']}
        self.assertEqual(refs, {'chatgpt:old-1'})

    def test_input_checks_names_and_files(self):
        for bad in [('bing', 'abcd'), ('chatgpt', 'a b'), ('chatgpt', 'x'), ('chatgpt', '../../etc')]:
            with self.assertRaises(A.ChatError):
                self.s.upsert(bad[0], bad[1], conv(2))
        with self.assertRaises(A.ChatError):
            self.s.upsert('chatgpt', 'abcd', conv(2), source='scraped')
        self.assertEqual(self.s.upsert('chatgpt', 'empty-1', [{'role': 'user', 'text': '   '}, {'role': 'system', 'text': 'x'}]), 'empty')
        self.s.upsert('claude', 'files-1', [{'role': 'user', 'text': 'see attached', 'files': ['lease.pdf', {'evil': 1}]}], title='Files')
        self.assertEqual(self.s.get('claude', 'files-1')['turns'][0]['files'], ['lease.pdf'])
        self.assertEqual(self.s.updated_of('claude', ['files-1', 'nope', '<bad>']).keys(), {'files-1'})
        with self.assertRaises(A.ChatError):
            A.parse_ref('claude:../x')
        self.assertEqual(oct(os.stat(os.path.join(self.path, 'aichats.sqlite3')).st_mode & 0o777), '0o600')

    def test_runs_are_logged_and_capped(self):
        for i in range(205):
            self.s.run_log('mirror', 'chatgpt', T0, {'new': i})
        self.assertEqual(len(self.s.runs(100)), 100)
        self.assertEqual(self.s.runs(1)[0]['counts'], {'new': 204})


class BrokerWiring(unittest.TestCase):
    def test_the_broker_builds_the_store_forgets_through_it_and_keeps_status_owner_only(self):
        import test_dashboard as TD
        from broker import Broker
        d = Path(tempfile.mkdtemp())
        b = Broker(d / 'browser.sqlite3', TD.Provider())
        self.assertIs(b.memindex.aichat_text.__self__, b.aichats)
        b.aichats.mem.health = lambda text: False
        self.assertEqual(b.aichats.upsert('claude', 'wire-1', conv(2), title='Lease deposit', updated=T0), 'new')
        hit = b.call('memory_search', {'query': 'deposit landlord'}, False)['hits'][0]
        self.assertEqual(hit['ref'], 'claude:wire-1')
        with self.assertRaises(ValueError):
            b.call('aichats_status', {}, False)
        self.assertEqual(b.call('aichats_status', {}, True)['services']['claude']['conversations'], 1)
        b.call('memory_forget', {'item': hit['id']}, True)
        self.assertIsNone(b.aichats.get('claude', 'wire-1'))
        self.assertEqual(b.aichats.upsert('claude', 'wire-1', conv(4), title='Lease deposit', updated=T0 + 50), 'forgotten')


if __name__ == '__main__':
    unittest.main()
