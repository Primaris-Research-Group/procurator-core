"""The Mac companions: Apple Notes and iCloud Reminders on a Mac the owner enrolled for each, and only the folders and lists they picked there.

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

Reminders have a companion, a switch at the Mac and a pin of their own: enrolling a Mac for one never enrolls it for the other.

  reminders.hello                         as hello
  reminders.lists                         the picked lists' names
  reminders.find   list, show, query, when, from, to      up to 50 reminders, without their notes ('' is a filter not set)
  reminders.item   item                   one reminder, with its notes
  reminders.same   list, title            which reminders of one list have exactly this title
  reminders.create list, title, due, zone                 ('' and '' is no due date; a zone of '' is a day without a time)
  reminders.edit   list, item, rev, title
  reminders.reschedule  list, item, rev, due, zone
  reminders.complete, reminders.reopen    list, item, rev
"""
import re
import threading

from . import reminders
from .companion import WRITES, apple, checked
from .windows import OPAQUE, Paired, Refused

CAPABILITY = 'icloud-notes.v1'
REMINDERS = 'icloud-reminders.v1'
MAX_FOLDERS = 10                     # and as many lists
MAX_BODY = 200000                    # characters of one note
# Words that say the companion wrote nothing. Any other end of a write leaves it open whether the note changed.
UNTOUCHED = ('unsupported', 'off', 'unpaired', 'mismatch', 'denied', 'stale', 'unsafe', 'read_only', 'permission', 'too_large')
MAX_NOTES = 20000                    # characters of one reminder's notes
DUE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}(?:T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:[+-][0-9]{2}:[0-9]{2})?)?', re.A)
HIDE = re.compile(r'[\x00-\x1f\x7f-\x9f\u200b\u200e\u200f\u2028-\u202e\u2066-\u2069]')      # joiners stay: emoji and some scripts need them
REMINDER = {'id', 'list', 'title', 'notes', 'due', 'zone', 'completed', 'recurring', 'alarms', 'rev', 'shared'}
NOTE = {'id', 'folder', 'title', 'body', 'rev', 'locked', 'shared'}


class Lost(Exception):
    """A write was handed over and its end is not known."""


def clean_places(v, epoch, name):
    if not isinstance(v, dict) or set(v) != {name, 'write', 'epoch'} or type(v['epoch']) is not int or v['epoch'] != epoch or type(v['write']) is not bool:
        raise Refused('failed')
    f = v[name]
    if not isinstance(f, list) or not 0 < len(f) <= MAX_FOLDERS or len(set(map(str, f))) != len(f) or not all(isinstance(r, str) and OPAQUE.fullmatch(r) for r in f):
        raise Refused('failed')
    return {name: list(f), 'write': v['write'], 'epoch': epoch}


def clean_note(v):
    if not isinstance(v, dict) or set(v) != NOTE or type(v['locked']) is not bool or type(v['shared']) is not bool:
        raise Refused('failed')
    if any(not isinstance(v[k], str) or not OPAQUE.fullmatch(v[k]) for k in ('id', 'folder', 'rev')) or not isinstance(v['title'], str) or not isinstance(v['body'], str):
        raise Refused('failed')
    if len(v['title']) > 1000 or len(v['body']) > MAX_BODY:
        raise Refused('too_large')
    return {**v, 'title': HIDE.sub('', v['title'])}


def clean_reminder(v):
    if not isinstance(v, dict) or set(v) != REMINDER or any(type(v[k]) is not bool for k in ('completed', 'recurring', 'shared')):
        raise Refused('failed')
    if any(not isinstance(v[k], str) or not OPAQUE.fullmatch(v[k]) for k in ('id', 'list', 'rev')) or any(not isinstance(v[k], str) for k in ('title', 'notes')):
        raise Refused('failed')
    if type(v['alarms']) is not int or not 0 <= v['alarms'] <= 1000 or not (v['due'] is None or isinstance(v['due'], str) and DUE.fullmatch(v['due'])):
        raise Refused('failed')
    if not (v['zone'] is None or isinstance(v['zone'], str) and 0 < len(v['zone']) <= 100) or (reminders.when(v['due']) == 'time') > (v['zone'] is not None):
        raise Refused('failed')
    if len(v['title']) > 1000 or len(v['notes']) > MAX_NOTES:
        raise Refused('too_large')
    return {**v, 'title': HIDE.sub('', v['title']), 'zone': v['zone'] and HIDE.sub('', v['zone'])}


class Companion(Paired):
    """What both have in common: the pin against the Mac as it is now, before every step, and one job at a time."""
    WORDS = UNTOUCHED + ('timeout', 'busy', 'failed', 'unknown')
    FAMILY, WRITES = '', {}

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

    def _rows(self, machine, bind, seen, op, **fields):
        r = self._call(machine, op, bind=bind, timeout=60, **fields)
        if not isinstance(r.get('rows'), list) or len(r['rows']) > 50:
            raise Refused('failed')
        seen['truncated'] = r.get('truncated') is True
        seen['hidden'] = r['hidden'] if type(r.get('hidden')) is int and 0 <= r['hidden'] <= 100000 else 0
        return r['rows']

    def _places(self, *a, **k):
        """The names of the picked folders or lists."""
        got = self._rows(*a, **k)
        if any(not isinstance(r, dict) or set(r) != {'id', 'name', 'shared'} or not isinstance(r['name'], str) for r in got):
            raise Refused('failed')
        return [{**r, 'name': HIDE.sub('', r['name'])[:200]} for r in got]

    def _written(self, machine, bind, op, **fields):
        try:
            r = self._call(machine, op, bind=bind, timeout=60, **fields)
        except Refused as e:
            if str(e) in UNTOUCHED + ('offline',):           # offline: the Mac never took the job, and it was withdrawn
                raise
            raise Lost() from None
        if not isinstance(r.get('item'), str) or not OPAQUE.fullmatch(r['item']):
            raise Lost()
        return r['item']

    def _port(self, machine, pin, seen):
        bind, made = pin['bind'], []

        def port(op, job):
            self._allowed(machine, pin)                      # before every step, the write included
            if op in self.WRITES:
                made.append(self._write(machine, bind, op, job))
                return made[-1]
            return [{**r, 'account': bind['account']} for r in self._look(machine, bind, seen, op, job, made[0] if made else None)]
        return port

    def run(self, machine, job, redeem):
        """One job on this Mac. Not enrolled: a handoff. There is no other Mac, and no other way, to fall back to."""
        why = checked(job)
        if not why and not job['op'].startswith(self.FAMILY):
            why = 'denied'
        if why:
            return {'status': why}
        pin = self.pinned(machine)
        if not pin:
            return apple(None, job, None, redeem)
        if job['op'] in self.WRITES and not pin['scope']['write']:
            return {'status': 'read_only'}
        if not self.running.acquire(blocking=False):
            return {'status': 'busy'}
        try:
            seen = {'truncated': False, 'hidden': 0}
            scope = {'account': pin['bind']['account'], 'folders': pin['scope'].get('notes', []), 'lists': pin['scope'].get('reminders', []),
                     'epoch': pin['bind']['epoch']}
            r = apple(scope, job, self._port(machine, pin, seen), redeem)
            if r['status'] == 'ok':
                self._allowed(machine, pin)                  # taken away while it was read: nothing is given out
            if 'truncated' in r:
                r = {**r, 'truncated': r['truncated'] or seen['truncated'], 'hidden': seen['hidden']}
            return r
        except Refused as e:
            return {'status': str(e)}
        finally:
            self.running.release()


class MacCompanion(Companion):
    """Apple Notes."""
    FILE, PIN, CAP = 'mac.json', 'icloud_notes.pin', {'cap': CAPABILITY}
    FAMILY, WRITES = 'notes.', WRITES

    @staticmethod
    def clean_scope(v, epoch):
        return clean_places(v, epoch, 'notes')

    def _write(self, machine, bind, op, job):
        more = {'title': job['title']} if op == 'notes.create' else {'item': job['id'], 'rev': job['rev']}
        return self._written(machine, bind, op, folder=job['folder'], text=job['text'], **more)

    def _look(self, machine, bind, seen, op, job, made):
        rows, kind = lambda op, **k: self._rows(machine, bind, seen, op, **k), job['op']
        if op == 'notes.folders':
            return self._places(machine, bind, seen, op)
        if kind == 'notes.search':
            got = rows('notes.find', query=job['query'])
        elif kind == 'notes.create' and not made:
            got = rows('notes.same', folder=job['folder'], title=job['title'])
        elif kind == 'notes.append' and not made:            # before the owner is asked: can it be done at all
            got = rows('notes.target', item=job['id'])
        else:
            got = rows('notes.item', item=made or job['id'])
        return [clean_note(r) for r in got]


class MacReminders(Companion):
    """iCloud Reminders, through the companion's own EventKit app."""
    FILE, PIN, CAP, HELLO = 'mac-reminders.json', 'icloud_reminders.pin', {'cap': REMINDERS}, 'reminders.hello'
    FAMILY, WRITES = 'reminders.', reminders.WRITES

    @staticmethod
    def clean_scope(v, epoch):
        return clean_places(v, epoch, 'reminders')

    def _write(self, machine, bind, op, job):
        fields = {'item' if k == 'id' else k: job[k] or '' for k in reminders.WRITES[op]}
        return self._written(machine, bind, op, **fields)

    def _look(self, machine, bind, seen, op, job, made):
        rows, kind = lambda op, **k: self._rows(machine, bind, seen, op, **k), job['op']
        if op == 'reminders.lists':
            return self._places(machine, bind, seen, op)
        if kind == 'reminders.list':
            got = rows('reminders.find', list=job['list'], **{k: job.get(k, '') for k in reminders.FILTERS})
        elif kind == 'reminders.create' and not made:
            got = rows('reminders.same', list=job['list'], title=job['title'])
        else:
            got = rows('reminders.item', item=made or job['id'])
        return [clean_reminder(r) for r in got]
