"""qr.py (0.57.0): the QR codes for the one-time passkey link. The fixtures are digests of the symbols an independent encoder
(the `qrcode` package, level L, byte mode, the same version and mask) draws for the same bytes: every module must agree."""
import hashlib
import re
import unittest

import qr

URL = 'https://203-0-113-7.sslip.io/assistant/dashboard/passkey/enroll/' + 'k' * 43
# (text, version, mask, digest of the reference symbol)
REFERENCE = [
    ('https://example.com/x', 2, 0, '208fbacaa8bb6182'),
    ('A' * 17, 1, 3, 'e9cff42217a3c024'),          # the most version 1 holds
    ('B' * 18, 2, 5, '0c8fe29f6b5d0beb'),          # one more byte: version 2
    (URL, 6, 2, 'cefbf22a45029f2f'),               # a real link: two blocks
    ('C' * 155, 8, 7, '5fea5c0a0f63b570'),         # version information (7 and up)
    ('D' * 200, 9, 1, 'b4154131ff08be8b'),
    ('E' * 271, 10, 4, '4d072322b7be070e'),        # 16-bit length, blocks of two sizes
    ('F' * 300, 11, 6, '252de4ffface4902'),
    ('G' * 425, 13, 0, '34624243927834d0'),        # the longest
]


def digest(m):
    return hashlib.sha256('\n'.join(''.join('1' if c else '0' for c in row) for row in m).encode()).hexdigest()[:16]


class QrTests(unittest.TestCase):
    def test_symbols_match_an_independent_encoder(self):
        for text, version, mask, want in REFERENCE:
            data = text.encode()
            self.assertEqual(qr.pick_version(len(data)), version, len(data))
            m = qr.build(data, version, mask)
            self.assertEqual(len(m), version * 4 + 17)
            self.assertEqual(digest(m), want, 'version %d mask %d' % (version, mask))

    def test_a_mask_is_chosen_and_the_symbol_is_one_of_the_eight(self):
        m = qr.matrix(URL)
        self.assertIn(digest(m), {digest(qr.build(URL.encode(), 6, k)) for k in range(8)})
        self.assertEqual(digest(qr.matrix(URL, mask=2)), 'cefbf22a45029f2f')

    def test_too_long_is_refused_with_the_numbers(self):
        with self.assertRaises(ValueError) as e:
            qr.matrix('x' * 426)
        self.assertIn('426', str(e.exception))
        self.assertIn('425', str(e.exception))

    def test_svg_is_one_element_with_a_quiet_zone_and_no_script(self):
        s = qr.svg(URL, 232, 'QR code of your one-time passkey link')
        self.assertTrue(s.startswith('<svg ') and s.endswith('</svg>'))
        self.assertIn('viewBox="0 0 49 49"', s, '41 modules and 4 quiet modules each side')
        self.assertIn('aria-label="QR code of your one-time passkey link"', s)
        self.assertNotRegex(s, r'(?i)<script|href=|on\w+=')
        self.assertNotIn(URL, s, 'the link is drawn, not written')
        dark = sum(sum(row) for row in qr.matrix(URL))
        drawn = sum(int(w) for w in re.findall(r'M\d+ \d+h(\d+)v1', s))
        self.assertEqual(drawn, dark, 'every dark module is drawn once')

    def test_terminal_text(self):
        plain = qr.terminal('https://example.com/x', ansi=False).split('\n')
        self.assertEqual({len(l) for l in plain}, {25 + 8})
        self.assertTrue(set(''.join(plain)) <= set(' ▀▄█'))
        self.assertTrue(all(not l.strip() for l in plain[:2]), 'quiet rows on top')
        colour = qr.terminal('https://example.com/x')
        self.assertTrue(all(l.startswith('\033[47m\033[30m') and l.endswith('\033[0m') for l in colour.split('\n')), 'black on white whatever the terminal theme')


if __name__ == '__main__':
    unittest.main()
