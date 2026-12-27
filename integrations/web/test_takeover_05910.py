"""0.59.10 (Dec 26, owner: "if the chat bot is working on a task and the user submits another request, then a second agent should take
over the original task ... A total of 6 subagents can be run at the same time"). The server side: is a message that arrives
mid-reply about the same work or a new request (answer_route.relate), the browsers a stopped reply had opened go to the task
that takes its work over (work.handover), and the owner's update lets the gateway run eight turns on a server large enough."""
import importlib.util
import json
import os
import tempfile
import time
import unittest
from pathlib import Path

import answer_route
from answer_route import relate, Router
from work import WorkStore

FIRST = 'Review the Harbor project guidelines in depth and write me a personal manual in a Google Doc'
NEW = 'What time does the pharmacy on Main Street close tonight? I need to pick up a prescription before then'
ROOT = Path(__file__).resolve().parents[2]


def model(relation, confidence=0.9, reason='because'):
    return lambda key, text: {'relation': relation, 'confidence': confidence, 'reason': reason}


class SameOrNew(unittest.TestCase):
    def test_rules_keep_corrections_additions_and_stops_with_the_reply_without_asking_a_model(self):
        asked = []
        caller = lambda key, text: asked.append(text) or {'relation': 'new_request', 'confidence': 1, 'reason': 'x'}
        for second in ['stop', 'wait, not that one', 'Also add the escalation section and the QC checklist to it please',
                       'actually use the 2026 version of the guidelines, the one linked at the top of the project page',
                       'no, the other project', 'make it shorter', 'Add a table of contents', 'skip the appendix',
                       "don't include the pricing part", 'yes', 'ok go ahead', 'continue', 'Can you put that in a table instead?',
                       'send me the same thing as a PDF', 'también agrega la sección de escalamiento', 'para', 'mejor en español',
                       'Sorry, I meant the Harbor one, not the Meridian one, my mistake on that earlier']:
            d = relate(FIRST, second, caller=caller, key='k')
            self.assertEqual((d['relation'], d['by']), ('same', 'rule'), second)
        self.assertEqual(asked, [])

    def test_a_separate_request_is_new_when_the_model_is_sure_and_same_otherwise(self):
        seen = []
        d = relate(FIRST, NEW, caller=lambda key, text: seen.append((key, text)) or {'relation': 'new_request', 'confidence': 0.92, 'reason': 'a pharmacy question'}, key='sk-1')
        self.assertEqual(d, {'relation': 'new', 'by': 'model', 'reason': 'a pharmacy question', 'confidence': 0.92})
        self.assertEqual(seen[0][0], 'sk-1')
        self.assertIn('FIRST REQUEST (in progress):\n' + FIRST, seen[0][1])
        self.assertIn('SECOND MESSAGE (just arrived):\n' + NEW, seen[0][1])
        self.assertIn('When unsure, answer same_work.', seen[0][1])
        self.assertEqual(relate(FIRST, NEW, caller=model('new_request', 0.55), key='k')['relation'], 'same', 'not sure enough')
        self.assertEqual(relate(FIRST, NEW, caller=model('same_work', 0.99), key='k'), {'relation': 'same', 'by': 'model', 'reason': 'because'})

    def test_anything_that_goes_wrong_is_same_which_is_what_happened_before_0_60_0(self):
        def boom(key, text):
            raise RuntimeError('model HTTP 529')
        self.assertEqual(relate(FIRST, NEW, caller=boom, key='k'), {'relation': 'same', 'by': 'error', 'reason': 'the model did not answer (model HTTP 529)'})
        self.assertEqual(relate(FIRST, NEW, caller=model('new_request'), key=None)['by'], 'error', 'no key, no model')
        self.assertEqual(relate(FIRST, NEW)['by'], 'error')
        self.assertEqual(relate('', NEW, caller=model('new_request'), key='k')['relation'], 'same')
        self.assertEqual(relate(FIRST, NEW, caller=lambda k, t: {'relation': 'new_request'}, key='k')['relation'], 'same', 'no confidence given')

    def test_the_broker_action_is_the_plugins_only_and_health_text_never_reaches_the_model(self):
        r = Router(key_reader=lambda: 'sk-1', taint=lambda text: 'hemoglobin' in text)
        r.relate_caller = model('new_request', 0.95, 'separate')
        with self.assertRaises(ValueError):
            r.call('answer_relate', {'first': FIRST, 'second': NEW})
        self.assertEqual(r.call('answer_relate', {'first': FIRST, 'second': NEW}, True)['relation'], 'new')
        d = r.call('answer_relate', {'first': FIRST, 'second': 'And what did my hemoglobin A1c come back at last month, was it in range?'}, True)
        self.assertEqual((d['relation'], d['reason']), ('same', 'health details: left with the reply'))
        self.assertIn('answer_relate', answer_route.ACTIONS)
        self.assertEqual(answer_route.RELATE_TOOL['input_schema']['properties']['relation']['enum'], ['same_work', 'new_request'])


class BrowserHandover(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.sessions = [{'id': 'b7Kq2mXa91', 'status': 'open', 'provider_id': 'home:pc:b7Kq2mXa91', 'created': time.time()},
                         {'id': 'cloudAAAA1', 'status': 'open', 'provider_id': 'cloud:1', 'created': time.time()},
                         {'id': 'closedBBB2', 'status': 'closed', 'provider_id': 'cloud:2', 'created': time.time()}]
        self.w = WorkStore(os.path.join(self.tmp.name, 'work.sqlite3'), sessions=lambda: self.sessions)

    def test_the_browser_the_reply_opened_becomes_the_tasks(self):
        out = self.w.call('work_handover', {'holder': 'T-7', 'title': 'Harbor manual', 'sessions': ['b7Kq2mXa91']}, True)
        self.assertEqual(out, {'bound': ['b7Kq2mXa91'], 'skipped': []})
        self.assertEqual(self.w.held('T-7'), ['b7Kq2mXa91'])
        self.assertEqual(self.w.holder_of('b7Kq2mXa91')['title'], 'Harbor manual')
        # the task that holds it is not refused its own browser, and may close it; another task is told who has it
        self.assertIsNone(self.w.before_close({'holder': 'T-7'}, 'b7Kq2mXa91') and None)
        with self.assertRaisesRegex(ValueError, r'belongs to background task T-7 "Harbor manual"'):
            self.w.before_close({'holder': 'T-8'}, 'b7Kq2mXa91')
        self.assertEqual(self.w.release('T-7'), ['b7Kq2mXa91'])
        self.assertEqual(self.w.held('T-7'), [])

    def test_only_open_browsers_nobody_holds_and_only_for_a_task(self):
        self.w.bind({'holder': 'T-3', 'title': 'Other'}, 'cloudAAAA1')
        out = self.w.call('work_handover', {'holder': 'T-7', 'title': 't', 'sessions': ['cloudAAAA1', 'closedBBB2', 42, 'b7Kq2mXa91', 'fifthIsIgnored']}, True)
        self.assertEqual(out, {'bound': ['b7Kq2mXa91'], 'skipped': ['cloudAAAA1', 'closedBBB2', '?']}, 'four at most are looked at')
        self.assertEqual(self.w.handover('T-8', 't', ['neverSeen99']), {'bound': [], 'skipped': ['neverSeen99']})
        self.assertEqual(self.w.holder_of('cloudAAAA1')['holder'], 'T-3', 'another task keeps its browser')
        with self.assertRaises(ValueError):
            self.w.call('work_handover', {'holder': 'T-7', 'sessions': ['b7Kq2mXa91']})            # not the plugin
        for bad in ('packet:bills', 'chat', '', None):
            with self.assertRaises(ValueError):
                self.w.call('work_handover', {'holder': bad, 'sessions': ['b7Kq2mXa91']}, True)
        self.assertEqual(self.w.call('work_handover', {'holder': 'T-9', 'sessions': None}, True), {'bound': [], 'skipped': []})

    def test_the_owners_own_browser_lent_to_a_task_is_never_handed_over(self):
        self.w.adopt({'holder': 'T-3', 'title': 'Borrower'}, 'b7Kq2mXa91', 'tab-owner', 'tab-task')
        self.assertEqual(self.w.handover('T-7', 't', ['b7Kq2mXa91']), {'bound': [], 'skipped': ['b7Kq2mXa91']})


if __name__ == '__main__':
    unittest.main()
