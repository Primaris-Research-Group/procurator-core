"""What one iCloud Reminders job may do. companion.apple() runs it; rules.py says how a write goes.

  {'op': 'reminders.lists'} | {'op': 'reminders.read', 'id'}
  {'op': 'reminders.list', 'list'} and, to narrow it, any of
        'show' ('open', 'completed', 'all'; open when it is not said), 'query' (words of the title), 'when' ('none', 'date', 'time'),
        'from' and 'to' (YYYY-MM-DD, both included, by the date each reminder itself says)
  {'op': 'reminders.create', 'list', 'title', 'due', 'zone'}
  {'op': 'reminders.edit', 'list', 'id', 'rev', 'title'} | {'op': 'reminders.reschedule', 'list', 'id', 'rev', 'due', 'zone'}
  {'op': 'reminders.complete' or 'reminders.reopen', 'list', 'id', 'rev'}

A due date is one of three things, and a job always says which:
  none    due None, zone None                                   only for a new reminder: no job takes a due date away
  date    due '2027-01-11', zone None                           that day, wherever the owner is
  time    due '2027-01-11T09:00:00-05:00', zone 'America/New_York'    to the minute; the offset must be the zone's own at that moment
A time the clocks skip does not exist. Of an hour that comes twice only the first can be asked for: Reminders keeps the clock time and the
zone, not the offset, so the second would come back as the first. Both are 'invalid', and nothing is guessed. A reminder made elsewhere may
have a clock time without a zone; it is shown as 'floating' and never given one.

Nothing here deletes, moves or changes a repeating reminder ('unsafe'), or anything in a shared list. There is no other way to reach
Reminders than the port: not PROCURATOR's own tasks, not a calendar, not CalDAV.
"""
import datetime as dt
import re
from zoneinfo import ZoneInfo

from .rules import fold, one, rows_of, title_ok, word, write

READS = {'reminders.lists': (), 'reminders.list': ('list',), 'reminders.read': ('id',)}
FILTERS = ('show', 'query', 'when', 'from', 'to')
WRITES = {'reminders.create': ('list', 'title', 'due', 'zone'), 'reminders.edit': ('list', 'id', 'rev', 'title'),
          'reminders.reschedule': ('list', 'id', 'rev', 'due', 'zone'), 'reminders.complete': ('list', 'id', 'rev'),
          'reminders.reopen': ('list', 'id', 'rev')}
MAX_TITLE = 200
MAX_HITS = 50
DAY = re.compile(r'20[0-9]{2}-[0-9]{2}-[0-9]{2}', re.A)
TIME = re.compile(r'(20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}):00([+-])([0-9]{2}):([0-9]{2})', re.A)
ZONE = re.compile(r'(?:UTC|[A-Z][A-Za-z_]{1,31}(?:/[A-Za-z][A-Za-z0-9_+-]{0,31}){1,2})', re.A)
SHOWN = ('id', 'rev', 'list', 'title', 'due', 'zone', 'completed', 'recurring', 'alarms')

HANDOFF = {
    'reminders.lists': ('Open Reminders and look at your lists.', 'Abra Recordatorios y mire sus listas.'),
    'reminders.list': ('Open Reminders and look in the list yourself. It cannot be read from here.', 'Abra Recordatorios y mire usted la lista. No se puede leer desde aquí.'),
    'reminders.read': ('Open the reminder yourself in Reminders. It cannot be read from here.', 'Abra usted el recordatorio en Recordatorios. No se puede leer desde aquí.'),
    'reminders.create': ('Open Reminders, choose the list and add the reminder below.', 'Abra Recordatorios, elija la lista y añada el recordatorio de abajo.'),
    'reminders.edit': ('Open the reminder yourself in Reminders and give it the title below.', 'Abra usted el recordatorio en Recordatorios y póngale el título de abajo.'),
    'reminders.reschedule': ('Open the reminder yourself in Reminders and set the date below.', 'Abra usted el recordatorio en Recordatorios y ponga la fecha de abajo.'),
    'reminders.complete': ('Open the reminder yourself in Reminders and mark it as completed.', 'Abra usted el recordatorio en Recordatorios y márquelo como completado.'),
    'reminders.reopen': ('Open the reminder yourself in Reminders, among the completed ones, and take its mark away.',
                         'Abra usted el recordatorio en Recordatorios, entre los completados, y quítele la marca.')}


def day_ok(v):
    try:
        return isinstance(v, str) and bool(DAY.fullmatch(v)) and bool(dt.date.fromisoformat(v))
    except ValueError:
        return False


def due_ok(due, zone):
    """Whether these two together name exactly one day, or exactly one moment that Reminders can keep."""
    if not isinstance(due, str) or zone is None:
        return zone is None and day_ok(due)
    m = TIME.fullmatch(due)
    if not m or not isinstance(zone, str) or not ZONE.fullmatch(zone) or due.endswith('-00:00'):
        return False
    try:
        wall, there = dt.datetime.fromisoformat(m[1]), ZoneInfo(zone)
        said = dt.timedelta(hours=int(m[3]), minutes=int(m[4])) * (1 if m[2] == '+' else -1)
        first = wall.replace(tzinfo=there)                   # fold=0: the first of two, or a time that was skipped
        back = first.astimezone(dt.timezone.utc).astimezone(there)
    except (ValueError, OverflowError, OSError):             # no such day or hour; ZoneInfoNotFoundError is a KeyError
        return False
    except KeyError:
        return False
    return int(m[4]) < 60 and first.utcoffset() == said and back.replace(tzinfo=None, fold=0) == wall and back.fold == 0


def when(due):
    return 'none' if due is None else 'date' if len(due) == 10 else 'time' if TIME.fullmatch(due) else 'floating'


def checked(job):
    """For an operation that exists: 'invalid' when the job is not exactly one of the forms above, else None."""
    op = job['op']
    fields = {'op', *{**READS, **WRITES}[op]}
    if not fields <= set(job) or set(job) - fields - set(FILTERS if op == 'reminders.list' else ()):
        return 'invalid'
    if any(not word(job[k]) for k in ('id', 'rev', 'list') if k in job):
        return 'invalid'
    if 'title' in job and not title_ok(job['title'], MAX_TITLE):
        return 'invalid'
    if 'due' in job and not due_ok(job['due'], job['zone']) and not (op == 'reminders.create' and job['due'] is None and job['zone'] is None):
        return 'invalid'
    if 'query' in job and (not word(job['query'], 100) or not job['query'].strip()):
        return 'invalid'
    if job.get('show', 'open') not in ('open', 'completed', 'all') or job.get('when', 'none') not in ('none', 'date', 'time'):
        return 'invalid'
    if any(k in job and not day_ok(job[k]) for k in ('from', 'to')) or job.get('from', '') > job.get('to', '9'):
        return 'invalid'
    return None


def _ok(scope, r):
    """A reminder the scope covers: the pinned account, a pinned list, and plainly not shared."""
    return (r.get('account') == scope['account'] and r.get('list') in scope['lists'] and r.get('shared') is False and type(r.get('completed')) is bool
            and word(r.get('id')) and word(r.get('rev')) and isinstance(r.get('title'), str) and (r.get('due') is None or isinstance(r['due'], str)))


def wanted(job, r):
    """Whether a reminder is one of those the filters ask for."""
    show, day = job.get('show', 'open'), (r['due'] or '')[:10]
    return ((show == 'all' or r['completed'] is (show == 'completed')) and fold(job.get('query', '').strip()) in fold(r['title'])
            and ('when' not in job or when(r['due']).replace('floating', 'time') == job['when'])
            and ('from' not in job or bool(day) and day >= job['from']) and ('to' not in job or bool(day) and day <= job['to']))


def _shown(r, *more):
    return {**{k: r[k] for k in SHOWN + more if k in r}, 'when': when(r['due'])}


def _read(scope, job, port):
    if job['op'] == 'reminders.lists':
        rows = [r for r in rows_of(port, 'reminders.lists', job) if r.get('account') == scope['account'] and r.get('id') in scope['lists']
                and r.get('shared') is False and isinstance(r.get('name'), str)]
        return {'status': 'ok', 'untrusted': True, 'lists': [{'id': r['id'], 'name': r['name']} for r in rows]}
    if job['op'] == 'reminders.list' and job['list'] not in scope['lists']:
        return {'status': 'denied'}
    rows = rows_of(port, 'reminders.list', job)
    if job['op'] == 'reminders.read':
        r = one(rows, job['id'], lambda r: _ok(scope, r))
        return {'status': 'ok', 'untrusted': True, **_shown(r, 'notes')} if r else {'status': 'denied'}
    hits = [r for r in rows if one(rows, r.get('id'), lambda r: _ok(scope, r)) and r['list'] == job['list'] and wanted(job, r)]
    return {'status': 'ok', 'untrusted': True, 'show': job.get('show', 'open'), 'ids': [r['id'] for r in hits[:MAX_HITS]],
            'truncated': len(hits) > MAX_HITS, 'rows': [_shown(r) for r in hits[:MAX_HITS]]}


def _change(job):
    """What the job makes of a reminder, by field."""
    if job['op'] in ('reminders.complete', 'reminders.reopen'):
        return {'completed': job['op'] == 'reminders.complete'}
    return {k: job[k] for k in ('title', 'due', 'zone') if k in job}


def _before(scope, job, port):
    rows = rows_of(port, 'reminders.list', job)
    if job['op'] == 'reminders.create':
        return rows, None, None
    r = one(rows, job['id'], lambda r: _ok(scope, r))
    if not r or r['list'] != job['list']:
        return None, None, 'denied'
    if r['rev'] != job['rev']:
        return None, None, 'stale'
    if r.get('recurring', False) is not False:               # completing one makes the next; a date belongs to the whole series
        return None, None, 'unsafe'
    if all(r[k] == v for k, v in _change(job).items() if k in r):
        return None, None, 'unchanged'                       # it already is so: nothing to decide and nothing to write
    return rows, r, None


def _landed(scope, job, rows, was, ref):
    now = one(rows, ref, lambda r: _ok(scope, r))
    if not now or now['list'] != job['list']:
        return None
    if was is None:
        want = {**_change(job), 'completed': False, 'recurring': False}
        return now if all(now[k] == v for k, v in want.items() if k in now) else None
    want = {**was, **{k: v for k, v in _change(job).items() if k in was}, 'rev': now['rev']}     # everything else as it was, alarms included
    return now if now == want and now['rev'] != was['rev'] else None


def run(scope, job, port, redeem):
    if job['op'] in READS:
        return _read(scope, job, port)
    if job['list'] not in scope['lists']:
        return {'status': 'denied'}
    return write(job, port, redeem, 'reminders.list', lambda: _before(scope, job, port), lambda rows, was, ref: _landed(scope, job, rows, was, ref))
