"""0.59.23 (Dec 29 2026, a pizza site's home page on the owner's PC: every page read "did not complete", pictures worked). One
U+2028 in the page's text cut the driver's answer in two wherever it was read with str.splitlines(). Only \\n separates answers."""
import json
import unittest
from unittest import mock
import lanes
import signin_vault
from broker import driver_result, answer_lines

SEPARATORS = ('\u2028', '\u2029', '\u0085', '\x1c', '\x1d', '\x1e', '\x0b', '\x0c')


class AnswerLines(unittest.TestCase):
    def raw(self, text):
        answer = json.dumps({'ok': True, 'snapshot': {'url': 'https://shop.example/', 'title': 'Shop', 'text': text, 'controls': []}}, ensure_ascii=False)
        return '{"event":"phase","stage":"connect"}\n' + answer + '\n'

    def test_a_page_text_with_a_line_separator_is_still_one_answer(self):
        for ch in SEPARATORS:
            text = 'bacon, sausage' + ch + ' and onion.'
            out = driver_result(self.raw(text), 'snapshot', 0)
            self.assertTrue(out.get('ok'), repr(ch)); self.assertEqual(out['snapshot']['text'], text)
            if ch in SEPARATORS[:3]:      # JSON leaves these three as they are; the others are written as escapes
                self.assertGreater(len(self.raw(text).strip().splitlines()), 2, 'this is what splitlines() did to it')

    def test_bytes_windows_line_ends_and_no_output(self):
        raw = self.raw('one\u2028two')
        self.assertTrue(driver_result(raw.encode(), 'snapshot', 0)['ok'])
        self.assertTrue(driver_result(raw.replace('\n', '\r\n'), 'snapshot', 0)['ok'])
        self.assertEqual(answer_lines(None), ['']); self.assertEqual(answer_lines('a\r\nb\n'), ['a', 'b', ''])
        self.assertFalse(driver_result('', 'snapshot', 0)['ok'])

    def test_a_failed_answer_is_still_read_as_failed(self):
        out = driver_result('{"ok":false,"kind":"tab_gone"}\n', 'snapshot', 0)
        self.assertEqual((out['ok'], out['kind']), (False, 'tab_gone'))

    def test_a_step_that_worked_is_not_called_unconfirmed(self):
        events = ''.join(json.dumps(x) + '\n' for x in ({'event': 'protocol', 'version': 41}, {'event': 'phase', 'stage': 'action'}, {'event': 'effect_started'},
                                                        {'event': 'action_dispatched', 'steps': 1}, {'event': 'phase', 'stage': 'snapshot_after'}))
        self.assertTrue(driver_result(events + self.raw('one\u2028two'), 'act', 1)['ok'])
        self.assertEqual(driver_result(events, 'act', 1)['kind'], 'verification_pending')      # really no answer: as before

    def test_a_home_browsers_start_and_a_vault_answer(self):
        answer = json.dumps({'ok': True, 'outline': 'one\u2028two'}, ensure_ascii=False) + '\n'
        lane = lanes.Lanes.__new__(lanes.Lanes); lane.started, lane.now = {}, lambda: 1.0
        with mock.patch.object(lanes.Lanes, 'opened', lambda self: {}), mock.patch.object(lanes.Lanes, 'submit', lambda self, *a, **k: (answer, 'ok')):
            self.assertEqual(lane.start('pc', 'abc', 'p'), {'id': 'home:pc:abc'})
        vault = signin_vault.SignInVault.__new__(signin_vault.SignInVault)
        with mock.patch.object(signin_vault.SignInVault, 'lanes', mock.Mock(submit=lambda *a, **k: (answer, 'ok'))):
            self.assertEqual(vault._job('pc', {})['outline'], 'one\u2028two')


if __name__ == '__main__':
    unittest.main()
