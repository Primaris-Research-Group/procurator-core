"""The owner's decision on one import or one Apple write, and the one way it is carried out.

  propose_write(machine, job)          a notes.* or reminders.* write: looked at first, then shown to the owner in full
  propose_import(stage, collection)    a staged file into the Library: the same
  call(action, args, privileged)       the owner's three answers below, for the broker to pass on. privileged is its word for: this came in on
                                       approval.sock. Without it nothing happens, whatever the line says
  approve(request, code)               the owner's own line
  cancel(request)                      the owner's no; also owner only
  check(request, said)                 after an end nobody saw: read again, or the owner says what they see; also owner only

This is not a second way to approve: it stands on the same owner socket, the same review in the owner's chat and the same approval_hash as
every other approval. ../icloud_connector.py routes to it, and for_broker() is how it is put together there. The proposing side gets an id back and never
the code, so a model can ask and cannot answer.

What the decision covers is one JSON value (the intent): the owner, the computer and its enrolled user, the account, the grant's epoch, the
model, the operation, the exact item and revision, the place, the whole content, the time and the expiry; for an import the size, the hash,
the collection and what is kept. Its SHA-256 is stored when it is shown. once.py runs it at most once. In the last moment before the effect
the pin, the expiry and the revision are looked at again (_stands, rules.write, WindowsSource.still).

The content waits in memory only, so a restart ends every open review: nothing was done, and it has to be asked again. On disk (mode 600,
90 days) are ids, hashes, opaque references and states; no text, no name, no collection. Nothing here writes to a log.
"""
import json
import re
import secrets
import sqlite3
import threading
import time
import unicodedata
from pathlib import Path

import approval_hash
import i18n

from . import companion, once, reminders
from .companion import appended, checked
from .imports import RETENTION, import_preview, import_staged
from .mac import MacCompanion, MacReminders
from .once import digest
from .staging import Staging
from .windows import JOB, WindowsSource

TTL = 600
MAX_WAITING = 5
SETTLE_S = 180                       # longer than a job can still be on its way to a computer, or under way there
KEEP_S = 90 * 86400
PART = 3000                          # UTF-16 units of one Telegram message's content
WRITES = {**companion.WRITES, **reminders.WRITES}
PAYLOAD = ('title', 'text', 'due', 'zone')
SAID = {'done': 'owner_done', 'not_done': 'owner_not_done'}

OPS = {'notes.create': ('New Apple note', 'Nota nueva de Apple'), 'notes.append': ('Add to an Apple note', 'Añadir a una nota de Apple'),
       'reminders.create': ('New iCloud reminder', 'Recordatorio nuevo de iCloud'), 'reminders.edit': ('Rename an iCloud reminder', 'Cambiar el título de un recordatorio de iCloud'),
       'reminders.reschedule': ('Change the date of an iCloud reminder', 'Cambiar la fecha de un recordatorio de iCloud'),
       'reminders.complete': ('Complete an iCloud reminder', 'Completar un recordatorio de iCloud'),
       'reminders.reopen': ('Reopen an iCloud reminder', 'Reabrir un recordatorio de iCloud'),
       'library.import': ('Import an iCloud file into the Library', 'Importar un archivo de iCloud a la Biblioteca')}
LABELS = {'computer': ('Computer', 'Computadora'), 'place': ('Folder or list', 'Carpeta o lista'), 'item': ('Item now', 'Elemento actual'), 'title': ('Title', 'Título'),
          'text': ('Text', 'Texto'), 'due': ('Due', 'Fecha'), 'zone': ('Time zone', 'Zona horaria'), 'name': ('File', 'Archivo'), 'size': ('Bytes', 'Bytes'),
          'sha256': ('SHA-256', 'SHA-256'), 'collection': ('Collection', 'Colección'), 'model': ('Only for the model', 'Solo para el modelo')}
KEPT = ('For your own chat only: not in packets, not pinned, no Drive copy, no automatic description.\n' + RETENTION,
        'Solo para su propio chat: no se usa en paquetes, no se fija, no se copia a Drive ni se describe automáticamente.\nSu Biblioteca de PROCURATOR guarda esta copia. '
        'No cambia cuando el archivo cambia en iCloud y se queda después de desconectar iCloud, hasta que usted la borre en la Biblioteca.')
REPLACES = ('This replaces the earlier review {id}, which can no longer be approved.', 'Esta revisión sustituye a la anterior, {id}, que ya no se puede aprobar.')
FOOT = ('This runs once. Approve within {m} minutes by sending this ENTIRE line:\n/icloudapprove {id} {code}\nCancel: /icloudcancel {id}',
        'Se ejecuta una sola vez. Para aprobarlo, envíe esta línea COMPLETA en los próximos {m} minutos:\n/icloudapprove {id} {code}\nCancelar: /icloudcancel {id}')

SAY = {
    'sync_pending': ('Done and read back on your Mac. Whether iCloud has synced it is not known.', 'Hecho y comprobado en su Mac. No se sabe si iCloud ya lo sincronizó.'),
    'kept': ('The file is in your Library.', 'El archivo está en su Biblioteca.'),
    'not_applied': ('Nothing was changed. To try again, ask for a new review.', 'No se cambió nada. Para intentarlo de nuevo, pida otra revisión.'),
    'unknown': ('It is not known whether this happened, and it will not be repeated. Look for yourself, then send /icloudcheck {id}, or add done or not_done to say what you see.',
                'No se sabe si esto llegó a hacerse, y no se repetirá. Compruébelo usted y envíe /icloudcheck {id}, o añada done (hecho) o not_done (no hecho) para decir lo que ve.'),
    'held': ('Nothing was done: an earlier action on the same item or place has no known end. Settle that one first with /icloudcheck {id}.',
             'No se hizo nada: no se sabe cómo terminó una acción anterior sobre el mismo elemento o lugar. Resuélvala antes con /icloudcheck {id}.'),
    'next': ('Nothing was done yet: an earlier action on the same item or place is still running or has no known end. See /icloudcheck {id}. This review still waits: once that one is settled, send its line again before it expires.',
             'Todavía no se hizo nada: una acción anterior sobre el mismo elemento o lugar sigue en marcha o no se sabe cómo terminó. Vea /icloudcheck {id}. Esta revisión sigue esperando: cuando aquella quede resuelta, envíe otra vez su línea antes de que venza.'),
    'busy': ('This is being carried out right now.', 'Esto se está ejecutando ahora mismo.'),
    'waiting': ('This is waiting for your approval.', 'Esto espera su aprobación.'),
    'declined': ('Cancelled. Nothing was done.', 'Cancelado. No se hizo nada.'),
    'superseded': ('A newer review replaced this one. Nothing was done.', 'Una revisión más reciente sustituyó a esta. No se hizo nada.'),
    'expired': ('This review is no longer valid. Nothing was done; ask for a new one.', 'Esta revisión ya no es válida. No se hizo nada; pida otra.'),
    'denied': ('This line does not match a review. Nothing was done.', 'Esta línea no corresponde a ninguna revisión. No se hizo nada.'),
    'failed': ('The approval journal could not be read or written. Nothing new was started.', 'No se pudo leer o escribir el registro de aprobaciones. No se inició nada nuevo.'),
    'owner_done': ('Noted: you said it was done. PROCURATOR did not verify it.', 'Anotado: usted dijo que se hizo. PROCURATOR no lo comprobó.'),
    'owner_not_done': ('Noted: you said it was not done. PROCURATOR did not verify it.', 'Anotado: usted dijo que no se hizo. PROCURATOR no lo comprobó.')}


# Letters, marks and symbols by their category that draw nothing: fillers, the blank Braille cell, variation selectors (all but the emoji one).
BLANK = re.compile('[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2800\u3164\ufe00-\ufe0e\uffa0\U000e0100-\U000e01ef]')


def shown(v):
    """Exactly as it is, except that what the owner could not see is spelled out. Joiners stay: emoji and some scripts need them."""
    return ''.join('⟨U+%04X⟩' % ord(c) if BLANK.match(c) or c not in '\n\u200c\u200d' and unicodedata.category(c) in ('Cc', 'Cf', 'Cn', 'Co', 'Cs', 'Zl', 'Zp') else c for c in str(v))


def _units(s):
    return len(s.encode('utf-16-le', 'surrogatepass')) // 2


def _quoted(v):
    """Every line of what others wrote starts with a bar, so it can pass neither for a line of the review nor for a command to copy."""
    out = []
    for line in shown(v).split('\n'):
        while _units(line) > 1000:
            out.append(line[:500]); line = line[500:]
        out.append(line)
    return ['│ ' + x for x in out]


def _parts(lines):
    out = [[]]
    for line in lines:
        if out[-1] and _units('\n'.join([*out[-1], line])) > PART:
            out.append([])
        out[-1].append(line)
    return ['\n'.join(p) for p in out]


def _proof(request, v):
    """What was asked for, as a hash that is of no use for another request."""
    return digest([request, v])


class Approvals:
    """state: the broker's state folder. windows, notes, reminders: the three sources. say(text): the owner's own chat, and it raises when a
    message did not get there. owner: () -> who the owner is now. allowed(op): whether the owner has this part switched on now; asked again in
    the last moment. Made once per process, before any of the sources is used."""

    def __init__(self, state, lib, staging, windows, notes, reminders, say, owner, now=time.time, lang=i18n.language, allowed=lambda op: True):
        self.lib, self.staging, self.windows, self.macs = lib, staging, windows, {'notes': notes, 'reminders': reminders}
        self.say, self.owner, self.now, self.lang, self.allowed = say, owner, now, lang, allowed
        self.db = Path(state) / 'icloud-assets' / 'approvals.sqlite3'
        self.db.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.lock, self.live, self.born = threading.Lock(), {}, now()      # live: request -> (intent, stage or None)
        for lanes in {id(s.lanes): s.lanes for s in (windows, notes, reminders) if s}.values():
            lanes.withdraw_jobs(JOB)                         # a write the process before left in a computer's queue must not run hours later
        with self._journal() as db:
            db.execute("UPDATE reviews SET decision='expired' WHERE decision IN ('sending','waiting')")     # their content went with the process before
            old = self.now() - KEEP_S
            db.execute("DELETE FROM operations WHERE started<? AND state NOT IN ('started','unknown')", (old,))
            db.execute('DELETE FROM reviews WHERE created<? AND request NOT IN (SELECT request FROM operations)', (old,))

    def _journal(self):
        return _Reviews(self.db)

    def _mac(self, op):
        return self.macs[op.split('.')[0]]

    # ---------------------------------------------------------------- asking
    def propose_write(self, machine, job):
        """{'status': 'waiting', 'id', ...} once the whole review is in the owner's chat; else why there is nothing to decide."""
        why = checked(job)
        if why or job['op'] not in WRITES:
            return {'status': why or 'denied'}
        job, mac, asked = json.loads(json.dumps(job)), self._mac(job['op']), []
        pin = mac.pinned(machine)

        def not_yet(action):
            asked.append(action)
            return False
        r = mac.run(machine, job, not_yet)                   # everything up to the decision: scope, revision, whether it can be done at all
        if not asked or not pin:
            return r
        place = job.get('folder') or job['list']
        seen, text, why = self._see(mac, machine, job, place)
        if why:
            return {'status': why}
        b = pin['bind']
        intent = {**self._base(machine, b, TTL), 'op': job['op'], 'folder': place, 'id': job.get('id', ''), 'rev': job.get('rev', ''),
                  'payload': {k: job[k] for k in PAYLOAD if k in job}}
        after = [_proof(intent['request'], t) for t in appended(text, job['text'])] if job['op'] == 'notes.append' else None
        return self._offer(intent, None, [('computer', machine), *seen, *((k, v) for k, v in intent['payload'].items() if v is not None)], after)

    def _see(self, mac, machine, job, place):
        """(the names of the place and of the item, for the owner's eyes: a reference says nothing to a person; the item's text now; why not)."""
        fam = job['op'].split('.')[0]
        word = {'notes': 'folders', 'reminders': 'lists'}[fam]
        r = mac.run(machine, {'op': '%s.%s' % (fam, word)}, None)
        name = next((x['name'] for x in r.get(word, ()) if x['id'] == place), None)
        if name is None:
            return None, '', r['status'] if r['status'] != 'ok' else 'denied'
        if 'id' not in job:
            return [('place', name)], '', None
        r = mac.run(machine, {'op': fam + '.read', 'id': job['id']}, None)
        if r['status'] != 'ok' or r['rev'] != job['rev']:
            return None, '', r['status'] if r['status'] != 'ok' else 'stale'
        return [('place', name), ('item', '\n'.join(x for x in (r['title'], r.get('due'), r.get('zone')) if x))], r.get('text') or '', None

    def propose_import(self, stage, collection):
        p = import_preview(self.lib, self.staging, stage, collection)
        if p['status'] != 'ready':
            return p
        if p['already']:
            return {'status': 'already', 'item': p['already']}
        got = self.staging.get(stage)
        if not got:
            return {'status': 'expired'}
        meta, a = got[0], p['action']
        pin = self.windows.pinned(meta['machine'])
        if not pin or pin['bind'] != meta['bind']:
            return {'status': 'mismatch' if pin else 'unpaired'}
        intent = {**self._base(meta['machine'], pin['bind'], min(TTL, p['expires_in'])), 'op': 'library.import', 'folder': 'library', 'id': a['source_id'], 'rev': a['revision'],
                  'payload': {**{k: a[k] for k in ('name', 'size', 'sha256', 'collection')}, 'kind': meta['kind'], 'retention': RETENTION}}
        return self._offer(intent, stage, [('computer', meta['machine']), *((k, a[k]) for k in ('name', 'size', 'sha256', 'collection', 'model'))])

    def _base(self, machine, bind, ttl):
        at = int(self.now())
        return {'request': secrets.token_hex(12), 'owner': str(self.owner() or ''), 'machine': machine, 'user': bind['user'], 'account': bind['account'],
                'epoch': bind['epoch'], 'model': bind['model'], 'at': at, 'expires': at + ttl}

    def _holder(self, a):
        """The request whose unknown end stands in the way of this one, or None: on the same target, or, for a write on a Mac that was paired
        again since, any such write there. A new pairing gives every note and reminder a new reference, so it cannot be told which one it was."""
        stuck = once.holder(self.db, a)
        if stuck or a['op'] not in WRITES:
            return stuck
        with self._journal() as db:
            for r in db.execute("SELECT r.request, r.facts FROM reviews r JOIN operations o ON o.request=r.request WHERE o.state IN ('started','unknown')").fetchall():
                f = json.loads(r['facts'])
                if f['op'].split('.')[0] == a['op'].split('.')[0] and f['machine'] == a['machine'] and f['epoch'] != a['epoch']:
                    return r['request']
        return None

    def _offer(self, a, stage, fields, after=None):
        request, sha = a['request'], digest(a)
        same = lambda x: {k: v for k, v in x.items() if k not in ('request', 'at', 'expires')}
        if not a['owner']:
            return {'status': 'denied'}
        replaced = {}
        with self.lock:
            for r in [r for r, (x, _) in self.live.items() if self.now() >= x['expires']]:
                self._drop(r, 'expired')
            stuck = self._holder(a)
            if stuck:                                        # a fresh id does not get around it
                return self._answer(stuck, 'held')
            for r, (x, _) in list(self.live.items()):
                if same(x) == same(a):
                    return {'status': 'waiting', 'id': r, 'already_sent': True, 'expires_in': int(x['expires'] - self.now())}
                if a['id'] and once.hold(x) == once.hold(a):     # one open review for one existing item: the newest. New ones have no id and wait side by side
                    self._drop(r, 'superseded', self.live[r][1] != stage)
                    replaced = {'replaced': r}
            if len(self.live) >= MAX_WAITING:
                return {'status': 'busy'}
            with self._journal() as db:
                db.execute("INSERT INTO reviews VALUES(?,?,?,?,'sending')", (request, sha, json.dumps({**self._facts(a), **({'after': after} if after else {})}), self.now()))
            self.live[request] = (a, stage)
        try:
            for text in self._review(a, sha, fields, replaced.get('replaced')):
                self.say(text)
        except Exception:                                    # half a review is none; the reason may name the chat or its token
            with self.lock:
                self._drop(request, 'expired', False)
            return {'status': 'not_sent', **replaced}
        with self._journal() as db:
            db.execute("UPDATE reviews SET decision='waiting' WHERE request=? AND decision='sending'", (request,))
        return {'status': 'waiting', 'id': request, 'expires_in': a['expires'] - a['at'], 'done': False, **replaced}

    def _drop(self, request, why, unstage=True):
        """The review is over without a yes. Call with the lock held."""
        a, stage = self.live.pop(request, (None, None))
        with self._journal() as db:
            db.execute("UPDATE reviews SET decision=? WHERE request=? AND decision IN ('sending','waiting')", (why, request))
        if stage and unstage:
            self.staging.discard(stage)

    @staticmethod
    def _facts(a):
        """What check() needs later: references and hashes."""
        p, op = a['payload'], a['op']
        f = {'op': op, 'machine': a['machine'], 'id': a['id'], 'rev': a['rev'], 'epoch': a['epoch']}
        if op == 'library.import':
            return {**f, 'sha256': p['sha256'], 'proof': _proof(a['request'], [p['collection'], a['model']])}
        want = {'completed': op == 'reminders.complete'} if op in ('reminders.complete', 'reminders.reopen') else p
        return {**f, 'proof': _proof(a['request'], want), 'keys': sorted(want)}

    def _review(self, a, sha, fields, replaced=None):
        i = 1 if self.lang() == 'es' else 0
        lines = [('ICLOUD REVIEW — ', 'REVISIÓN DE ICLOUD — ')[i] + a['request'], OPS[a['op']][i], '']
        for k, v in fields:
            lines += [LABELS[k][i] + ':', *_quoted(v)]
        if a['op'] == 'library.import':
            lines += ['', KEPT[i]]
        if replaced:
            lines += ['', REPLACES[i].format(id=replaced)]
        foot = FOOT[i].format(m=max(1, (a['expires'] - a['at']) // 60), id=a['request'], code=sha[:16])
        parts = _parts(lines)
        if len(parts) > 1:
            n = len(parts) + 1
            parts = ['%d/%d\n%s' % (k + 1, n, p) for k, p in enumerate(parts)] + [
                '%d/%d\n%s' % (n, n, ('Read all %d messages of this review first.', 'Lea antes los %d mensajes de esta revisión.')[i] % n)]
        parts[-1] += '\n\n' + foot
        return ['\n'.join(i18n.keep(x, self.lang()) for x in p.split('\n')) for p in parts]       # line by line: no translator, no model, gets any of it

    # ---------------------------------------------------------------- the owner's answer
    def _row(self, request):
        if not isinstance(request, str) or not once.REQUEST.fullmatch(request):
            return None
        with self._journal() as db:
            return db.execute('SELECT * FROM reviews WHERE request=?', (request,)).fetchone()

    def _answer(self, request, state, **more):
        en, es = SAY[state]
        return {'id': request, 'status': state, 'local_verified': state in ('sync_pending', 'kept'),
                **({'icloud': 'sync_pending'} if state == 'sync_pending' else {}), **more, 'say': {'en': en.format(id=request), 'es': es.format(id=request)}}

    def call(self, action, args, privileged):
        if privileged is not True:
            raise ValueError('Only the owner decides on an iCloud review (/icloudapprove ID CODE).')
        if action not in ('icloud_approve', 'icloud_cancel', 'icloud_check'):
            raise ValueError('Unknown iCloud action.')
        args = args if isinstance(args, dict) else {}
        try:
            if action == 'icloud_approve':
                return self.approve(args.get('id'), args.get('hash'))
            return self.cancel(args.get('id')) if action == 'icloud_cancel' else self.check(args.get('id'), args.get('said'))
        except (OSError, sqlite3.Error):                     # before anything was started: apply_once answers for what comes after
            return self._answer('', 'failed')

    def approve(self, request, code):
        row = self._row(request)
        if not row or not approval_hash.matches(code, row['digest']):
            return self._answer('', 'denied')
        with self.lock:
            ran = once.look(self.db, request)
            if ran:
                return self._answer(request, ran[0], replayed=True)
            a, stage = self.live.get(request, (None, None))
            word = self._row(request)['decision']
            if word != 'waiting':
                return self._answer(request, {'approved': 'busy' if a else 'expired', 'sending': 'waiting'}.get(word, word))
            if not a or self.now() >= a['expires']:
                self._drop(request, 'expired')
                return self._answer(request, 'expired')
            if not approval_hash.bound(code, row['digest'], digest(a)):
                return self._answer('', 'denied')
            stuck = self._holder(a)
            if stuck:                                        # of several new ones for one place, one that ran may have no known end: this line is not spent on that
                return self._answer(stuck, 'next', status='held')
            with self._journal() as db:                      # the decision itself, spent here: no second line can use it
                db.execute("UPDATE reviews SET decision='approved' WHERE request=? AND decision='waiting'", (request,))
        try:
            more = {}
            state = once.apply_once(self.db, a, self.now(), self._decided, lambda x: self._effect(x, stage, more))
            if state == 'held':
                return self._answer(once.holder(self.db, a) or request, 'held')
            if state == 'denied':                            # it stood a moment ago, so the time ran out in between
                state = 'expired'
            return self._answer(request, state, **(more if state in ('sync_pending', 'kept', 'not_applied') else {}))
        finally:
            with self.lock:
                self.live.pop(request, None)
            if stage:
                self.staging.discard(stage)

    def cancel(self, request):
        row = self._row(request)
        if not row:
            return self._answer('', 'denied')
        with self.lock:
            ran, word = once.look(self.db, request), self._row(request)['decision']
            if ran:
                return self._answer(request, ran[0], replayed=True)      # too late, and this is how it went
            if word in ('sending', 'waiting'):
                self._drop(request, 'declined')
                word = 'declined'
            return self._answer(request, ('busy' if request in self.live else 'expired') if word == 'approved' else word)

    def _decided(self, request, sha):
        row = self._row(request)
        return bool(row) and row['decision'] == 'approved' and row['digest'] == sha

    def _stands(self, a):
        """In the last moment: still in time, still this owner, still switched on, and the grant is still the one that was shown."""
        source = self.windows if a['op'] == 'library.import' else self._mac(a['op'])
        pin = source.pinned(a['machine'])
        return (self.now() < a['expires'] and self.allowed(a['op']) is True and str(self.owner() or '') == a['owner'] and bool(pin)
                and all(pin['bind'][k] == a[k] for k in ('user', 'account', 'epoch', 'model')) and self._decided(a['request'], digest(a)))

    def _effect(self, a, stage, more):
        """Once a review is approved and reserved. The adapters ask for the decision (redeem) after their own checks, once, and get a yes
        for exactly this action only."""
        spent = []

        def redeem(want, still=lambda: True):
            def ask(action):
                ok = not spent and action == want and still() and self._stands(a)
                spent.append(1)
                return ok
            return ask
        p = a['payload']
        if a['op'] == 'library.import':
            action = {'source_id': a['id'], 'revision': a['rev'], 'model': a['model'], **{k: p[k] for k in ('name', 'size', 'sha256', 'collection')}}

            def same_file():                                 # 'not_local': Windows took the bytes off the disk, the revision is the same
                more['why'] = self.windows.still(a['machine'], p['kind'], a['id'], a['rev'])
                return more['why'] in ('ready', 'not_local')
            r = import_staged(self.lib, self.staging, stage, action, redeem(action, same_file))
            if r['status'] == 'imported':
                more.pop('why', None)
                more.update(item=r['item'], text=r['text'])
                return 'kept'
            more['why'] = more.get('why') if r['status'] == 'denied' and more.get('why') not in (None, 'ready', 'not_local') else r['status']
            return 'not_applied'                             # the Library keeps an import whole or not at all
        job = {'op': a['op'], ('folder' if a['op'].startswith('notes.') else 'list'): a['folder'], **p, **({'id': a['id'], 'rev': a['rev']} if a['id'] else {})}
        r = self._mac(a['op']).run(a['machine'], job, redeem(job))
        if r['status'] == 'verified':
            more['item'] = r['id']
            return 'local_verified'
        more['why'] = r['status']
        return 'unknown' if r['status'] == 'unknown' else 'not_applied'      # rules.write: every other word is from before the write

    # ---------------------------------------------------------------- afterwards
    def check(self, request, said=None):
        """What became of an action with an unknown end. It reads; it never writes there again. A new note or reminder cannot be told from
        one that was there before, so for those only the owner can say."""
        row = self._row(request)
        if not row or said is not None and said not in SAID:
            return self._answer('', 'denied')
        ran = once.look(self.db, request)
        if not ran:
            word = row['decision']
            return self._answer(request, ('busy' if request in self.live else 'expired') if word == 'approved' else 'waiting' if word == 'sending' else word)
        state, started = ran
        if state != 'unknown':
            return self._answer(request, state)
        f = json.loads(row['facts'])
        wait = 0 if f['op'] == 'library.import' else int(max(started, self.born) + SETTLE_S - self.now())
        if wait > 0:                                         # it could still be on its way: too early for anyone to say it did not happen
            return self._answer(request, 'unknown', wait=wait)
        end = SAID[said] if said else self._find(request, f)
        if end and once.settle(self.db, request, end):
            return self._answer(request, end)
        now = once.look(self.db, request)
        return self._answer(request, now[0] if now else 'unknown')

    def _find(self, request, f):
        if f['op'] == 'library.import':
            rows = self.lib.imports_of('icloud', f['id'], f['rev'], f['sha256'])
            return 'kept' if any(_proof(request, [c, m]) == f['proof'] for c, m in rows) else 'not_applied'
        if not f['id'] or self.allowed(f['op']) is not True:     # switched off: the Mac is not asked, and the owner can still say
            return None
        mac = self._mac(f['op'])
        pin = mac.pinned(f['machine'])
        if not pin or pin['bind']['epoch'] != f['epoch']:
            return None
        r = mac.run(f['machine'], {'op': f['op'].split('.')[0] + '.read', 'id': f['id']}, None)
        if r['status'] != 'ok':
            return None
        if r['rev'] == f['rev']:
            return 'not_applied'
        if f['op'] == 'notes.append':                        # the whole note as it had to read. That it ends with these words proves nothing: it may have before
            return 'sync_pending' if _proof(request, r['text']) in f.get('after', ()) else None
        return 'sync_pending' if all(k in r for k in f['keys']) and _proof(request, {k: r[k] for k in f['keys']}) == f['proof'] else None


class _Reviews:
    """once.journal() with the table of reviews in it."""

    def __init__(self, path):
        self.cm = once.journal(path)

    def __enter__(self):
        db = self.cm.__enter__()
        db.execute('CREATE TABLE IF NOT EXISTS reviews(request TEXT PRIMARY KEY, digest TEXT NOT NULL, facts TEXT NOT NULL, created REAL NOT NULL, decision TEXT NOT NULL)')
        return db

    def __exit__(self, *e):
        return self.cm.__exit__(*e)


def for_broker(broker, owner, allowed=lambda op: True):
    """The gate on a broker's own parts: its lanes, its Library, its owner chat and the model selected there. Once, at start-up."""
    state, lib = Path(broker.path).parent, broker.library_parts()
    model = lambda: lib.model()                              # asked each time: the broker sets it, and the owner changes it
    return Approvals(state, lib, Staging(state, lib), WindowsSource(broker.lanes, state, model), MacCompanion(broker.lanes, state, model),
                     MacReminders(broker.lanes, state, model), say=lambda text: broker.provider.telegram(text), owner=owner, allowed=allowed)
