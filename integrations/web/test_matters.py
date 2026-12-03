"""0.49.1 matter fact sheets and deadline dates."""
import datetime
import tempfile
import unittest
from pathlib import Path

import matters as mt

TODAY = datetime.date(2026, 11, 22)


def store(taint=None):
    return mt.Matters(Path(tempfile.mkdtemp()) / 'matters.sqlite3', taint=taint, now=lambda: 1000.0, today=lambda: TODAY)


class Dates(unittest.TestCase):
    def test_sept_30_plus_21_days_is_oct_21_and_has_passed(self):
        d = mt.date_calc('2026-09-30', 21, 'calendar', TODAY)
        self.assertEqual((d['due'], d['weekday'], d['passed'], d['days_from_today']), ('2026-10-21', 'Wednesday', True, -32))
        self.assertIn('PASSED 32 days ago', mt.when(d))

    def test_future_today_and_weekend_flag(self):
        self.assertIn('in 5 days', mt.when(mt.date_calc('2026-11-20', 7, 'calendar', TODAY)))
        self.assertIn('TODAY', mt.when(mt.date_calc('2026-11-01', 21, 'calendar', TODAY)))
        d = mt.date_calc('2026-11-07', 21, 'calendar', TODAY)             # Nov 28, 2026 is a Saturday
        self.assertEqual((d['weekday'], d['weekend'], d['next_business_day']), ('Saturday', True, '2026-11-30'))

    def test_business_days_skip_weekends(self):
        d = mt.date_calc('2026-11-20', 3, 'business', TODAY)              # Fri + 3 business days = Wed Nov 25
        self.assertEqual((d['due'], d['weekday']), ('2026-11-25', 'Wednesday'))
        self.assertEqual(mt.date_calc('2026-11-23', -1, 'business', TODAY)['due'], '2026-11-20')

    def test_bad_input_is_refused(self):
        for base, days, kind in (('Sept 30', 21, 'calendar'), ('2026-02-30', 1, 'calendar'), ('2026-09-30', 'x', 'calendar'), ('2026-09-30', 21, 'court'),
                                 ('2026-09-30', 99999, 'calendar')):
            with self.assertRaises(mt.MatterError):
                mt.date_calc(base, days, kind, TODAY)


class Store(unittest.TestCase):
    def test_round_trip_sheet_and_computed_deadline(self):
        s = store()
        r = s.call('matter_save', {'matter': 'Legal Matter', 'title': 'Security deposit dispute (Harlow)', 'facts': [
            {'key': 'Owner role', 'value': 'Client who requested deposit dispute', 'source': 'Deposit dispute request, Sept 2026'},
            {'key': 'Docket', 'value': 'SC-26-0101A', 'source': 'Small Claims Court letter', 'as_of': '2026-09-30'}],
            'deadlines': [{'label': 'Review Board appeal', 'base_date': '2026-09-30', 'days': 21, 'rule': 'R. 1:20A-3(d)', 'source': 'njcourts.gov', 'verified': True}]})
        self.assertEqual((r['matter'], len(r['saved'])), ('legal-matter', 3))
        g = s.call('matter_get', {'matter': 'legal-matter'})
        self.assertEqual(g['deadlines'][0]['due'], '2026-10-21')
        self.assertTrue(g['deadlines'][0]['verified'])
        text = s.sheet('legal-matter')
        for part in ('Oct 21, 2026 (Wednesday), PASSED 32 days ago', 'Owner role: Client who requested', 'Do not ask the owner anything this sheet answers', 'Rule verified'):
            self.assertIn(part, text)

    def test_agent_cannot_verify_without_rule_and_source_and_fact_needs_source(self):
        s = store()
        r = s.call('matter_save', {'matter': 'm-one', 'facts': [{'key': 'Party', 'value': 'X'}],
                                   'deadlines': [{'label': 'Appeal', 'base_date': '2026-09-30', 'days': 21, 'verified': True}]})
        self.assertEqual(r['saved'], ['Appeal'])
        self.assertIn('source', r['refused'][0]['why'])
        self.assertFalse(s.get('m-one')['deadlines'][0]['verified'])
        self.assertIn('RULE NOT VERIFIED', s.sheet('m-one'))

    def test_owner_fact_wins_over_agent(self):
        s = store()
        s.call('matter_save', {'matter': 'm-one', 'by': 'owner', 'facts': [{'key': 'Refund sought', 'value': '$16,000'}]}, True)
        r = s.call('matter_save', {'matter': 'm-one', 'facts': [{'key': 'refund sought', 'value': '$20,000', 'source': 'guess'}]})
        self.assertEqual(r['kept'], ['refund sought'])
        self.assertEqual(s.get('m-one')['facts'][0]['value'], '$16,000')
        # "by owner" from the model's socket is not the owner
        r = s.call('matter_save', {'matter': 'm-one', 'by': 'owner', 'facts': [{'key': 'Refund sought', 'value': '$1', 'source': 'x'}]}, False)
        self.assertEqual(r['kept'], ['Refund sought'])

    def test_health_secrets_and_bad_shapes_are_refused(self):
        s = store(taint=lambda t: 'potassium' in t)
        r = s.call('matter_save', {'matter': 'm-one', 'facts': [
            {'key': 'Lab', 'value': 'potassium 5.9', 'source': 'portal'}, {'key': 'SSN', 'value': '123-45-6789', 'source': 'form'},
            {'key': 'Card', 'value': '4111 1111 1111 1111', 'source': 'receipt'}, {'key': '', 'value': 'x', 'source': 'y'},
            {'key': 'Fine', 'value': 'Paid $350 on Sept 10, 2025', 'source': 'Clover receipt'}]})
        self.assertEqual(r['saved'], ['Fine'])
        self.assertEqual(len(r['refused']), 4)
        boom = store(taint=lambda t: 1 / 0)
        self.assertEqual(boom.call('matter_save', {'matter': 'm-two', 'facts': [{'key': 'A fact', 'value': 'v', 'source': 's'}]})['saved'], [])

    def test_resolve_by_name_title_and_alias_longest_match(self):
        s = store()
        s.ensure('legal-matter', 'Security deposit dispute')
        s.ensure('employment', 'Residency employment dispute')
        s.alias('legal-matter', 'Harlow refund')
        self.assertEqual(s.resolve('Prepare a draft reply to the deposit dispute panel'), None)       # "nj deposit dispute" is not in the text
        s.alias('legal-matter', 'deposit dispute')
        self.assertEqual(s.resolve('Prepare a draft reply to the deposit dispute panel'), 'legal-matter')
        self.assertEqual(s.resolve('what about the residency employment dispute and the Harlow refund?'), 'employment')
        self.assertEqual(s.resolve('book a table for two'), None)
        self.assertEqual(s.call('matter_sheet', {'request': 'the deposit dispute letter'}, True)['matter'], 'legal-matter')
        self.assertEqual(s.call('matter_sheet', {'request': 'dinner'}, True), {'matter': None, 'text': ''})

    def test_owner_only_actions_and_forget(self):
        s = store()
        s.call('matter_save', {'matter': 'm-one', 'facts': [{'key': 'Docket', 'value': 'A-1', 'source': 'letter'}]})
        for action in ('matter_forget', 'matter_alias', 'matter_create', 'matter_sheet', 'matter_resolve', 'matter_remove'):
            with self.assertRaises(mt.MatterError):
                s.call(action, {'matter': 'm-one', 'key': 'Docket', 'words': 'abcd'}, False)
        self.assertEqual(s.call('matter_forget', {'matter': 'm-one', 'key': 'docket'}, True)['forgot'], 'docket')
        self.assertEqual(s.get('m-one')['facts'], [])
        with self.assertRaises(mt.MatterError):
            s.call('matter_forget', {'matter': 'm-one', 'key': 'docket'}, True)
        self.assertEqual(s.call('matter_get', {})['matters'][0]['id'], 'm-one')
        self.assertEqual(s.call('date_calc', {'base_date': '2026-09-30', 'days': 21})['due'], '2026-10-21')
        s.call('matter_save', {'matter': 'm-one', 'facts': [{'key': 'Docket', 'value': 'A-1', 'source': 'letter'}]})
        self.assertEqual(s.call('matter_remove', {'matter': 'm-one'}, True), {'removed': 'm-one', 'facts': 1, 'deadlines': 0})
        self.assertEqual(s.call('matters_list', {})['matters'], [])


if __name__ == '__main__':
    unittest.main()
