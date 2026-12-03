"""0.53.4 (Nov 30 night, FirstUp on the PC: every click on "Learning Center" ended in "'utf-8' codec can't encode character '\\ud83d'
... surrogates not allowed"). Half an emoji (a lone surrogate) in a driver answer is made well formed where the answer is read, and
the plan's fingerprint can no longer fail on one."""
import json
import unittest

import broker as B


class HalfEmoji(unittest.TestCase):
    def test_a_half_emoji_from_the_driver_becomes_a_replacement_character_and_a_whole_one_stays(self):
        raw = json.dumps({'ok': True, 'snapshot': {'title': 'FirstUp', 'text': 'Learning Center \ud83d', 'controls': [{'label': 'News 😀'}]}})
        self.assertIn('\\ud83d', raw)                                        # exactly what the driver sent on Nov 30
        out = B.driver_result(raw + '\n', 'snapshot', 0)
        self.assertEqual(out['snapshot']['text'], 'Learning Center �')
        self.assertEqual(out['snapshot']['controls'][0]['label'], 'News \U0001F600')
        json.dumps(out, ensure_ascii=False).encode('utf-8')                  # writes as UTF-8 again: database, answer, fingerprint
        B.digest(out['snapshot'])

    def test_the_fingerprint_never_fails_on_a_half_emoji_that_reaches_it_another_way(self):
        a = B.digest({'text': 'x \ud83d', 'controls': [{'label': 'Learning Center \udc4d'}]})
        self.assertEqual(len(a), 64)
        self.assertEqual(a, B.digest({'text': 'x \ud83d', 'controls': [{'label': 'Learning Center \udc4d'}]}))

    def test_well_formed_walks_keys_lists_and_leaves_other_values(self):
        self.assertEqual(B.well_formed({'\ud800k': ['a\udfff', 3, None, True]}), {'�k': ['a�', 3, None, True]})
        self.assertIs(B.well_formed('plain'), 'plain')


if __name__ == '__main__':
    unittest.main()
