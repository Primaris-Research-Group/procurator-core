"""The Mac companion: Apple Notes on a Mac the owner enrolled for it, and only the folders they picked there.

Same lane, same frames, same way of pairing as the Windows source (windows.py): jobs of kind "icloud_assets", which the Mac's browser
worker passes to the companion (integrations/icloud-assets/macos) when the owner switched that on at the Mac. A Mac that is only a home
browser is not a companion: without a pin of its own, run() gives the owner a handoff and sends that Mac nothing.

  hello                             the capability, the binding, the folders, whether writing was allowed there, whether it is on
  notes.folders                     the picked folders' names
  notes.find    query               up to 20 notes with the words in their title or text; of the text only the part around them
  notes.item    item                one note
  notes.target  item                the same, or "unsafe" when text cannot be added to it without a loss (attachments, lists, links, ...)
  notes.same    folder, title       which notes of one folder already have exactly this title; their text stays there
  notes.create  folder, title, text
  notes.append  folder, item, rev, text
"""
import re
import threading

from .companion import WRITES, apple, checked
from .windows import OPAQUE, Paired, Refused

CAPABILITY = 'icloud-notes.v1'
MAX_FOLDERS = 10
MAX_BODY = 200000                    # characters of one note
# Words that say the companion wrote nothing. Any other end of a write leaves it open whether the note changed.
UNTOUCHED = ('unsupported', 'off', 'unpaired', 'mismatch', 'denied', 'stale', 'unsafe', 'read_only', 'permission', 'too_large')
HIDE = re.compile(r'[\x00-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2066-\u2069]')
NOTE = {'id', 'folder', 'title', 'body', 'rev', 'locked', 'shared'}


class Lost(Exception):
    """A write was handed over and its end is not known."""


def clean_scope(v, epoch):
    if not isinstance(v, dict) or set(v) != {'notes', 'write', 'epoch'} or type(v['epoch']) is not int or v['epoch'] != epoch or type(v['write']) is not bool:
        raise Refused('failed')
    f = v['notes']
    if not isinstance(f, list) or not 0 < len(f) <= MAX_FOLDERS or len(set(map(str, f))) != len(f) or not all(isinstance(r, str) and OPAQUE.fullmatch(r) for r in f):
        raise Refused('failed')
    return {'notes': list(f), 'write': v['write'], 'epoch': epoch}


def clean_note(v):
    if not isinstance(v, dict) or set(v) != NOTE or type(v['locked']) is not bool or type(v['shared']) is not bool:
        raise Refused('failed')
    if any(not isinstance(v[k], str) or not OPAQUE.fullmatch(v[k]) for k in ('id', 'folder', 'rev')) or not isinstance(v['title'], str) or not isinstance(v['body'], str):
        raise Refused('failed')
    if len(v['title']) > 1000 or len(v['body']) > MAX_BODY:
        raise Refused('too_large')
    return {**v, 'title': HIDE.sub('', v['title'])}


class MacCompanion(Paired):
    FILE, PIN, CAP = 'mac.json', 'icloud_notes.pin', {'cap': CAPABILITY}
    WORDS = UNTOUCHED + ('timeout', 'busy', 'failed', 'unknown')
    clean_scope = staticmethod(clean_scope)

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.running = threading.Lock()

    def _allowed(self, machine, pin):
        """This Mac, as it is right now, is still exactly what the owner pinned, and the pin still stands."""
        h = self._hello(machine)
        if not h['enabled']:
            raise Refused('off')
        if self.pinned(machine) != pin or h['bind'] != pin['bind'] or h['scope'] != pin['scope'] or self.model() != pin['bind']['model']:
            raise Refused('mismatch')

    def _port(self, machine, pin, seen):
        bind, made = pin['bind'], []

        def rows(op, **fields):
            r = self._call(machine, op, bind=bind, timeout=60, **fields)
            if not isinstance(r.get('rows'), list) or len(r['rows']) > 50:
                raise Refused('failed')
            seen['truncated'] = r.get('truncated') is True
            seen['hidden'] = r['hidden'] if type(r.get('hidden')) is int and 0 <= r['hidden'] <= 100000 else 0
            return r['rows']

        def write(op, job):
            fields = {'folder': job['folder'], 'text': job['text']}
            fields.update({'title': job['title']} if op == 'notes.create' else {'item': job['id'], 'rev': job['rev']})
            try:
                r = self._call(machine, op, bind=bind, timeout=60, **fields)
            except Refused as e:
                if str(e) in UNTOUCHED + ('offline',):       # offline: the Mac never took the job, and it was withdrawn
                    raise
                raise Lost() from None
            if not isinstance(r.get('item'), str) or not OPAQUE.fullmatch(r['item']):
                raise Lost()
            made.append(r['item'])
            return r['item']

        def port(op, job):
            self._allowed(machine, pin)                      # before every step, the write included
            if op in WRITES:
                return write(op, job)
            if op == 'notes.folders':
                got = rows(op)
                if any(not isinstance(r, dict) or set(r) != {'id', 'name', 'shared'} or not isinstance(r['name'], str) for r in got):
                    raise Refused('failed')
                return [{**r, 'name': HIDE.sub('', r['name'])[:200], 'account': bind['account']} for r in got]
            kind = job['op']
            if kind == 'notes.search':
                got = rows('notes.find', query=job['query'])
            elif kind == 'notes.create' and not made:
                got = rows('notes.same', folder=job['folder'], title=job['title'])
            elif kind == 'notes.append' and not made:        # before the owner is asked: can it be done at all
                got = rows('notes.target', item=job['id'])
            else:
                got = rows('notes.item', item=made[0] if made else job['id'])
            return [{**clean_note(r), 'account': bind['account']} for r in got]
        return port

    def run(self, machine, job, redeem):
        """One Notes job on this Mac. Not enrolled: a handoff. There is no other Mac, and no other way, to fall back to."""
        why = checked(job)
        if why:
            return {'status': why}
        pin = self.pinned(machine)
        if not pin:
            return apple(None, job, None, redeem)
        writes = job['op'] in WRITES
        if writes and not pin['scope']['write']:
            return {'status': 'read_only'}
        if not self.running.acquire(blocking=False):
            return {'status': 'busy'}
        try:
            seen = {'truncated': False, 'hidden': 0}
            scope = {'account': pin['bind']['account'], 'folders': pin['scope']['notes'], 'lists': [], 'epoch': pin['bind']['epoch']}
            r = apple(scope, job, self._port(machine, pin, seen), redeem)
            if r['status'] == 'ok':
                self._allowed(machine, pin)                  # taken away while it was read: nothing is given out
            if job['op'] == 'notes.search' and r['status'] == 'ok':
                r = {**r, 'truncated': r['truncated'] or seen['truncated'], 'hidden': seen['hidden']}
            return r
        except Refused as e:
            return {'status': str(e)}
        finally:
            self.running.release()
