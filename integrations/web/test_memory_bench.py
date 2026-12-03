"""0.50.0: the recall test (memory_bench.py) and the dashboard's Memory page (dashboard_memory.py)."""
import json
import os
import tempfile
import unittest
from pathlib import Path

import dashboard_memory as DMEM
import memory_bench as MB
import memory_index as MI
from recall import Recall


def index():
    d = tempfile.mkdtemp()
    ix = MI.MemoryIndex(os.path.join(d, 'm.sqlite3'))
    ix.put('task', 'T-3', 'Find the lease ledger', 'Lease ledger', part='request', matter='lease-dispute')
    ix.put('task', 'T-3', 'The ledger shows two late fees in October', 'Lease ledger', part='result', matter='lease-dispute')
    ix.put('call', 'activity:9', 'Call to the leasing office: they will mail the ledger', 'Call to the leasing office', matter='lease-dispute')
    ix.put('note', '4', 'The storage unit gate code changes monthly', 'Fact')
    return ix, d


class Bench(unittest.TestCase):
    def test_draft_save_run_and_miss_classes(self):
        ix, d = index()
        b = MB.RecallBench(ix, os.path.join(d, 'recall-test.json'))
        with self.assertRaises(MB.BenchError):
            b.run()
        dr = b.draft()
        self.assertTrue(any(q['expect'].get('ref') == 'T-3' for q in dr['questions']))
        b.set_questions([{'q': 'late fees on the lease', 'expect': {'source': 'task', 'ref': 'T-3'}},
                         {'q': 'what did the leasing office say on the phone', 'expect': {'source': 'call', 'ref': 'activity:9'}},
                         {'q': 'locker passcode', 'expect': {'source': 'note', 'ref': '4'}},
                         {'q': 'dentist appointment', 'expect': {'source': 'task', 'ref': 'T-99'}}])
        self.assertEqual(oct(os.stat(b.path).st_mode & 0o777), '0o600')
        r = b.run()
        self.assertEqual(r['total'], 4)
        self.assertEqual([x['rank'] is not None for x in r['rows']], [True, True, False, False])
        self.assertEqual(r['misses']['other words'], 1, 'the locker question is the wording case')
        self.assertEqual(r['misses']['not stored'], 1)
        self.assertFalse(r['meaning'])
        self.assertEqual(len(b.load()['runs']), 1)

    def test_bad_questions_and_owner_only(self):
        ix, d = index()
        b = MB.RecallBench(ix, os.path.join(d, 'r.json'))
        for bad in ([{'q': ''}], [{'q': 'x'}], 'not json', {'questions': 'x'}):
            with self.assertRaises(MB.BenchError):
                b.set_questions(bad)
        with self.assertRaises(MB.BenchError):
            b.call('memory_bench_run', {}, False)


class FakeBroker:
    def __init__(self):
        self.memory, d = index()
        self.recall = Recall(os.path.join(d, 'recall.sqlite3'))
        self.recall.note('open_item', 'Wait for the ledger by mail')
        self.bench = MB.RecallBench(self.memory, os.path.join(d, 'rt.json'))
        self.forgot = []

    def call(self, action, args, privileged=False):
        if action == 'memory_forget':
            if args.get('preview'):
                return self.memory.forget(args.get('item'), args.get('source'), args.get('ref'), args.get('matter'), args.get('what'), preview=True)
            self.forgot.append(args)
            r = self.memory.forget(args.get('item'), args.get('source'), args.get('ref'), args.get('matter'), args.get('what'))
            return {'forgotten': r['forgotten'], 'by_source': r['by_source']}
        if action == 'recall_note':
            return self.recall.call(action, args, privileged)
        if action.startswith('memory_bench_'):
            return self.bench.call(action, args, privileged)
        return self.memory.call(action, args, privileged)


class Views(DMEM.MemoryViews):
    def __init__(self, passkey=True):
        self.broker, self.passkey = FakeBroker(), passkey

    def need_passkey(self, sid):
        if not self.passkey:
            raise PermissionError('This needs a passkey sign-in.')


class Page(unittest.TestCase):
    def test_home_search_item_matter(self):
        v = Views()
        html, tab = v.page_memory('/memory', {'q': ['ledger'], 'source': ['task']}, 's')
        self.assertEqual(tab, 'memory')
        for words in ('Results', 'Lease ledger', 'What is kept', 'Drive folders indexed ahead of time', 'Open items (1)', 'Recall test', 'lease-dispute'):
            self.assertIn(words, html)
        hit = v.broker.memory.search('ledger', source='task')['hits'][0]
        html, _ = v.page_memory('/memory/item/' + hit['id'][2:], {}, 's')
        self.assertIn('two late fees', html)
        self.assertIn('/job T-3', html)
        html, _ = v.page_memory('/memory/matter/lease-dispute', {}, 's')
        self.assertIn('Forget this matter in memory', html)
        self.assertIn('Call to the leasing office', html)
        self.assertIsNone(v.page_memory('/memory/../etc', {}, 's'))
        v.broker.memory.put('chat', '77', 'Book the dentist for Tuesday morning', 'Chat')
        html, _ = v.page_memory('/memory', {'q': ['dentist']}, 's')
        self.assertIn('<b>Book the dentist for Tuesday morning</b>', html, 'a chat hit is titled by its words')
        self.assertNotIn('class="chip chat"', html, 'no chip class that collides with the Composer chat window')

    def test_forget_shows_the_count_then_needs_a_passkey(self):
        v = Views(passkey=False)
        r = v.memory_api('POST', ['memory', 'forget'], {'matter': 'lease-dispute'}, 's')
        self.assertIn('This forgets 3 item(s)', r['message'])
        self.assertEqual(v.broker.forgot, [])
        with self.assertRaises(PermissionError):
            v.memory_api('POST', ['memory', 'forget'], {'matter': 'lease-dispute', 'confirm': '1'}, 's')
        v2 = Views()
        r = v2.memory_api('POST', ['memory', 'forget'], {'phrase': 'ledger', 'confirm': '1'}, 's')
        self.assertIn('Forgotten', r['message'])
        self.assertEqual(v2.broker.memory.search('ledger')['hits'], [])

    def test_pin_folders_notes_bench(self):
        v = Views()
        hit = v.broker.memory.search('ledger')['hits'][0]
        self.assertIn('Pinned', v.memory_api('POST', ['memory', 'pin'], {'item': hit['id'], 'on': True}, 's')['message'])
        self.assertIn('Folder added', v.memory_api('POST', ['memory', 'folders'], {'folder': 'https://drive.google.com/drive/folders/1AbCdEfGhIjKl', 'name': 'Lease'}, 's')['message'])
        html, _ = v.page_memory('/memory', {}, 's')
        self.assertIn('Lease', html)
        v.memory_api('POST', ['memory', 'folders', 'remove'], {'folder': '1AbCdEfGhIjKl'}, 's')
        note_id = v.broker.recall.call('recall_status', {}, True) and 1
        self.assertIn('closed', v.memory_api('POST', ['memory', 'notes', 'close'], {'id': note_id}, 's')['message'])
        self.assertIn('drafted', v.memory_api('POST', ['memory', 'bench', 'draft'], {}, 's')['message'])
        with self.assertRaises(ValueError):
            v.memory_api('POST', ['memory', 'bench', 'draft'], {}, 's')
        self.assertIn('Recall test:', v.memory_api('POST', ['memory', 'bench', 'run'], {}, 's')['message'])
        self.assertIsNone(v.memory_api('GET', ['memory'], {}, 's'))


if __name__ == '__main__':
    unittest.main()
