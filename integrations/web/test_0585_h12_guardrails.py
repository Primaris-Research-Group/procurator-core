"""0.58.5 hotfix 12: work guardrails, broker side (work_shape.py, agent_tune.py, agent_profiles.py, heavy.py, handover.py).
Plugin side: workguard0585h12.test.mjs. T-157 (Dec 22): a request to put emails into a task packet ran as research, on Sonnet with
three Sonnet helpers and a verifier, and cost $5.30 of a $4.50 budget."""
import json
import unittest

import heavy as HV
import work_shape as WS
from test_0580_heavy import box
from test_handover_0572 import Env, job

T157 = ('okay go ahead, transcribe this email conversation between me and the board (just text alone) and then take a look at my icloud correspondance between '
        'me and dana as well as Harbor Rentals and then fold this into a task packet and put it here so i can analyze this further with codex on my machine')
ANALYZE = 'Analyze my correspondence with Dana and Harbor Rentals and tell me whether the December 3 decision can still be refunded.'


def mail(uid, date='Tue, 22 Dec 2026 20:18:38 +0000', body='The decision does not qualify as an refundable decision. ' * 8, **kw):
    return json.dumps({'subject': 'RE: Unit 12 %s' % uid, 'from': 'Dana <c@example.com>', 'date': date, 'uid': uid, 'text': body, **kw})


class Shape(unittest.TestCase):
    def test_the_owners_words_decide(self):
        for text, shape in ((T157, 'transfer'), ('Just show me the 70 notes', 'transfer'), ('Export my correspondence with Harbor Rentals from the last 2 weeks into one file', 'transfer'),
                            ('copy all my emails with Lee this week into a packet for ChatGPT to analyze', 'transfer'), (ANALYZE, 'analysis'),
                            ('Pull together todays emails from Dana and summarize what she recommends', 'analysis'), ('compile a list of the best cardiologists near me', 'analysis'),
                            ('Draft a reply to Dana about the intake packet', 'analysis'), ('What did Dana say about the refund?', 'analysis')):
            self.assertEqual(WS.classify(text)['shape'], shape, text)
        self.assertEqual(WS.classify(T157, research=True)['shape'], 'analysis')      # "research this" is never a transfer
        self.assertEqual(WS.classify(T157, health=True)['shape'], 'analysis')
        self.assertIn('transcribe', WS.classify(T157)['why'])
        self.assertNotIn('analyze', WS.own_words(T157))                              # what the owner will do with it is not asked of PROCURATOR

    def test_the_owners_words_in_spanish(self):              # 0.59.2
        for text, shape in (('Transcribe esta conversación de correo con Dana y ponla en un paquete para que yo pueda analizarla con Codex', 'transfer'),
                            ('Muéstrame los correos de hoy con el banco', 'transfer'), ('Pase los correos de Dana a un solo documento', 'transfer'),
                            ('Exporta mi correspondencia para analizarla con Codex', 'transfer'), ('Recopila mis mensajes con el colegio de las últimas 2 semanas', 'transfer'),
                            ('Junta los correos de hoy y resúmelos', 'analysis'), ('Analiza mi correspondencia con Dana y dime si debo responder', 'analysis'),
                            ('Redacta una respuesta a Dana sobre el paquete', 'analysis'), ('Recopila una lista de los mejores hoteles de Quito', 'analysis'),
                            ('Reúne mis documentos y explícame cuáles faltan', 'analysis'), ('¿Qué dijo Dana sobre el reembolso?', 'analysis')):
            self.assertEqual(WS.classify(text)['shape'], shape, text)
        for text, days in (('los correos de hoy', 0), ('desde ayer', 1), ('mis correos de la semana pasada', 7), ('las últimas 2 semanas', 14), ('los 3 últimos meses', 93)):
            self.assertEqual(WS.window(text)['days'], days, text)
        self.assertTrue(WS.window('toda la correspondencia con Lee desde el principio')['all'])
        for text, acts in (('Envíale una respuesta a Dana', True), ('reserve un hotel', True), ('llame a la clínica', True), ('inicie sesión en el banco', True),
                           ('Analice los correos de la llamada de ayer', False), ('Lea mis correos y dígame qué dicen', False)):
            self.assertEqual(bool(HV.OUTWARD_WORDS.search(text)), acts, text)

    def test_the_period_and_the_record_limit(self):
        self.assertEqual(WS.window('fold todays emails into a packet'), {'days': 0, 'words': 'today'})
        self.assertEqual(WS.window('my emails from the last 2 weeks')['days'], 14)
        self.assertEqual(WS.window('copy all my emails with Lee this week')['days'], 7)     # a named period wins over "all my emails"
        self.assertTrue(WS.window('the entire history of my correspondence with Sam')['all'])
        self.assertIsNone(WS.window(T157))
        self.assertEqual([WS.classify(T157)['records_cap'], WS.classify(ANALYZE)['records_cap'], WS.classify(ANALYZE, research=True)['records_cap']], [30, 60, 120])


class Plan(unittest.TestCase):
    def setUp(self):
        self.b = box()
        self.plan = lambda request, task='T-1', **kw: self.b.agents.call('agent_plan', {'task': task, 'request': request, 'hints': {'agent': 'document-analyst'}, **kw}, True)

    def test_t157_is_a_records_task_under_a_dollar(self):
        s = self.plan(T157, parts=3, estimate={'sources': 3, 'stakes': 'medium'})
        self.assertEqual((s['shape'], s['lead'], s['helpers']['max'], s['verifier']['on'], s['budget_usd']), ('transfer', {'model': 'haiku', 'effort': 'low'}, 0, False, 0.75))
        self.assertEqual((s['guard']['shape'], s['guard']['records_cap'], s['guard']['window'], s['pick']['shape']), ('transfer', 30, None, 'transfer'))
        self.assertEqual(s['effort_cap'], 'low')                                     # /effort jobs high does not lift a records task
        self.assertIn('moving records', s['reasons']['shape'])
        self.assertIn('copied by code', s['reasons']['verifier'])
        self.assertIn('mail_icloud_read', s['tools'])                                # the agent keeps its tools: a wrong guess can still work
        c = self.b.heavy.check('T-1', s, T157)
        self.assertFalse(c['heavy'])                                                 # it runs by itself: likely under the $2 limit
        self.assertLessEqual(c['high'], 0.75)

    def test_the_owners_choices_still_win(self):
        s = self.b.agents.call('agent_plan', {'task': 'T-2', 'request': T157, 'hints': {'agent': 'document-analyst', 'model': 'sonnet', 'verifier': 'on', 'budget': '3'}}, True)
        self.assertEqual((s['shape'], s['lead']['model'], s['verifier']['on'], s['budget_usd']), ('transfer', 'sonnet', True, 3.0))

    def test_analysis_helpers_gather_on_the_routine_model(self):
        s = self.plan(ANALYZE, parts=3, estimate={'sources': 3, 'stakes': 'medium'})
        self.assertEqual((s['shape'], s['lead']['model'], s['helpers']['max']), ('analysis', 'sonnet', 3))
        self.assertEqual(s['helpers'], {'max': 3, 'model': 'haiku', 'effort': 'low'})
        self.assertIn('gather on the routine model', s['reasons']['helpers'])
        self.assertLessEqual(s['budget_usd'], 3.5)                                   # it was $4.00 to $4.50 with three Sonnet helpers
        self.assertEqual((s['guard']['shape'], s['guard']['records_cap'], s['guard']['gather_share'], s['guard']['verify_share'], s['guard']['hard']), ('analysis', 60, 0.6, 0.15, 1.1))

    def test_a_helpers_setting_the_owner_made_is_kept(self):
        self.b.agents.call('agent_settings_set', {'id': 'document-analyst', 'patch': {'helpers': {'max': 4, 'model': 'sonnet', 'effort': 'medium'}}}, True)
        s = self.plan(ANALYZE, parts=3, estimate={'sources': 3, 'stakes': 'medium'})
        self.assertEqual((s['helpers']['model'], s['helpers']['effort']), ('sonnet', 'medium'))
        self.assertNotIn('routine model', s['reasons']['helpers'])

    def test_health_and_packets_get_no_guard(self):
        h = self.b.agents.call('agent_plan', {'task': 'T-3', 'request': 'Copy my lab results and my A1c values into a packet', 'hints': {'agent': 'health-records'}}, True)
        self.assertTrue(h['health'])
        self.assertNotIn('guard', h)
        self.assertNotEqual(h.get('shape'), 'transfer')
        p = self.b.agents.plan('T-4', T157, hints={'agent': 'document-analyst'}, packet=True)
        self.assertNotIn('guard', p)

    def test_reading_mail_is_not_an_action_that_skips_the_gate(self):
        s = self.plan(ANALYZE, parts=3, estimate={'sources': 3, 'stakes': 'medium'})
        s = {**s, 'budget_usd': 4.5, 'pick': {**s['pick'], 'actions': ['mail', 'browser']}}
        c = self.b.heavy.check('T-1', s, ANALYZE)
        self.assertTrue(c['heavy'])                                                  # T-157 started by itself at $4.50
        c2 = self.b.heavy.check('T-1', s, ANALYZE + ' Then send Dana a reply.')
        self.assertFalse(c2['heavy'])
        self.assertIn('only PROCURATOR can take', c2['why'])


class Records(unittest.TestCase):
    def setUp(self):
        self.e = Env()
        self.sent = []
        self.e.cw.send_file = lambda data, name, caption, mime: self.sent.append((name, data.decode('utf-8'), caption, mime))
        self.e.work.put(job(5, title='board, Dana and Harbor Rentals packet', request=T157, status='running', result=None,
                            notes=[{'at': 1, 'leg': 1, 'heading': 'Records so far', 'text': 'R1 Dana Dec 22. R2 the long thread.'}]))
        self.e.work.put(job(7, setup={'health': True, 'agent': 'health-records'}, title='Lab results'))
        self.add = lambda tool='mail_icloud_read', args=None, text=None, **kw: self.e.cw.call('handover_asset_add', {'task': 'T-5', 'tool': tool, 'args': args or {'uid': 1}, 'text': text or mail(1), **kw}, True)

    def test_every_session_keeps_what_it_opens_and_pages_are_one_record(self):
        a = self.add(args={'uid': 62205, 'folder_id': 'inbox'}, text=mail(62205), role='helper', part=2, cap=60)
        self.assertEqual((a['r'], a['records'], a['kind']), (1, 1, 'mail'))
        # a long message read in pages, the second page arriving first (two reads side by side)
        p2 = self.add(args={'uid': 61955, 'offset': 20000}, text=mail(61955, body='SECOND PAGE of the thread. ' * 10), role='lead')
        p1 = self.add(args={'uid': 61955}, text=mail(61955, date='Fri, 18 Dec 2026 21:14:49 +0000', body='FIRST PAGE of the thread. ' * 10), role='lead')
        self.assertEqual((p2['r'], p1['r']), (2, 2))                                 # one record, whatever the pages
        again = self.add(args={'uid': 62205, 'folder_id': 'inbox'}, text=mail(62205), role='helper', part=3)
        self.assertEqual((again['kept'], again['why'], again['r']), (None, 'already kept', 1))
        recs = self.e.cw.merged_records('T-5')
        self.assertEqual([(r['id'], r['pages'], r['by']) for r in recs], [('R1', 1, 'part 2'), ('R2', 2, 'lead')])
        self.assertLess(recs[1]['text'].index('FIRST PAGE'), recs[1]['text'].index('SECOND PAGE'))
        self.assertEqual([r['id'] for r in self.e.cw.records('T-5')], ['A1', 'A2', 'A3'])
        self.assertIn('FIRST PAGE', self.e.cw.records('T-5')[1]['text'])             # a prepared pack shows the pages in order too (T-158: A1, A4, A2)
        idx = self.e.cw.call('handover_record_index', {'id': 'T-5'}, True)
        self.assertEqual(idx['records'], 2)
        self.assertIn('R1 mail: RE: Unit 12 62205', idx['text'])
        self.assertIn('opened by part 2', idx['text'])
        self.assertNotIn('refundable', idx['text'])                                  # an index, never the text

    def test_outlook_and_the_tasks_own_limit(self):
        self.assertEqual(self.add('outlook_mail', {'op': 'open', 'message_id': 'AAQk'}, mail(9))['kind'], 'mail')
        for i in range(2, 4):
            self.add(args={'uid': i}, text=mail(i), cap=3)
        full = self.add(args={'uid': 99}, text=mail(99), cap=3)
        self.assertTrue(full['full'])
        self.assertEqual(full['records'], 3)
        self.assertIsNone(self.add(args={'uid': 5}, text='BLOODWORK ' + mail(5))['kept'])                       # health content is never kept
        self.assertIsNone(self.e.cw.call('handover_asset_add', {'task': 'T-7', 'tool': 'mail_icloud_read', 'args': {'uid': 1}, 'text': mail(1)}, True)['kept'])

    def test_the_packet_is_built_and_posted_in_code(self):
        self.add(args={'uid': 62205}, text=mail(62205, body='Although we requested to refund, it does not qualify as an refundable decision. ' * 3), role='lead')
        self.add(args={'uid': 61955}, text=mail(61955, date='Fri, 18 Dec 2026 21:14:49 +0000', body='I recommend you make contact to the rental office today. ' * 3), role='lead')
        r = self.e.cw.call('handover_packet_send', {'id': 'T-5', 'index': 'R1 Dana, Dec 22.\nR2 Dana Fw, Dec 18.\nMISSING: the Dec 3 letter.', 'partial': ''}, True)
        self.assertEqual((r['file'], r['records'], r['kinds']), ('T-5-packet.md', 2, {'mail': 2}))
        name, text, caption, mime = self.sent[0]
        self.assertEqual((name, mime), ('T-5-packet.md', 'text/markdown; charset=utf-8'))
        self.assertIn('2 of your records in full, copied by code', caption)
        self.assertIn('no model retyped, shortened or summarized it', text)
        self.assertIn('MISSING: the Dec 3 letter.', text)
        self.assertIn('### R1 · mail · RE: Unit 12 62205', text)
        self.assertEqual(text.count('it does not qualify as an refundable decision.'), 3)                       # the whole record, word for word
        self.assertLess(text.index('| R2 | mail | Fri, 18 Dec 2026'), text.index('| R1 | mail | Tue, 22 Dec 2026'))   # the chronology: oldest first
        self.assertIn('**1. Records so far**', text)
        self.assertIn('transcribe this email conversation', text)
        partial = self.e.cw.packet('T-5', partial='it reached its cap of $0.75')[0]
        self.assertIn('The gathering stopped early (it reached its cap of $0.75)', partial)
        with self.assertRaises(ValueError):
            self.e.cw.call('handover_packet_send', {'id': 'T-7'}, True)                # a health task never leaves
        with self.assertRaises(ValueError):
            self.e.cw.call('handover_packet_send', {'id': 'T-5'}, False)               # owner socket only

    def test_the_saved_notes_of_a_task_as_one_file(self):
        notes = [{'at': i, 'leg': 1, 'part': 2, 'heading': 'Part 2 · note%03d' % i, 'text': ('Verbatim text of message %d. ' % i) * 40} for i in range(70)]
        self.e.work.put(job(157, title='board, Dana and Harbor Rentals Codex packet', request=T157, status='needs_owner', budget_stop=True, notes=notes,
                            result='It reached its budget of $4.50 (spent about $5.30) before finishing. Its 70 notes are kept.',
                            draft_result='B2. THE PACKET the lead had written.', verify={'status': 'issues', 'model': 'GPT-6.2 Sol', 'report': '1. Reconcile the ACGME dates.'}))
        r = self.e.cw.call('handover_notes_send', {'id': 'T-157'}, True)
        self.assertEqual((r['file'], r['notes'], r['shown'], r['has_answer']), ('T-157-notes.md', 70, 70, True))
        name, text, caption, _ = self.sent[0]
        self.assertIn('Its 70 saved notes and the answer it had written', caption)
        self.assertIn('## Answer it had written (not delivered)', text)
        self.assertIn('B2. THE PACKET the lead had written.', text)
        self.assertIn('## Verifier (GPT-6.2 Sol): issues', text)
        self.assertLess(text.index('### [1] Part 2 · note000'), text.index('### [70] Part 2 · note069'))
        self.assertEqual(text.count('Verbatim text of message 69. '), 40)            # in full: nothing is cut
        self.assertIn('Nothing was run to make this file', text)
        with self.assertRaises(ValueError):
            self.e.cw.call('handover_notes_send', {'id': 'T-7'}, True)


if __name__ == '__main__':
    unittest.main()
