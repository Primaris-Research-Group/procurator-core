"""What one Apple job may do: the rules, whatever carries it out. Apple Notes for now.

apple(scope, job, port, redeem) runs one job and answers with a fixed status word:

  scope   what the owner pinned: {'account', 'folders', 'lists', 'epoch'}. From the broker, never from a tool call
  job     {'op': 'notes.folders'} | {'op': 'notes.search', 'query'} | {'op': 'notes.read', 'id'}
          {'op': 'notes.create', 'folder', 'title', 'text'} | {'op': 'notes.append', 'id', 'rev', 'folder', 'text'}
  port    port(op, job): 'notes.folders' and 'notes.list' give rows as they are now, 'notes.create' and 'notes.append' do it and give the
          item's id. None when no companion is enrolled: the answer is then a handoff, a draft for the owner, and nothing was done
  redeem  redeem(action): the owner's decision on exactly this action, spent once. Only True is a yes. Never called for a read

A write is: look, check, ask for the decision, look again, write once, look a third time. 'verified' means the note reads back on that
Mac exactly as asked; it does not say that iCloud has synced it. When the write was started and its end is not known, the answer is
'unknown' and nothing is tried again. A title never identifies a note: two notes may share one.
"""
import copy
import re
import unicodedata

from .windows import Refused

READS = {'notes.folders': (), 'notes.search': ('query',), 'notes.read': ('id',)}
WRITES = {'notes.create': ('folder', 'title', 'text'), 'notes.append': ('id', 'rev', 'folder', 'text')}
MAX_TEXT = 8000
MAX_TEXT_BYTES = 12000               # as sent: the frame to the Mac holds 16 KiB
MAX_TITLE = 100
MAX_HITS = 20
CONTROL = re.compile(r'[\x00-\x09\x0b-\x1f\x7f-\x9f\u2028\u2029\ufffc\ud800-\udfff]')     # all but the line feed
UNSEEN = re.compile(r'[\u200b\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]')              # the owner could not see these in a preview


def _word(v, most=200):
    return isinstance(v, str) and 0 < len(v) <= most and not CONTROL.search(v) and '\n' not in v


def fold(s):
    """For finding only: case and accents do not matter."""
    return ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c)).casefold()


def _text_ok(op, t):
    """Plain text that a note gives back unchanged. An append starts on a new line, so what is added never runs into what is there."""
    if not isinstance(t, str) or not 0 < len(t) <= MAX_TEXT or CONTROL.search(t) or UNSEEN.search(t) or '\u00a0' in t:
        return False
    body = t[1:] if op == 'notes.append' and t.startswith('\n') else t
    if (op == 'notes.append' and body is t) or not body.strip() or body[-1].isspace():
        return False
    return len(t.encode()) + t.count('\n') + t.count('"') + t.count('\\') <= MAX_TEXT_BYTES


def checked(job):
    """'denied' for an operation there is not, 'invalid' for a job that is not exactly one, else None."""
    op = job.get('op') if isinstance(job, dict) else None
    if not isinstance(op, str) or op not in {**READS, **WRITES}:
        return 'denied'
    if set(job) != {'op', *{**READS, **WRITES}[op]}:
        return 'invalid'
    if any(not _word(job[k]) for k in ('id', 'rev', 'folder') if k in job):
        return 'invalid'
    if op == 'notes.search' and (not _word(job['query'], 100) or len(fold(job['query'].strip())) < 2):
        return 'invalid'
    if 'title' in job and (not _word(job['title'], MAX_TITLE) or UNSEEN.search(job['title']) or '\u00a0' in job['title'] or job['title'] != job['title'].strip()):
        return 'invalid'
    if 'text' in job and not _text_ok(op, job['text']):
        return 'invalid'
    return None


def _scope_ok(s):
    return (isinstance(s, dict) and _word(s.get('account')) and type(s.get('epoch')) is int and s['epoch'] > 0
            and isinstance(s.get('folders'), (list, tuple)) and all(map(_word, s['folders'])))


def _note_ok(scope, r):
    """A note the scope covers: the pinned account, a pinned folder, and plainly neither locked nor shared."""
    return (r.get('account') == scope['account'] and r.get('folder') in scope['folders'] and r.get('locked') is False and r.get('shared') is False
            and _word(r.get('id')) and _word(r.get('rev')) and isinstance(r.get('title'), str) and isinstance(r.get('body'), str))


def _rows(port, op, job):
    try:
        rows = port(op, copy.deepcopy(job))
    except Refused:
        raise
    except Exception:                                        # looking changes nothing, so this is a plain failure
        raise Refused('failed') from None
    if not isinstance(rows, (list, tuple)) or not all(isinstance(r, dict) for r in rows):
        raise Refused('failed')
    return rows


def _one(scope, rows, ref):
    """The one note with this id, or None: not there, two of them, or not in scope. Which of these it was is not said."""
    hits = [r for r in rows if r.get('id') == ref]
    return hits[0] if len(hits) == 1 and _note_ok(scope, hits[0]) else None


def _excerpt(body, q):
    at = fold(body).find(q)
    start = max(0, min(at, len(body)) - 60) if at > 0 else 0
    return ' '.join(body[start:start + 200].split())


def _read(scope, job, port):
    op = job['op']
    if op == 'notes.folders':
        rows = [r for r in _rows(port, op, job) if r.get('account') == scope['account'] and r.get('id') in scope['folders'] and r.get('shared') is False
                and isinstance(r.get('name'), str)]
        return {'status': 'ok', 'untrusted': True, 'folders': [{'id': r['id'], 'name': r['name']} for r in rows]}
    rows = _rows(port, 'notes.list', job)
    if op == 'notes.read':
        r = _one(scope, rows, job['id'])
        if not r:
            return {'status': 'denied'}
        return {'status': 'ok', 'untrusted': True, 'id': r['id'], 'rev': r['rev'], 'folder': r['folder'], 'title': r['title'], 'text': r['body']}
    q = fold(job['query'].strip())
    hits = [r for r in rows if _one(scope, rows, r.get('id')) and (q in fold(r['title']) or q in fold(r['body']))]
    return {'status': 'ok', 'untrusted': True, 'ids': [r['id'] for r in hits[:MAX_HITS]], 'truncated': len(hits) > MAX_HITS,
            'rows': [{**{k: r[k] for k in ('id', 'rev', 'folder', 'title')}, 'excerpt': _excerpt(r['body'], q)} for r in hits[:MAX_HITS]]}


def _before(scope, job, port):
    """(the rows, the note to append to or None, None) or (None, None, why it cannot be done)."""
    rows = _rows(port, 'notes.list', job)
    if job['op'] == 'notes.create':
        return rows, None, None
    r = _one(scope, rows, job['id'])
    if not r or r['folder'] != job['folder']:
        return None, None, 'denied'
    return (rows, r, None) if r['rev'] == job['rev'] else (None, None, 'stale')


def _landed(scope, job, rows, was, ref):
    """The note as it is after the write, when it is exactly what was asked; else None."""
    now = _one(scope, rows, ref)
    if not now or now['folder'] != job['folder']:
        return None
    if job['op'] == 'notes.create':
        return now if (now['title'], now['body']) == (job['title'], job['text']) else None
    return now if (now['title'], now['body']) == (was['title'], was['body'] + job['text']) and now['rev'] != was['rev'] else None


def _write(scope, job, port, redeem):
    if job['folder'] not in scope['folders']:
        return {'status': 'denied'}
    _, _, why = _before(scope, job, port)
    if why:
        return {'status': why}
    if redeem(copy.deepcopy(job)) is not True:
        return {'status': 'denied'}
    rows, was, why = _before(scope, job, port)               # the decision took time: the same questions again
    if why:
        return {'status': why}
    try:
        ref = port(job['op'], copy.deepcopy(job))
    except Refused as e:                                     # refused before anything was written
        return {'status': str(e)}
    except Exception:
        return {'status': 'unknown', 'why': 'no_answer'}
    try:
        fresh = _word(ref) and (ref == job['id'] if was else all(r.get('id') != ref for r in rows))
        now = _landed(scope, job, _rows(port, 'notes.list', job), was, ref) if fresh else None
    except Exception:
        now = None
    if not now:
        return {'status': 'unknown', 'why': 'not_read_back'}
    return {'status': 'verified', 'id': now['id'], 'rev': now['rev'], 'proof': 'read back on the Mac', 'icloud': 'not confirmed'}


def handoff(job):
    """What the owner can do by hand when no companion is enrolled. A draft or an instruction: nothing here was looked up or written."""
    op = job['op']
    say = {
        'notes.folders': ('Open Notes and look at the folder list.', 'Abra Notas y mire la lista de carpetas.'),
        'notes.search': ('Open Notes and search for the words below.', 'Abra Notas y busque las palabras de abajo.'),
        'notes.read': ('Open the note yourself in Notes. It cannot be read from here.', 'Abra usted la nota en Notas. No se puede leer desde aquí.'),
        'notes.create': ('Open Notes, choose the folder, make a new note and paste the draft below.', 'Abra Notas, elija la carpeta, cree una nota nueva y pegue el borrador de abajo.'),
        'notes.append': ('Open the note yourself in Notes, check that it is the right one, and paste the text below at its end.',
                         'Abra usted la nota en Notas, compruebe que es la correcta y pegue el texto de abajo al final.')}[op]
    return {'status': 'handoff', 'done': False, 'op': op, 'draft': {k: job[k].strip('\n') for k in ('query', 'title', 'text') if k in job},
            'steps': {'en': say[0] + ' Nothing has been done yet.', 'es': say[1] + ' Todavía no se ha hecho nada.'}}


def apple(scope, job, port, redeem):
    why = checked(job)
    if why:
        return {'status': why}
    job = copy.deepcopy(job)
    if port is None:
        return handoff(job)
    if not _scope_ok(scope):
        return {'status': 'denied'}
    try:
        return _read(scope, job, port) if job['op'] in READS else _write(scope, job, port, redeem)
    except Refused as e:                                     # only from looking: a write's own refusal is answered in _write
        return {'status': str(e)}
