"""0.55.1 (M1): an owner approval binds the FULL hash of exactly what will run.

Approval lines (/webapprove, /webtask, /mailsend, /mailtrash, /smssend, /postsend, the health and home approvals) carry the
first 16 hex characters of a SHA-256, because a short line is easy to copy; the whole 64 are accepted too. That part only
says WHICH reviewed item the owner means. What binds the approval is checked here, on the server: the hash of the content
as it is about to run is recomputed and must equal, in full, the hash stored when that content was shown to the owner. So
content changed after the review (by any path) is refused even with the right line.
Standard library only; the same file is installed with the web broker and with the mail broker (a test keeps them equal).
"""
import hmac

HEX = frozenset('0123456789abcdef')


def matches(given, full):
    """The owner's line names this item: 16 or 64 hex characters equal to the start of (or all of) the stored full hash."""
    if not isinstance(given, str) or not isinstance(full, str) or len(full) != 64:
        return False
    g = given.strip().lower()
    if len(g) not in (16, 64) or not set(g) <= HEX:
        return False
    return hmac.compare_digest(g, full[:len(g)])


def bound(given, full, recomputed):
    """matches(), and the content about to run still hashes, in full, to the stored hash of what was reviewed."""
    return matches(given, full) and isinstance(recomputed, str) and hmac.compare_digest(recomputed, full)
