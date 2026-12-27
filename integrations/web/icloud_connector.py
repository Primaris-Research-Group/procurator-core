"""The iCloud connector as the broker runs it: ten model tools, the owner's three answers, and what the owner switches on the dashboard.
This is the one door to the icloud_assets package: the broker knows this file only, and nothing in the package is an action by itself.

  tool(name, args)                    one of TOOLS, from the tools socket. Reads, or prepares a review; there is no tool that decides or writes
  owner(action, args, privileged)     /icloudapprove, /icloudcancel, /icloudcheck: straight to approvals.Approvals.call
  switch(), pair(), unpair(), state() for the dashboard page only (dashboard_icloud.py). They are no broker action, so no socket reaches them

Everything is off until the owner switches that one part on, and a part that is off is refused before any computer or account is asked: here for
the tools, and once more in the last moment before a write (Approvals.allowed). The ten work in the owner's own chat only: the plugin says which
session is asking (library.mjs scopeOf), and a missing or other word is a refusal.

A tool never says what it may reach. The computer, its scope, the account and the model are the ones the owner paired; `computer` only chooses
between computers that are paired already. What others wrote (names, titles, text) is fenced before it goes to the model.
"""
import hmac
import json
import os
import re
import secrets
import threading
from pathlib import Path

import i18n
import library
from guard import wrap, wrap_inline

from icloud_assets import reminders
from icloud_assets.analysis import analyze_library, analyze_windows
from icloud_assets.approvals import for_broker
from icloud_assets.contacts import contacts
from icloud_assets.find_my import deliver
from icloud_assets.imports import disconnect

PARTS = ('files', 'images', 'notes', 'reminders', 'contacts', 'find_my')
SOURCES = ('files', 'notes', 'reminders')                    # the parts that live on a computer the owner pairs
TOOLS = ('icloud_status', 'icloud_files', 'icloud_import_preview', 'icloud_image_analyze', 'icloud_notes_read', 'icloud_notes_preview',
         'icloud_reminders_read', 'icloud_reminders_preview', 'icloud_contacts_view', 'icloud_find_my')
OWNER = ('icloud_approve', 'icloud_cancel', 'icloud_check')
COLLECTION = 'icloud'
CODE = re.compile(r'[0-9A-F]{4}(?:-[0-9A-F]{4}){3}')
FENCED = ('name', 'title', 'excerpt', 'text', 'notes')       # what somebody else may have written, wherever it is in an answer
NOTES = {'read': {'folders': (), 'search': ('query',), 'read': ('id',)}, 'preview': {'create': ('folder', 'title', 'text'), 'append': ('folder', 'id', 'rev', 'text')}}
REMINDERS = {'read': {'lists': (), 'list': ('list',), 'read': ('id',)},
             'preview': {k.split('.')[1]: v for k, v in reminders.WRITES.items()}}

SAY = {
    'off': ('This part of the iCloud connector is off. The owner can switch it on in the dashboard, Accounts, iCloud on your computers.',
            'Esta parte del conector de iCloud está apagada. El propietario puede encenderla en el panel, en Cuentas, iCloud en sus computadoras.'),
    'unpaired': ('No computer is paired for this. The owner pairs one in the dashboard, Accounts, iCloud on your computers.',
                 'No hay ninguna computadora vinculada para esto. El propietario la vincula en el panel, en Cuentas, iCloud en sus computadoras.'),
    'which': ('Several computers are paired for this. Say which one with "computer".', 'Hay varias computadoras vinculadas para esto. Diga cuál con "computer".'),
    'offline': ('That computer is offline. Nothing was done, and no other source is tried.', 'Esa computadora está sin conexión. No se hizo nada y no se prueba otra fuente.'),
    'no_answer': ('That computer did not answer in time.', 'Esa computadora no respondió a tiempo.'),
    'mismatch': ('The computer, its iCloud account, what was chosen there or the chat model is no longer what the owner paired. Pair it again.',
                 'La computadora, su cuenta de iCloud, lo elegido allí o el modelo del chat ya no es lo que el propietario vinculó. Hay que vincularla de nuevo.'),
    'denied': ('This is not something the owner made available.', 'Esto no es algo que el propietario haya puesto a disposición.'),
    'invalid': ('The request is not complete or not allowed in this form. Nothing was done.', 'La petición está incompleta o no se admite en esta forma. No se hizo nada.'),
    'stale': ('It changed since it was read. Read it again first.', 'Cambió desde que se leyó. Hay que leerlo otra vez.'),
    'changed': ('It changed while it was being read. Try again.', 'Cambió mientras se leía. Inténtelo de nuevo.'),
    'not_local': ('The file is only in the cloud. Ask again with download=true to have Windows download this one file.',
                  'El archivo solo está en la nube. Pídalo de nuevo con download=true para que Windows descargue este único archivo.'),
    'too_large': ('It is larger than the limit.', 'Es más grande que el límite.'),
    'quota': ('It does not fit in the Library now.', 'Ahora no cabe en la Biblioteca.'),
    'empty': ('The file is empty, so there is nothing to import.', 'El archivo está vacío, así que no hay nada que importar.'),
    'timeout': ('It took too long and was stopped.', 'Tardó demasiado y se detuvo.'),
    'busy': ('Something else is running or waiting for the owner. Try again later.', 'Hay otra cosa en marcha o esperando al propietario. Inténtelo más tarde.'),
    'read_only': ('The owner paired this Mac for reading only.', 'El propietario vinculó esta Mac solo para leer.'),
    'permission': ('macOS has not given the companion its permission on that Mac.', 'macOS no ha dado su permiso al asistente en esa Mac.'),
    'unsafe': ('This item cannot be changed without a possible loss, so it is left alone.', 'Este elemento no se puede cambiar sin una posible pérdida, así que no se toca.'),
    'unchanged': ('It already is that way. Nothing to do.', 'Ya está así. No hay nada que hacer.'),
    'unsupported': ('That computer does not have this helper, or an older one.', 'Esa computadora no tiene este asistente, o tiene uno anterior.'),
    'failed': ('It could not be read.', 'No se pudo leer.'),
    'expired': ('It waited too long. Start again.', 'Esperó demasiado. Empiece de nuevo.'),
    'already': ('This exact file is in the Library already.', 'Este mismo archivo ya está en la Biblioteca.'),
    'not_sent': ('The review did not reach the owner, so there is nothing to approve.', 'La revisión no llegó al propietario, así que no hay nada que aprobar.'),
    'waiting': ('The review is in the owner\'s chat. Nothing has been done, and only the owner can approve it there.',
                'La revisión está en el chat del propietario. No se ha hecho nada, y solo el propietario puede aprobarla allí.')}
# 'unsupported' about the picture itself (analysis.py says why), not about the helper on the computer.
PICTURE = ('The picture was read from its source, but this kind cannot be opened here (such as HEIC, AVIF or an animation). Save it as JPEG or PNG and ask again.',
           'La imagen se leyó de su origen, pero este tipo no se puede abrir aquí (por ejemplo HEIC, AVIF o una animación). Guárdela como JPEG o PNG y pídalo de nuevo.')
PAIR = {
    'paired': ('Paired.', 'Vinculada.'),
    'code': ('The code does not match what that computer offers now. Nothing was paired. Look at the code there again.',
             'El código no coincide con lo que esa computadora ofrece ahora. No se vinculó nada. Mire otra vez el código allí.'),
    'model': ('That computer was set up for another model than your chat uses now. Pair it there again with this model, then come back: ',
              'Esa computadora se preparó para un modelo distinto del que usa ahora su chat. Vincúlela allí de nuevo con este modelo y vuelva: '),
    'revoked': ('Access removed. What is already in your Library stays there.', 'Acceso retirado. Lo que ya está en su Biblioteca se queda allí.')}


def said(r):
    """The answer with a sentence for its status, unless it brought its own."""
    words = PICTURE if r.get('status') == 'unsupported' and r.get('why') else SAY.get(r.get('status'))
    return {**r, 'say': {'en': words[0], 'es': words[1]}} if words and 'say' not in r else r


def fenced(v, source='icloud'):
    if isinstance(v, dict):
        return {k: (wrap if '\n' in x else wrap_inline)(x, source) if k in FENCED and isinstance(x, str) else fenced(x, source) for k, x in v.items()}
    return [fenced(x, source) for x in v] if isinstance(v, list) else v


class Service:
    """One per broker (Broker.icloud), made at start-up: making it also withdraws writes a process before this one left in a queue."""

    def __init__(self, broker, owner):
        self.broker, self.lock = broker, threading.Lock()
        self.path = Path(broker.path).parent / 'icloud-assets' / 'switches.json'
        self.gate = for_broker(broker, owner, allowed=lambda op: self.on('files' if op == 'library.import' else op.split('.')[0]))
        self.lib, self.staging = self.gate.lib, self.gate.staging
        self.sources = {'files': self.gate.windows, **self.gate.macs}

    # ---------------------------------------------------------------- what is on
    def _switches(self):
        try:
            v = json.loads(self.path.read_text())
        except (OSError, ValueError):
            return {}                                        # not there or unreadable: everything is off
        return v if isinstance(v, dict) else {}

    def on(self, part):
        return part in PARTS and self._switches().get(part) is True

    def switch(self, part, on):
        """The owner's switch. Off counts at once, for reviews that wait as well."""
        if part not in PARTS or type(on) is not bool:
            raise ValueError('Unknown part of the iCloud connector.')
        with self.lock:
            v = {k: self._switches().get(k) is True for k in PARTS} | {part: on}
            tmp = self.path.with_suffix('.tmp%s' % secrets.token_hex(4))
            with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as f:
                json.dump(v, f); f.flush(); os.fsync(f.fileno())
            os.replace(tmp, self.path)
        if part == 'files' and not on:
            self.staging.clear()
        return {'part': part, 'on': on}

    # ---------------------------------------------------------------- computers
    def pair(self, part, machine, code):
        """Pairs what that computer offers at this moment, when it is exactly what the code the owner read there stands for."""
        code, why = str(code or '').strip().upper(), []
        if part not in SOURCES or not CODE.fullmatch(code):
            return {'status': 'code'}
        source = self.sources[part]

        def same(action):
            if not hmac.compare_digest(action['code'], code):
                why.append('code')
            elif action['bind']['model'] != source.model():
                why.append('model')
            return not why
        r = source.pin(machine, same)
        return {'status': why[0]} if why else {'status': r['status']}

    def unpair(self, part, machine):
        if part not in SOURCES:
            raise ValueError('Unknown part of the iCloud connector.')
        return disconnect(self.sources[part], self.lib, self.staging, machine) if part == 'files' else self.sources[part].unpin(machine)

    def paired(self, part):
        source = self.sources[part]
        return [m for m in sorted(source._pins()) if source.pinned(m)]

    def state(self):
        """What is switched on and paired. From this server's own files: no computer is asked."""
        rows = []
        for part in SOURCES:
            for m in self.paired(part):
                pin, live = self.sources[part].pinned(m), self.broker.lanes.machine(m) or {}
                rows.append({'part': part, 'computer': m, 'online': live.get('online') is True, 'model_ok': pin['bind']['model'] == self.sources[part].model(),
                             **({'write': pin['scope']['write']} if part != 'files' else {k: bool(pin['scope'][k]) for k in ('drive', 'photos')})})
        return {'on': {p: self.on(p) for p in PARTS}, 'computers': rows}

    def _computer(self, part, args):
        """(a paired computer, None) or (None, why not)."""
        have, name = self.paired(part), args.get('computer')
        if name is not None:
            name = self.broker.lanes.known(name) if isinstance(name, str) else None
            return (name, None) if name in have else (None, 'unpaired')
        return (have[0], None) if len(have) == 1 else (None, 'which' if have else 'unpaired')

    # ---------------------------------------------------------------- the model's ten
    def tool(self, name, args):
        a = args if isinstance(args, dict) else {}
        if name not in TOOLS:
            raise ValueError('Unknown iCloud tool.')
        if a.get('owner_chat') is not True:
            raise ValueError('The iCloud tools work only in the owner\'s own chat. Nothing was read or done.')
        if name == 'icloud_status':
            return {'status': 'ok', **self.state(), 'note': 'online is the computer, not iCloud. Nothing here says that iCloud has synced.'}
        part = {'icloud_files': 'files', 'icloud_import_preview': 'files', 'icloud_image_analyze': 'images', 'icloud_notes_read': 'notes', 'icloud_notes_preview': 'notes',
                'icloud_reminders_read': 'reminders', 'icloud_reminders_preview': 'reminders', 'icloud_contacts_view': 'contacts', 'icloud_find_my': 'find_my'}[name]
        if not self.on(part):
            return said({'status': 'off', 'part': part})
        r = getattr(self, '_' + name[len('icloud_'):])(a)
        if not self.on(part) and r.get('untrusted'):         # switched off while it was read: nothing is given out
            return said({'status': 'off', 'part': part})
        return said(r if part == 'contacts' or not r.get('untrusted') else fenced(r))     # contacts come fenced from accounts_tools.py

    def _files(self, a):
        m, why = self._computer('files', a)
        return {'status': why, 'computers': self.paired('files')} if why else {'computer': m, **self.sources['files'].search(m, a.get('kind'), a.get('query') or '')}

    def _import_preview(self, a):
        m, why = self._computer('files', a)
        if why:
            return {'status': why, 'computers': self.paired('files')}
        collection = a.get('collection') or COLLECTION
        if not isinstance(collection, str) or not library.COLLECTION.fullmatch(collection):      # before anything is fetched
            return {'status': 'invalid', 'why': 'collection'}
        got = self.sources['files'].stage(m, a.get('kind'), a.get('item'), a.get('rev'), self.staging, hydrate=a.get('download') is True)
        if got['status'] != 'staged':
            return got
        r = {}
        try:
            r = self.gate.propose_import(got['stage'], collection)
        finally:
            if r.get('status') != 'waiting' or r.get('already_sent'):      # the review that waits, if any, has a staged file of its own
                self.staging.discard(got['stage'])
        return r

    def _image_analyze(self, a):
        if a.get('source') == 'library':
            return analyze_library(self.lib, self.broker.look, a.get('item'), a.get('question'), 'chat')
        if not self.on('files'):
            return {'status': 'off', 'part': 'files'}
        m, why = self._computer('files', a)
        if why:
            return {'status': why, 'computers': self.paired('files')}
        return analyze_windows(self.sources['files'], self.lib, self.broker.look, m, a.get('source'), a.get('item'), a.get('rev'), a.get('question'), hydrate=a.get('download') is True)

    def _job(self, part, table, a):
        """(the job of this call, None), or (None, 'invalid') when the call names no operation of this tool. companion.checked() judges the rest."""
        op = a.get('op')
        if not isinstance(op, str) or op not in table:
            return None, 'invalid'
        names = table[op] + (reminders.FILTERS if (part, op) == ('reminders', 'list') else ())
        job = {'op': '%s.%s' % (part, op), **{k: a[k] for k in names if a.get(k) is not None}}
        for k in ('due', 'zone'):                            # not said is said here: no due date, or a day without a time
            if k in table[op]:
                job.setdefault(k, None)
        if job['op'] == 'notes.append' and isinstance(job.get('text'), str) and not job['text'].startswith('\n'):
            job['text'] = '\n' + job['text']                 # what is added starts on a line of its own
        return job, None

    def _mac(self, part, kind, table, a):
        job, why = self._job(part, table[kind], a)
        if why:
            return {'status': why}
        m, why = self._computer(part, a)
        if why and (why != 'unpaired' or a.get('computer') is not None):
            return {'status': why, 'computers': self.paired(part)}
        # No Mac at all: run() makes the steps for the owner from the same job, and asks nobody.
        return self.sources[part].run(m, job, None) if kind == 'read' else self.gate.propose_write(m, job)

    def _notes_read(self, a):
        return self._mac('notes', 'read', NOTES, a)

    def _notes_preview(self, a):
        return self._mac('notes', 'preview', NOTES, a)

    def _reminders_read(self, a):
        return self._mac('reminders', 'read', REMINDERS, a)

    def _reminders_preview(self, a):
        return self._mac('reminders', 'preview', REMINDERS, a)

    def _contacts_view(self, a):
        return contacts(self.broker.apple_tools(), a.get('query'), a.get('fields') or ['name', 'phones', 'emails'])

    def _find_my(self, a):
        lang = i18n.language()
        return deliver(lambda text, rows: self.broker.send_with_buttons('\n'.join(i18n.keep(x, lang) for x in text.split('\n')), rows), a.get('action'), lang)

    # ---------------------------------------------------------------- the owner's three
    def owner(self, action, args, privileged):
        return self.gate.call(action, args, privileged)
