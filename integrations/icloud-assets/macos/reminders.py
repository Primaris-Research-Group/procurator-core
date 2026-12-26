#!/usr/bin/env python3
"""PROCURATOR iCloud assets, Mac companion for iCloud Reminders: only the lists the owner picked at this Mac, for one PROCURATOR server.

  python3 reminders.py pair --mac NAME --model MODEL [--write]   choose the lists; prints the code to compare
  python3 reminders.py status | disable | enable | revoke
  python3 reminders.py diagnose                             made-up reminders only; Reminders and EventKit are not used
  python3 reminders.py serve                                started by the browser worker over a private pipe, never by hand

It has an install folder, a pairing, a switch and a macOS permission of its own, apart from Apple Notes. EventKit is spoken to by one small
app built on this Mac (Reminders.swift). macOS gives the permission to that app, so Python never gets it. For every request the app is
started by /usr/bin/open with the paths of two private files, the request and the answer; both are deleted at once.

The way of pairing, the references, the frames and the pipe are those of companion.py; this file runs its own copy of it.
"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))


def shared():
    sys.dont_write_bytecode = True                     # nothing is left beside the installed files
    spec = importlib.util.spec_from_file_location('procurator_companion_for_reminders', os.path.join(HERE, 'companion.py'))
    c = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(c)
    return c


c = shared()
APP = os.path.join(HERE, 'PROCURATOR Reminders.app')
OPEN = ['/usr/bin/open', '-W', '-n', '-g', '-j', APP, '--args']
CAPABILITY = 'icloud-reminders.v1'
OPS = {'reminders.hello': (), 'reminders.lists': ('bind',), 'reminders.find': ('bind', 'list', 'show', 'query', 'when', 'from', 'to'),
       'reminders.item': ('bind', 'item'), 'reminders.same': ('bind', 'list', 'title'), 'reminders.create': ('bind', 'list', 'title', 'due', 'zone'),
       'reminders.edit': ('bind', 'list', 'item', 'rev', 'title'), 'reminders.reschedule': ('bind', 'list', 'item', 'rev', 'due', 'zone'),
       'reminders.complete': ('bind', 'list', 'item', 'rev'), 'reminders.reopen': ('bind', 'list', 'item', 'rev')}
c.HOME = os.path.expanduser('~/Library/Application Support/PROCURATOR/icloud-reminders')
c.CAPABILITY, c.HELLO, c.OPS = CAPABILITY, 'reminders.hello', OPS
c.ACCOUNT, c.PLACES, c.SCOPE = 'source', 'lists', 'reminders'
Refusal, keyed, say, stop = c.Refusal, c.keyed, c.say, c.stop

CHANGES = ('create', 'edit', 'reschedule', 'complete', 'reopen')
ASK_S = 40                        # below the worker's own wait
START_S = 15                      # the app does not start a write later than this: nobody would hear how it ended
MAX_ROWS, MAX_TITLE, MAX_SHOWN = 50, 200, 1000
MAX_ANSWER = 64 * 1024 * 1024
DAY = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', re.A)
TIME = re.compile(r'([0-9]{4}-[0-9]{2}-[0-9]{2})T([0-9]{2}:[0-9]{2}:00)([+-])([0-9]{2}):([0-5][0-9])', re.A)


# ---------------------------------------------------------------- EventKit, through the one app

def ask(cmd, wait=ASK_S, **values):
    """One command to the app. After a write was handed over, anything but a clean answer is 'unknown'."""
    lost = 'unknown' if cmd in CHANGES else 'failed'
    folder = tempfile.mkdtemp(prefix='procurator-reminders-')          # this user's alone
    try:
        request, answer = os.path.join(folder, 'request.json'), os.path.join(folder, 'answer.json')
        with os.fdopen(os.open(request, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as f:
            f.write(c.canonical({'cmd': cmd, 'before': int(time.time()) + START_S, **values}))
        subprocess.run([*OPEN, request, answer], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=wait,
                       cwd='/', env={'HOME': os.path.expanduser('~'), 'PATH': '/usr/bin:/bin', 'LANG': 'en_US.UTF-8'})
        with open(answer, 'rb') as f:
            a = json.loads(f.read(MAX_ANSWER).decode())
    except subprocess.TimeoutExpired:
        raise Refusal('unknown' if lost == 'unknown' else 'timeout') from None
    except (OSError, ValueError, RecursionError):
        raise Refusal(lost) from None
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    if not isinstance(a, dict) or a.get('ok') is not True:
        word = a.get('error') if isinstance(a, dict) else None
        raise Refusal(word if word in c.WORDS else lost)
    return a.get('out')


# ---------------------------------------------------------------- due dates

def due_parts(due, zone):
    """What the app is told: None, a day, or a day, a clock time, a zone and the offset. The app itself then checks these against each other
    with this Mac's own time zones, and refuses a time that is skipped and the second of two."""
    if not due and not zone:
        return None
    if DAY.fullmatch(due) and not zone:
        return {'day': due, 'time': None, 'zone': None, 'offset': None}
    m = TIME.fullmatch(due)
    if not m or not zone:
        raise Refusal('denied')
    return {'day': m[1], 'time': m[2], 'zone': zone, 'offset': (int(m[4]) * 3600 + int(m[5]) * 60) * (1 if m[3] == '+' else -1)}


def due_text(d):
    """(due, zone) as Core says them. No offset: a clock time without a zone, or one that its zone skips."""
    if d is None:
        return None, None
    if d['time'] is None:
        return d['day'], None
    text = d['day'] + 'T' + d['time']
    if d['zone'] is None or d['offset'] is None or d['offset'] % 60:
        return text, d['zone']
    return text + '%s%02d:%02d' % ('-' if d['offset'] < 0 else '+', abs(d['offset']) // 3600, abs(d['offset']) // 60 % 60), d['zone']


def fold(s):
    return ''.join(x for x in unicodedata.normalize('NFKD', s) if not unicodedata.combining(x)).casefold()


# ---------------------------------------------------------------- one request

class Engine(c.Engine):
    def __init__(self, pairing=None, ask_=None, who=None, clock=time.monotonic):
        super().__init__(pairing or c.load, ask_ or ask, who or c.live, clock)

    def _rows(self, p, places):
        """Every reminder of these picked lists. A list that is gone, shared or not plainly private is closed and gives none."""
        got = self.ask('items', source=p['source'], lists=places)
        if any(r['shared'] is not False or r['list'] not in places for r in got['rows']):
            raise Refusal('denied')
        return got['rows'], got['closed']

    def _in(self, p, ref):
        """The rows of one picked list, by its reference."""
        place = self._folder(p, ref)
        rows, closed = self._rows(p, [place])
        if closed:
            raise Refusal('denied')
        return place, rows

    def _pick(self, p, rows, ref):
        hits = [r for r in rows if keyed(p['secret'], 'reminder', r['id']) == ref]
        if len(hits) != 1:
            raise Refusal('denied')
        return hits[0]

    def _show(self, p, raw, notes=False):
        s, (due, zone) = p['secret'], due_text(raw['due'])
        return {'id': keyed(s, 'reminder', raw['id']), 'list': keyed(s, 'folder', raw['list']), 'title': raw['title'], 'notes': raw['notes'] if notes else '',
                'due': due, 'zone': zone, 'completed': raw['completed'], 'recurring': raw['recurring'] is not False, 'alarms': len(raw['alarms']),
                'rev': keyed(s, 'rev', raw), 'shared': raw['shared'] is not False}

    # ---- looking
    def reminders_lists(self, p, f):
        return {'rows': [{'id': keyed(p['secret'], 'folder', x['id']), 'name': x['name'], 'shared': x['shared'] is not False}
                         for x in self.ask('lists', source=p['source'], lists=p['lists'])]}

    def reminders_find(self, p, f):
        show, when, first, last, q = f['show'] or 'open', f['when'], f['from'], f['to'], fold(f['query'].strip())
        if show not in ('open', 'completed', 'all') or when not in ('', 'none', 'date', 'time') or any(d and not DAY.fullmatch(d) for d in (first, last)):
            raise Refusal('denied')
        out, cut = [], False
        for r in self._in(p, f['list'])[1]:
            day, kind = (r['due'] or {}).get('day') or '', 'none' if r['due'] is None else 'date' if r['due']['time'] is None else 'time'
            if (show != 'all' and r['completed'] is not (show == 'completed')) or q not in fold(r['title']) or (when and when != kind) \
                    or ((first or last) and not day) or (first and day < first) or (last and day > last):
                continue
            if len(r['title']) > MAX_SHOWN:
                cut = True
                continue
            out.append((day or '9', (r['due'] or {}).get('time') or '', r['title'], r['id'], r))
        out = [x[-1] for x in sorted(out, key=lambda x: x[:4])]
        return {'rows': [self._show(p, r) for r in out[:MAX_ROWS]], 'hidden': 0, 'truncated': cut or len(out) > MAX_ROWS}

    def reminders_item(self, p, f):
        return {'rows': [self._show(p, self._pick(p, self._rows(p, p['lists'])[0], f['item']), notes=True)]}

    def reminders_same(self, p, f):
        rows = [r for r in self._in(p, f['list'])[1] if r['title'] == f['title']]
        if len(rows) > MAX_ROWS:
            raise Refusal('too_large')
        return {'rows': [self._show(p, r) for r in rows]}

    # ---- writing
    def _may(self, p, f):
        if not p['write']:
            raise Refusal('read_only')
        t = f.get('title')
        if t is not None and (not t or t != t.strip() or '\n' in t or c.CONTROL.search(t) or len(t) > MAX_TITLE):
            raise Refusal('denied')
        return due_parts(f['due'], f['zone']) if 'due' in f else None

    def reminders_create(self, p, f):
        due = self._may(p, f)
        place, rows = self._in(p, f['list'])
        raw = self.ask('create', source=p['source'], list=place, title=f['title'], due=due)
        try:
            ok = (all(r['id'] != raw['id'] for r in rows) and (raw['list'], raw['title'], raw['due'], raw['completed'], raw['recurring'], raw['shared'])
                  == (place, f['title'], due, False, False, False))
        except (KeyError, TypeError):
            ok = False
        if not ok:                                            # it was written, and it is not what was asked for
            raise Refusal('unknown')
        return {'item': keyed(p['secret'], 'reminder', raw['id'])}

    def _change(self, p, f, want, moves=()):
        """want: the field that changes and its new value. Everything else EventKit shows of the reminder has to stay as it was."""
        place, rows = self._in(p, f['list'])
        was = self._pick(p, rows, f['item'])
        if keyed(p['secret'], 'rev', was) != f['rev']:
            raise Refusal('stale')
        if was['recurring'] is not False:
            raise Refusal('unsafe')
        raw = self.ask(f['op'].split('.')[1], source=p['source'], list=place, id=was['id'], seal=was['seal'], **{k: v for k, v in want.items() if k != 'completed'})
        loose = {'modified', 'seal', *moves}
        try:
            ok = set(raw) == set(was) and all(raw[k] == want.get(k, was[k]) for k in raw if k not in loose) and raw['seal'] != was['seal']
        except TypeError:
            ok = False
        if not ok:
            raise Refusal('unknown')
        return {'item': f['item']}

    def reminders_edit(self, p, f):
        self._may(p, f)
        return self._change(p, f, {'title': f['title']})

    def reminders_reschedule(self, p, f):
        due = self._may(p, f)
        if due is None:                                       # taking a date away is not moving it
            raise Refusal('denied')
        return self._change(p, f, {'due': due})

    def reminders_complete(self, p, f):
        self._may(p, f)
        return self._change(p, f, {'completed': True}, ('completed_at',))

    def reminders_reopen(self, p, f):
        self._may(p, f)
        return self._change(p, f, {'completed': False}, ('completed_at',))


# ---------------------------------------------------------------- the owner, at this Mac

def pair(argv, read=lambda: sys.stdin.readline(), ask=ask, now=time.time):
    opts, write, rest = {}, False, list(argv)
    while rest:
        w = rest.pop(0)
        if w == '--write':
            write = True
        elif w in ('--mac', '--model') and rest:
            opts[w[2:]] = rest.pop(0)
        else:
            return stop('Unknown option: ' + w, 'Opción desconocida: ' + w)
    if not re.fullmatch(r'[a-z0-9-]{1,20}', opts.get('mac', '')) or not re.fullmatch(r'[A-Za-z0-9._:/-]{2,64}', opts.get('model', '')):
        return stop('Give this Mac\'s name on your server and the model that may read these reminders: --mac NAME --model MODEL',
                    'Indique el nombre de esta Mac en su servidor y el modelo que puede leer estos recordatorios: --mac NOMBRE --model MODELO')
    say('macOS may now ask whether "PROCURATOR Reminders" can use your reminders. Allow full access if you want to go on.',
        'macOS puede preguntar ahora si "PROCURATOR Reminders" puede usar sus recordatorios. Permita el acceso completo si desea continuar.')
    try:
        got = ask('accounts', wait=180)
    except Refusal as e:
        if str(e) == 'permission':
            return stop('macOS did not allow it. System Settings > Privacy & Security > Reminders.', 'macOS no lo permitió. Ajustes del Sistema > Privacidad y seguridad > Recordatorios.')
        return stop('Reminders did not answer (%s). Open Reminders once and try again.' % e, 'Recordatorios no respondió (%s). Abra Recordatorios una vez e inténtelo de nuevo.' % e)
    if len(got['sources']) != 1:
        return stop('This Mac does not show exactly one iCloud account for Reminders. Nothing changed.', 'Esta Mac no muestra exactamente una cuenta de iCloud para Recordatorios. No cambió nada.')
    if got['sharing'] is not True:
        return stop('This version of macOS does not say whether a list is shared, so no list can be used. Nothing changed.',
                    'Esta versión de macOS no indica si una lista es compartida, así que no se puede usar ninguna. No cambió nada.')
    source = got['sources'][0]
    lists = [x for x in source['lists'] if x['shared'] is False]
    for i, x in enumerate(lists):
        print('   %2d  %s' % (i + 1, x['name']))
    picked = c.choose('  ' + ('Which lists, up to 10? Shared lists are not shown. Numbers:' if not c.ES[0] else '¿Qué listas, hasta 10? Las compartidas no se muestran. Números:'), len(lists), read)
    if not 0 < len(picked) <= c.MAX_FOLDERS:
        return stop('Nothing was chosen. Nothing changed.', 'No se eligió nada. No cambió nada.')
    say('New reminders, new titles and dates, completing and reopening: ' + ('ALLOWED, each one after you approve it.' if write else 'not allowed (pair with --write to allow them).'),
        'Recordatorios nuevos, títulos y fechas nuevas, completar y reabrir: ' + ('PERMITIDO, cada vez después de que usted lo apruebe.' if write else 'no permitido (vincule con --write para permitirlo).'))
    say('Are all of these lists yours alone, shared with nobody? Type PRIVATE to confirm.', '¿Todas estas listas son solo suyas, sin compartir con nadie? Escriba PRIVADO para confirmar.')
    if read().strip() not in ('PRIVATE', 'PRIVADO'):
        return stop('Not confirmed. Nothing changed.', 'Sin confirmar. No cambió nada.')
    old, secret = c.load(), os.urandom(32).hex()
    user, account = c.live(secret, source['id'])
    if not user or not account:
        return stop('macOS did not say which Mac or which iCloud account this is. Nothing changed.', 'macOS no indicó qué Mac o qué cuenta de iCloud es esta. No cambió nada.')
    p = {'secret': secret, 'mac': opts['mac'], 'model': opts['model'], 'user': user, 'account': account, 'source': source['id'],
         'lists': [lists[i]['id'] for i in picked], 'write': write, 'enabled': True, 'epoch': max(old['epoch'] + 1 if old else 1, int(now()) - 1735689600)}
    c.save(p)
    say('Saved on this Mac. Nothing can be read until you accept this Mac on your server. Compare this code there:',
        'Guardado en esta Mac. No se puede leer nada hasta que acepte esta Mac en su servidor. Compare allí este código:')
    print('\n      ' + c.code_of(p) + '\n')
    return 0


# ---------------------------------------------------------------- the synthetic diagnostic

SYNTHETIC = {'secret': 'synthetic', 'mac': 'synthetic', 'model': 'synthetic', 'user': 'a' * 32, 'account': 'b' * 32, 'source': 'S1', 'lists': ['L1'],
             'write': True, 'enabled': True, 'epoch': 1}


def synthetic_engine(ask_=None):
    def nothing(*_a, **_k):
        raise Refusal('failed')
    return Engine(lambda: SYNTHETIC, ask_ or nothing, lambda *_: (SYNTHETIC['user'], SYNTHETIC['account']))


def everything(go, place):
    return go('reminders.find', list=place, show='all', query='', when='', **{'from': '', 'to': ''}).get('rows', [])


def checks(go, place, check):
    """The same steps for made-up reminders (diagnose) and for the owner's disposable list (disposable_list_test.py)."""
    one = lambda ref: (go('reminders.item', item=ref).get('rows') or [{'title': None, 'due': None, 'zone': None, 'completed': None, 'rev': '0' * 32}])[0]
    made = {}
    for name, due, zone in (('no date', '', ''), ('a day', '2027-01-11', ''), ('a time', '2027-01-11T09:00:00-05:00', 'America/New_York'),
                            ('the first of two', '2027-11-07T01:30:00-04:00', 'America/New_York')):
        r = go('reminders.create', list=place, title='Test ' + name, due=due, zone=zone)
        ok = r.get('ok') is True
        if ok:
            made[name], now = r['item'], one(r['item'])
            ok = (now['title'], now['due'] or '', now['zone'] or '', now['completed']) == ('Test ' + name, due, zone, False)
        check('a new reminder with ' + name, ok)
    before = len(everything(go, place))
    for name, due in (('a time the clocks skip', '2027-03-14T02:30:00-05:00'), ('the second of two', '2027-11-07T01:30:00-05:00'), ('a wrong offset', '2027-01-11T09:00:00-04:00')):
        r = go('reminders.create', list=place, title='Test refused', due=due, zone='America/New_York')
        check(name + ' is refused', r.get('error') == 'denied')
    check('and nothing was added', before == len(made) == len(everything(go, place)))
    if 'a time' not in made:
        return
    ref = made['a time']
    for op, more, want in (('edit', {'title': 'Test new title'}, {'title': 'Test new title'}),
                           ('reschedule', {'due': '2027-07-12T09:00:00-04:00', 'zone': 'America/New_York'}, {'due': '2027-07-12T09:00:00-04:00'}),
                           ('reschedule', {'due': '2027-07-13', 'zone': ''}, {'due': '2027-07-13', 'zone': None}), ('complete', {}, {'completed': True}), ('reopen', {}, {'completed': False})):
        was = one(ref)
        r = go('reminders.' + op, list=place, item=ref, rev=was['rev'], **more)
        now = one(ref)
        check(op + ' changes that and nothing else', r.get('ok') is True and {**was, **want, 'rev': now['rev']} == now and now['rev'] != was['rev'])
        check(op + ' again with the old revision is refused', go('reminders.' + op, list=place, item=ref, rev=was['rev'], **more).get('error') == 'stale')


def caller(engine, pairing):
    return lambda op, **k: engine.handle({'v': 1, 'id': '0' * 16, 'op': op, 'bind': c.bind_of(pairing), **k})


def diagnose():
    """The engine against made-up reminders in a file (reminders_fixture.py) in place of the app. Reminders is not touched."""
    say('Made-up reminders only: none of yours is read.', 'Solo recordatorios de prueba: no se lee ninguno suyo.')
    failures, here, real, folder = [], globals(), OPEN, tempfile.mkdtemp(prefix='procurator-reminders-check-')

    def check(what, ok):
        print(('  PASS  ' if ok else '  FAIL  ') + what)
        if not ok:
            failures.append(what)
    try:
        world = os.path.join(folder, 'world.json')
        with open(world, 'w') as f:
            json.dump({'sources': [{'id': 'S1', 'title': 'iCloud', 'type': 'caldav', 'lists': [{'id': 'L1', 'name': 'Made up', 'items': []}]}]}, f)
        here['OPEN'] = [sys.executable, '-I', '-B', os.path.join(HERE, 'reminders_fixture.py'), world]
        checks(caller(synthetic_engine(ask), SYNTHETIC), c.scope_of(SYNTHETIC)['reminders'][0], check)
        check('the pairing code is the one the server computes', c.code_of(SYNTHETIC) == '3D05-5F2B-1953-4E02')            # the same value as in Core's tests
    finally:
        here['OPEN'] = real
        shutil.rmtree(folder, ignore_errors=True)
    return say('Some checks failed.', 'Algunas comprobaciones fallaron.', 1) if failures else say('All good.', 'Todo bien.')


def main(argv):
    c.ES[0] = argv[:1] not in (['serve'], ['serve-synthetic']) and c.spanish()
    word, alone = argv[0] if argv else '', len(argv) == 1
    if word == 'diagnose' and alone:
        return diagnose()
    if word == 'serve-synthetic' and alone:
        synthetic_engine().serve(sys.stdin.buffer, sys.stdout.buffer)
        return 0
    if os.geteuid() == 0:
        return stop('Run it as your normal Mac user, not with sudo.', 'Ejecútelo con su usuario normal de la Mac, no con sudo.')
    if word == 'serve' and alone:
        Engine().serve(sys.stdin.buffer, sys.stdout.buffer)
        return 0
    if word == 'pair':
        return pair(argv[1:])
    known = {'status': c.status, 'enable': lambda: c.switch(True), 'disable': lambda: c.switch(False), 'revoke': c.revoke}
    if word in known and alone:
        return known[word]()
    print('usage: reminders.py pair --mac NAME --model MODEL [--write] | status | disable | enable | revoke | diagnose')
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
