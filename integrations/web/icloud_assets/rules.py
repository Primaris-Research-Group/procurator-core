"""What Apple Notes and iCloud Reminders jobs have in common: small checks on values, and the one way a write goes.

A write is: look, check, ask for the decision, look again, write once, look a third time. When the write was started and its end is not
known, the answer is 'unknown' and nothing is tried again.
"""
import copy
import re
import unicodedata

from .windows import Refused

CONTROL = re.compile(r'[\x00-\x09\x0b-\x1f\x7f-\x9f\u2028\u2029\ufffc\ud800-\udfff]')     # all but the line feed
UNSEEN = re.compile(r'[\u200b\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]')              # the owner could not see these in a preview


def word(v, most=200):
    return isinstance(v, str) and 0 < len(v) <= most and not CONTROL.search(v) and '\n' not in v


def title_ok(v, most):
    return word(v, most) and not UNSEEN.search(v) and '\u00a0' not in v and v == v.strip()


def fold(s):
    """For finding only: case and accents do not matter."""
    return ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c)).casefold()


def scope_ok(s, places):
    return (isinstance(s, dict) and word(s.get('account')) and type(s.get('epoch')) is int and s['epoch'] > 0
            and isinstance(s.get(places), (list, tuple)) and all(map(word, s[places])))


def rows_of(port, op, job):
    try:
        rows = port(op, copy.deepcopy(job))
    except Refused:
        raise
    except Exception:                                        # looking changes nothing, so this is a plain failure
        raise Refused('failed') from None
    if not isinstance(rows, (list, tuple)) or not all(isinstance(r, dict) for r in rows):
        raise Refused('failed')
    return rows


def one(rows, ref, ok):
    """The one row with this id, or None: not there, two of them, or not in scope. Which of these it was is not said."""
    hits = [r for r in rows if r.get('id') == ref]
    return hits[0] if len(hits) == 1 and ok(hits[0]) else None


def write(job, port, redeem, listing, before, landed):
    """before() -> (the rows, the item to change or None, None) or (None, None, why it cannot be done).
    landed(rows, was, ref) -> the item as it is after the write when it is exactly what was asked, else None."""
    _, _, why = before()
    if why:
        return {'status': why}
    if redeem(copy.deepcopy(job)) is not True:
        return {'status': 'denied'}
    rows, was, why = before()                                # the decision took time: the same questions again
    if why:
        return {'status': why}
    try:
        ref = port(job['op'], copy.deepcopy(job))
    except Refused as e:                                     # refused before anything was written
        return {'status': str(e)}
    except Exception:
        return {'status': 'unknown', 'why': 'no_answer'}
    try:
        fresh = word(ref) and (ref == job['id'] if was else all(r.get('id') != ref for r in rows))
        now = landed(rows_of(port, listing, job), was, ref) if fresh else None
    except Exception:
        now = None
    if not now:
        return {'status': 'unknown', 'why': 'not_read_back'}
    return {'status': 'verified', 'id': now['id'], 'rev': now['rev'], 'proof': 'read back on the Mac', 'icloud': 'not confirmed'}
