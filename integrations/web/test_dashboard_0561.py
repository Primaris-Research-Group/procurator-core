"""0.56.1: the dashboard findings of the Dec 3 browser battery (claude/PROCURATOR_DASHBOARD_BATTERY_TRIAGE_AND_FIX_PLAN_2026-12-03.md).

D1  Activity showed 25 entries whatever the window: the page asked the store for 300, and the store replaced any limit above
    100 with 25, silently. Now a limit is cut to 100, the store says how many match, and the page pages with Newer and Older.
D3  Overview listed 4 tasks that need the owner and Agents › Tasks now listed 9: Agents also showed tasks archived after a
    week, which can no longer be answered, and told the owner to answer them. Both lists now share one rule and name the
    archived ones in one line.
D5  Library said to connect Google "under Setup"; Connections is under Settings.
D6  A packet whose labels were written without the bold was accepted as a guessed kind, and the page did not say why.
D9  Setup said "No OpenAI key" while the chat ran on a GPT model: it looked only at .env.
D10 A managed browser refused the template download; the templates are now on the page with a Copy button, and the
    page counts the kinds (it said five; there are six).
"""
import os
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import packets
import setup_core
from test_dashboard_0560 import Base


class ActivityIsNeverCutSilently(Base):
    def fill(self, n):
        for i in range(n):
            self.b.activity.record({'key': 'entry-%04d' % i, 'kind': 'email', 'title': 'Email %d' % i, 'status': 'completed'}, 'mail')

    def test_store_clamps_and_counts(self):
        self.fill(130)
        r = self.b.activity.search({'days': 7, 'limit': 300})
        self.assertEqual(len(r['entries']), 100, 'a limit above 100 is cut to 100, not replaced by 25')
        self.assertEqual((r['total'], r['more'], r['offset']), (130, True, 0))
        r2 = self.b.activity.search({'days': 7, 'limit': 100, 'offset': 100})
        self.assertEqual((len(r2['entries']), r2['more']), (30, False))
        self.assertFalse({e['id'] for e in r['entries']} & {e['id'] for e in r2['entries']}, 'parts do not overlap')
        self.assertEqual(len(self.b.activity.search({'days': 7})['entries']), 25, 'the default for the assistant is unchanged')
        self.assertEqual(len(self.b.activity.search({'days': 7, 'limit': 'many'})['entries']), 25)
        self.assertEqual(len(self.b.activity.search({'days': 7, 'limit': True})['entries']), 25)
        self.assertEqual(len(self.b.activity.search({'days': 7, 'limit': 0})['entries']), 1)
        self.assertEqual(self.b.activity.search({'days': 7, 'offset': -5})['offset'], 0)

    def test_page_says_how_many_and_pages(self):
        self.fill(130)
        page = self.dash.page_activity({'days': ['7']})
        self.assertIn('Showing 1–100 of 130', page)
        self.assertEqual(page.count('<tr><td class="small">'), 100)
        self.assertIn('/activity?days=7&offset=100">Older →', page)
        older = self.dash.page_activity({'days': ['7'], 'offset': ['100']})
        self.assertIn('Showing 101–130 of 130', older)
        self.assertIn('offset=0">← Newer', older)
        self.assertNotIn('Older →', older)
        kinded = self.dash.page_activity({'days': ['7'], 'kind': ['email']})
        self.assertIn('kind=email&offset=100', kinded)

    def test_small_list_has_no_pager_and_api_reports_total(self):
        self.fill(3)
        page = self.dash.page_activity({'days': ['7']})
        self.assertIn('Showing 1–3 of 3', page)
        self.assertNotIn('Older', page)
        r = self.dash.api('GET', 'activity', {'days': '7'}, None)
        self.assertEqual((len(r['entries']), r['total'], r['more'], r['limit']), (3, 3, False, 100))

    def test_hostile_kind_is_quoted_in_links(self):
        self.fill(120)
        page = self.dash.page_activity({'days': ['7'], 'kind': ['"><script>x</script>']})
        self.assertNotIn('<script>x', page)


class OneRuleForWaitingTasks(Base):
    def put(self, tid, n, status, archived=False):
        self.b.work.put({'id': tid, 'n': n, 'kind': 'job', 'status': status, 'title': 'Task ' + tid, 'created_ms': (time.time() - 11 * 86400) * 1000})
        if archived:
            self.b.work.archive(tid)

    def test_overview_and_agents_agree_and_archived_are_named(self):
        self.put('T-20', 20, 'needs_owner', archived=True)
        self.put('T-21', 21, 'needs_owner', archived=True)
        self.put('T-30', 30, 'needs_owner')
        self.put('T-31', 31, 'running')
        self.put('T-32', 32, 'done', archived=True)
        live, archived = self.dash.task_lists()
        self.assertEqual(sorted(t['id'] for t in live), ['T-30', 'T-31'])
        self.assertEqual(sorted(t['id'] for t in archived), ['T-20', 'T-21'], 'only archived tasks that still waited for the owner')
        overview = [i['id'] for i in self.dash.attention_items() if i['kind'] == 'task']
        agents = [t['id'] for t in self.dash.running_tasks() if t['status'] == 'needs_owner']
        self.assertEqual(overview, ['task:T-30'])
        self.assertEqual(agents, ['T-30'], 'the same tasks on both pages')
        note = self.dash.archived_note()
        self.assertIn('2 tasks waited a week for you and were archived unanswered', note)
        self.assertIn('T-21, T-20', note)
        self.assertIn('no longer be answered', note)
        self.assertIn('id="att-archived"', self.dash.attention_html())
        self.assertIn('id="tasks-archived"', self.dash.page_agent_list())
        self.assertNotIn('/jobcancel T-20', self.dash.page_agent_list(), 'no advice to answer or cancel what cannot be')
        r = self.dash.api('GET', 'attention', {}, None)
        self.assertEqual(sorted(r['archived_unanswered']), ['T-20', 'T-21'])
        self.assertEqual(r['count'], 1)

    def test_nothing_waiting_still_names_archived(self):
        self.put('T-20', 20, 'needs_owner', archived=True)
        page = self.dash.page_overview()
        self.assertIn('Nothing is waiting for you', page)
        self.assertIn('1 task waited a week for you and was archived unanswered: T-20', page)

    def test_old_archive_is_not_named_forever(self):
        self.put('T-20', 20, 'needs_owner', archived=True)
        later = time.time() + 31 * 86400
        with mock.patch.object(self.dash, 'now', lambda: later):
            self.assertEqual(self.dash.task_lists()[1], [])
            self.assertEqual(self.dash.archived_note(), '')


class Wording(Base):
    def test_library_points_to_settings_connections(self):
        src = Path(__file__).with_name('dashboard.py').read_text(encoding='utf-8')
        self.assertNotIn('Needs Google connected under Setup', src)
        self.assertIn('Needs Google connected under Settings › Connections', src)

    def test_templates_on_the_page_with_copy_and_count(self):
        page = self.dash.page_packets()
        self.assertIn('Templates for the %d kinds' % len(packets.KINDS), page)
        self.assertNotIn('the five kinds', page)
        for k in packets.KINDS:
            self.assertIn('data-copy="tpl-%s"' % k, page)
            self.assertIn('id="tpl-%s"' % k, page)
        self.assertIn('**Kind:**', page.replace('&#x27;', "'").replace('&quot;', '"'))
        import dashboard_assets
        self.assertIn("closest('button[data-copy]')", dashboard_assets.JS if hasattr(dashboard_assets, 'JS') else Path(dashboard_assets.__file__).read_text())


class PacketLabelsThatWereNotRead(unittest.TestCase):
    def test_plain_labels_are_named(self):
        r = packets.validate({'x.md': 'Revision: r1\nKind: coding\nGoal: test it\n**Kinds:** coding\n\nWords about a repo.\n'})
        self.assertTrue(r['ok'], 'the rules do not change: a guessed kind only warns')
        w = '\n'.join(r['warnings'])
        self.assertIn('line 2, "Kind": written without the bold, so it was not read (write **Kind:**)', w)
        self.assertIn('line 1, "Revision"', w)
        self.assertIn('"Kinds": not a label packets use', w)
        self.assertIn('A guessed kind only warns where a stated kind would refuse', w)

    def test_a_proper_packet_gets_no_label_warning(self):
        t = packets.TEMPLATES['administrative']
        r = packets.validate({'administrative-packet.md': t})
        self.assertFalse([w for w in r['warnings'] if 'not read' in w or 'not a label' in w], r['warnings'])


class SetupSeesOpenAIWhereverItIs(Base):
    def test_access_sources(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / '.env').write_text('ANTHROPIC_API_KEY=x\n')
            with mock.patch.object(setup_core, 'STATE_WEB', root / 'web'):
                self.assertIsNone(setup_core.openai_access(root))
                (root / 'auth-profiles').mkdir()
                (root / 'auth-profiles' / 'openai-codex.json').write_text('{}')
                self.assertEqual(setup_core.openai_access(root), 'gateway')
                (root / 'web' / 'keys').mkdir(parents=True)
                (root / 'web' / 'keys' / 'openai.key').write_text('sk-' + 'x' * 30)
                self.assertEqual(setup_core.openai_access(root), 'broker')
                (root / '.env').write_text('OPENAI_API_KEY=sk-abc\n')
                self.assertEqual(setup_core.openai_access(root), 'env')

    def test_setup_words(self):
        self.assertIn('OpenAI access (a sign-in held by the gateway)', self.dash.openai_words({'openai_access': 'gateway'}))
        with mock.patch.object(self.dash, 'model_info', lambda: {'primary': 'openai/gpt-6.1-terra'}):
            w = self.dash.openai_words({})
        self.assertIn('The chat runs on a GPT model', w)
        self.assertNotIn('No OpenAI key', w)
        with mock.patch.object(self.dash, 'model_info', lambda: {'primary': 'anthropic/claude-sonnet-5-5'}):
            self.assertIn('No OpenAI key', self.dash.openai_words({}))


if __name__ == '__main__':
    unittest.main()
