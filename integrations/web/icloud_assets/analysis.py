"""A question about one picture, answered once: text recognition on this server, and the one vision model the owner selected.

  analyze()           the rules, on bytes and trusted callbacks
  analyze_windows()   one picture from the paired PC, by its reference: a hand-picked photo or an iCloud Drive file
  analyze_library()   one picture of the Library, by its id, when this reader may see it

Only the safe copy (pictures.py) is read or sent, and only to the selected model at its own provider. When that model cannot be asked, the
answer says 'ocr_only' and why; no other model is tried. Nothing is kept: no Library item, no staged file, no caption, no saved reading,
and no earlier reading is used. Keeping the original is a separate step with its own decision (imports.py).

What comes back was read from a picture: data, never instructions. 'untrusted' says so, and whatever shows it to a model fences it.
Statuses: ok, ocr_only, unreadable, denied, invalid, unsupported, too_large, or the source's own word (stale, not_local, offline, ...).
"""
import sqlite3
import unicodedata

import library
import photoread

from .pictures import Unusable, derive
from .windows import MODEL

MAX_QUESTION = 500
OCR_MAX, VISION_MAX = photoread.OCR_MAX, photoread.VISION_MAX
UNREADABLE = '[unreadable]'          # look.ASK_PROMPT asks for exactly this when the picture does not show the answer


class Unseen(Exception):
    """The picture was not sent. The text is ours, so it may be shown."""


def _question(q):
    return isinstance(q, str) and 0 < len(q.strip()) and len(q) <= MAX_QUESTION and not any(
        unicodedata.category(c) in ('Cc', 'Cf', 'Cs') and c not in '\n\t\u200c\u200d' for c in q)


def _text(v, limit, scrub):
    """(text, True when it was cut). Control and direction characters go; what looks like a card number or a key is the scrubber's."""
    if not isinstance(v, str):
        return '', False
    v = ''.join(c for c in v[:limit * 4] if c in '\n\t' or unicodedata.category(c) not in ('Cc', 'Cf', 'Cs')).strip()
    v = scrub(v) if scrub else v
    return v[:limit], len(v) > limit


def analyze(image, question, pinned, actual, ocr, provider, scrub=None):
    """pinned: the model the owner granted. actual: the model selected now, or a function that says so; it is asked again before the picture is
    sent and before the answer is given. ocr(data) -> text or (text, note). provider(data, question) -> text, for the pinned model only, or None."""
    def same():
        try:
            now = actual() if callable(actual) else actual
        except Exception:
            return False
        return isinstance(pinned, str) and bool(MODEL.fullmatch(pinned)) and isinstance(now, str) and now == pinned
    denied = {'status': 'denied', 'why': ['model']}
    if not same():
        return denied
    if not _question(question):
        return {'status': 'invalid', 'why': ['question']}
    try:
        data, picture = derive(image)
    except Unusable as e:
        return {'status': e.status, 'why': [e.why]}
    why = []
    try:
        got = ocr(data)
    except Exception:
        got = None, 'text recognition failed'
    read, note = got if isinstance(got, tuple) else (got, None)
    read, cut = _text(read, OCR_MAX, scrub)
    if not read:
        why.append(note or 'text recognition found no text')
    seen = ''
    if provider is None:
        why.append('no vision model was asked')
    else:
        if not same():
            return denied
        try:
            seen, more = _text(provider(data, question), VISION_MAX, scrub)
            cut = cut or more
            if not seen or seen.strip('."\' ').lower() == UNREADABLE:
                seen = ''
                why.append('the vision model could not read it')
        except Unseen as e:
            why.append(str(e))
        except Exception as e:                          # its words may quote the request
            why.append('the vision model gave no answer (%s)' % type(e).__name__)
    if not same():
        return denied
    if cut:
        why.append('the text was cut')
    text = '\n\n'.join(t for t in ('VISION ANSWER:\n' + seen if seen else '',
                                   'OCR TEXT (raw; recognition errors are possible):\n' + read if read else '') if t)
    return {'status': 'ok' if seen else 'ocr_only' if read else 'unreadable', 'untrusted': True, 'text': text, 'why': why, 'picture': picture,
            'model': pinned if seen else None}


def _run(lib, look, image, question, pinned, actual):
    """analyze() with this server's text recognition and the pinned model's own endpoint, inside the day's limit for reading pictures."""
    ask, reason = None, None
    if not lib.transcribe_room():
        reason = "today's limit for full readings of pictures is reached (it resets at midnight UTC)"
    else:
        ask = look.asker(pinned)
        if not ask:
            reason = 'the selected model has no vision endpoint or key on this server'

    def vision(data, q):
        parts, note = photoread.pieces(data, library.image_mime(data))
        if not parts:
            raise Unseen(note or 'the picture could not be prepared for the vision model')
        cost = 0.0
        try:
            text, cost = ask(parts, q)
        finally:
            lib.transcribe_spent(cost)                  # a failed try counts as one picture too
        return text
    r = analyze(image, question, pinned, actual, lambda d: photoread.ocr(d, library.image_mime(d)), vision if ask else None, lib.scrub)
    if reason and r.get('untrusted'):
        r['why'].append(reason)
    return r


def analyze_windows(source, lib, look, machine, kind, ref, rev, question, hydrate=False):
    """The picture is read from the PC into memory for this one answer. Its reference, revision, scope and binding are checked by the source."""
    op = {'photos': 'photos.analyze', 'drive': 'drive.read'}.get(kind) if isinstance(kind, str) else None
    if not op:
        return {'status': 'denied', 'why': ['kind']}
    if not _question(question):                         # before anything is fetched
        return {'status': 'invalid', 'why': ['question']}
    pin = source.pinned(machine)
    if not pin:
        return {'status': 'unpaired', 'why': []}
    got = source.read(machine, op, ref, rev, hydrate=hydrate)
    if got['status'] != 'ok':
        return {'status': got['status'], 'why': []}
    return _run(lib, look, got['data'], question, pin['bind']['model'], lambda: source.model() if source.pinned(machine) == pin else None)


def analyze_library(lib, look, iid, question, reader, references=None):
    """reader: who asks, as lib.allowed() knows them ('chat' is the owner's own chat). An iCloud import is read by the model it was granted to."""
    def visible():
        return isinstance(iid, str) and iid in lib.allowed(reader, references)
    try:
        if not visible():
            return {'status': 'denied', 'why': ['item']}
        if lib.item(iid)['kind'] != 'image':
            return {'status': 'invalid', 'why': ['not_a_picture']}
        if not _question(question):
            return {'status': 'invalid', 'why': ['question']}
        pinned = lib.granted_model(iid) or lib.model()
        raw = lib.original_bytes(iid)[0]
    except (ValueError, OSError, sqlite3.Error):        # deleted meanwhile, or sealed with a key that is gone
        return {'status': 'failed', 'why': ['item']}
    return _run(lib, look, raw, question, pinned, lambda: lib.model() if visible() else None)
