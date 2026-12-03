"""0.55.1 (M1): an owner approval names a review with 16 (or 64) hex characters, and binds the FULL hash of what will run."""
import hashlib
import unittest
from pathlib import Path

import approval_hash as A

HERE = Path(__file__).resolve().parent
FULL = hashlib.sha256(b'the exact reviewed content').hexdigest()
OTHER = hashlib.sha256(b'content changed after the review').hexdigest()


def flip(c):
    return '1' if c == '0' else '0'


class Matches(unittest.TestCase):
    def test_sixteen_or_sixty_four_characters_name_the_review(self):
        self.assertTrue(A.matches(FULL[:16], FULL)); self.assertTrue(A.matches(FULL, FULL))
        self.assertTrue(A.matches(' ' + FULL[:16].upper() + '\n', FULL))

    def test_anything_else_is_refused(self):
        for given in (FULL[:15], FULL[:17], FULL[:32], '', None, 16, FULL[:15] + flip(FULL[15]), FULL[:63] + flip(FULL[63]),
                      'g' * 16, FULL[:16] + ' x'):
            self.assertFalse(A.matches(given, FULL), given)

    def test_a_stored_hash_that_is_not_full_never_approves(self):   # rows made before 0.55.1 kept only what the line showed in some places
        self.assertFalse(A.matches(FULL[:16], FULL[:16])); self.assertFalse(A.matches(FULL[:16], None))


class Bound(unittest.TestCase):
    def test_the_content_about_to_run_must_hash_to_the_reviewed_hash(self):
        self.assertTrue(A.bound(FULL[:16], FULL, FULL))
        self.assertFalse(A.bound(FULL[:16], FULL, OTHER))          # changed after the review: refused with the right line
        self.assertFalse(A.bound(FULL[:16], FULL, None))
        self.assertFalse(A.bound(OTHER[:16], FULL, FULL))


class SameFileForBothBrokers(unittest.TestCase):
    def test_the_web_and_mail_copies_are_identical(self):
        other = HERE.parent / ('mail' if HERE.name == 'web' else 'web') / 'approval_hash.py'
        if not other.exists():
            self.skipTest('the other broker is not in this tree')
        self.assertEqual((HERE / 'approval_hash.py').read_bytes(), other.read_bytes())


class EveryApprovalUsesIt(unittest.TestCase):
    """No approval compares a short code by itself any more."""
    SITES = {'web/broker.py': 'approval_hash.bound(', 'web/task_controller.py': 'approval_hash.bound(', 'web/health.py': 'approval_hash.bound(',
             'web/home_policy.py': 'approval_hash.bound(', 'web/publish.py': 'approval_hash.matches(', 'mail/broker.py': 'approval_hash.bound(',
             'mail/sms.py': 'approval_hash.bound('}

    def test_each_approval_point(self):
        root = HERE.parent
        for rel, call in self.SITES.items():
            p = root / rel
            if not p.exists():
                continue
            src = p.read_text()
            self.assertIn(call, src, rel)
            self.assertNotRegex(src, r"hash'\)\s*!=\s*\w+\['hash'\]\[:16\]", rel)
            self.assertNotRegex(src, r"h != p\['hash'\]\[:16\]", rel)


if __name__ == '__main__':
    unittest.main()
