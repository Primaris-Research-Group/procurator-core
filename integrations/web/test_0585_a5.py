"""0.58.5 A5 (Dec 18: 22 refusals in 8 cases, one case four times in a row; Dec 17: 17 in 6): "Unsupported text or length" at
web_task_complete. The refusal now names the field, its limit and the length sent, and says to shorten it. Line breaks (\\r\\n made
\\n) are allowed only in the answer and in requirement notes; every other field keeps refusing them, a typed value above all (a line
break there could act as Enter). Other control characters and the direction controls stay refused everywhere.
"""
import json
import unittest

import broker as B
import task_controller as TC
from test_0540 import Base

URL = 'https://www.example.com/trails'


class Text(unittest.TestCase):
    def test_an_over_long_field_names_itself_its_limit_and_the_length_sent(self):
        with self.assertRaisesRegex(ValueError, r'^Unsupported text or length: answer is 1,501 characters; its limit is 1,500\. Shorten it and send it again\.$'):
            B.text('x' * 1501, 1500, 'answer', lines=True)
        with self.assertRaisesRegex(ValueError, r'^Unsupported text or length: the text is 501 characters; its limit is 500\.'):
            B.text('x' * 501)

    def test_line_breaks_only_where_allowed(self):
        self.assertEqual(B.text('one\r\ntwo\nthree', 100, 'answer', lines=True), 'one\ntwo\nthree')
        with self.assertRaisesRegex(ValueError, r'^Unsupported text or length: title holds a line break \(U\+000A\); it takes one line\.'):
            B.text('one\ntwo', 100, 'title')

    def test_other_control_characters_and_direction_controls_are_refused_everywhere(self):
        for ch in ('\x00', '\x07', '\t', '\x1b', '\r'):
            with self.subTest(ch=repr(ch)):
                with self.assertRaisesRegex(ValueError, r'^Unsupported text or length: answer holds a control character \(U\+00'):
                    B.text('a' + ch + 'b', 100, 'answer', lines=True)
        for ch in '\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069':
            with self.subTest(ch=repr(ch)):
                with self.assertRaisesRegex(ValueError, r'^Unsupported text or length: answer holds a direction control \(U\+20'):
                    B.text('a' + ch + 'b', 100, 'answer', lines=True)
                with self.assertRaisesRegex(ValueError, 'direction control'):
                    B.text('a' + ch + 'b', 100, 'title')


class InTheTask(Base):
    def setUp(self):
        super().setUp()
        self.reqs(['the trail length'])
        self.step([{'kind': 'click', 'ref': 'e3'}])
        self.b.note_read(self.s['id'], URL, {'url': URL, 'title': 'Trails', 'text': 'Riverside Trail\n4.2 miles\nOpen daily'})

    def test_an_over_long_answer_or_note_names_itself_and_its_limit(self):
        with self.assertRaisesRegex(ValueError, r'answer is 1,501 characters; its limit is 1,500\. Shorten it'):
            self.complete(answer='x' * 1501, outcome='found', requirements_check=[{'n': 1, 'met': True, 'page': URL}])
        with self.assertRaisesRegex(ValueError, r'requirements_check note \(requirement 1\) is 201 characters; its limit is 200\. Shorten it'):
            self.complete(answer='Riverside Trail', outcome='partial', requirements_check=[{'n': 1, 'met': False, 'note': 'n' * 201}])
        with self.assertRaisesRegex(ValueError, r'requirements_check page \(requirement 1\) is 2,049 characters; its limit is 2,048'):
            self.complete(answer='Riverside Trail', outcome='found', requirements_check=[{'n': 1, 'met': True, 'page': URL + '?' + 'q' * (2049 - len(URL) - 1)}])

    def test_an_over_long_requirement_names_itself(self):
        with self.assertRaisesRegex(ValueError, r'requirement 2 is 151 characters; its limit is 150'):
            self.reqs(['the trail length', 'r' * 151])

    def test_an_answer_with_line_breaks_is_accepted_as_written(self):
        out = self.complete(answer='Riverside Trail\r\n4.2 miles\nOpen daily', outcome='found', requirements_check=[{'n': 1, 'met': True, 'page': URL}])
        self.assertEqual(out['status'], 'complete')
        self.assertEqual(json.loads(self.b.tasks.row(self.id)['result'])['answer'], 'Riverside Trail\n4.2 miles\nOpen daily')

    def test_a_note_with_line_breaks_is_accepted(self):
        for _ in range(3):                                         # the route ladder holds a partial answer twice, then keeps it
            try:
                out = self.complete(answer='Riverside Trail', outcome='partial', requirements_check=[{'n': 1, 'met': False, 'note': 'The page lists\nno length.'}])
                break
            except ValueError as e:
                self.assertIn('ROUTE LADDER', str(e))
        self.assertEqual(json.loads(self.b.tasks.row(self.id)['result'])['requirements'][0]['note'], 'The page lists no length.')
        self.assertEqual(out['status'], 'complete')

    def test_a_direction_control_in_the_answer_or_a_note_is_refused(self):
        with self.assertRaisesRegex(ValueError, r'answer holds a direction control \(U\+202E\)'):
            self.complete(answer='Riverside \u202eliarT', outcome='found', requirements_check=[{'n': 1, 'met': True, 'page': URL}])
        with self.assertRaisesRegex(ValueError, r'requirements_check note \(requirement 1\) holds a direction control \(U\+2066\)'):
            self.complete(answer='Riverside Trail', outcome='partial', requirements_check=[{'n': 1, 'met': False, 'note': 'no \u2066length'}])

    def test_a_line_break_in_a_steps_typed_value_is_still_refused(self):
        with self.assertRaisesRegex(ValueError, r'"Search" is a one-line box, so it takes no line breaks'):    # e0: the page's one-line search box
            self.step([{'kind': 'fill', 'ref': 'e0', 'value': 'riverside\ntrail'}])

    def test_a_line_break_in_a_requirement_is_still_refused(self):
        with self.assertRaisesRegex(ValueError, 'line break'):
            self.b.call('task_requirements', {'id': self.id, 'runtime_context': self.ctx(), 'requirements': ['the trail\nlength']})

    def ctx(self):
        from test_0540 import CONTEXT
        return CONTEXT


class Limits(unittest.TestCase):
    def test_the_server_keeps_its_web_task_complete_limits_in_one_place(self):
        self.assertEqual(TC.COMPLETE_LIMITS, {'answer': 1500, 'page': 2048, 'note': 200})


if __name__ == '__main__':
    unittest.main()
