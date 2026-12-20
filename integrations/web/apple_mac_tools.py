"""0.59.0 (Apple track C, C2): the assistant's tools for Apple data on the owner's Mac, through the Mac Companion
(companion.py, integrations/companion/PROTOCOL.md).

  mac_status                       the Companion: online, its grants, the apps the owner switched on
  reminders_apple_lists, reminders_apple_list  read; reminders_apple_add, reminders_apple_complete  own_write (no delete exists)
  notes_apple_search, notes_apple_read         read; notes_apple_create, notes_apple_append          own_write (append never rewrites; no delete)
  calendar_mac_events            read (every account the Mac has); calendar_mac_create_event  own_write, no attendees
  contacts_mac_search            read
  messages_apple_recent, messages_apple_thread, messages_apple_search   read (off until the owner switches Messages on)

Sending a message is not here: it starts only as imessage_draft and its card (C3), never from a tool call.

Everything that came from the Mac (titles, notes, message text, names) is text other people may have written, so
non-privileged callers get it wrapped as untrusted, like mail and calendar text. Handles, ids and times are left plain so the
model can use them; a handle that is not a phone number or an email address is wrapped too.
"""
import re

from companion import CompanionError, HANDLE

PLAIN = {'id', 'list', 'calendar', 'thread', 'at', 'due', 'start', 'end', 'modified', 'from_me', 'priority', 'open', 'done', 'cut',
         'sent', 'version', 'macos', 'lab', 'grants', 'apps'}
HANDLE_KEYS = {'handle', 'phones', 'emails'}

# tool: (companion op, how its arguments become the op's)
def _same(*keys):
    return lambda a: {k: a[k] for k in keys if a.get(k) is not None}

ACTIONS = {
    'mac_status': ('status', lambda a: {}),
    'reminders_apple_lists': ('reminders.lists', lambda a: {}),
    'reminders_apple_list': ('reminders.list', _same('list', 'due_within_days')),
    'reminders_apple_add': ('reminders.add', _same('list', 'title', 'due', 'notes')),
    'reminders_apple_complete': ('reminders.complete', _same('id')),
    'notes_apple_search': ('notes.search', _same('query', 'folder', 'modified_since')),
    'notes_apple_read': ('notes.read', _same('id')),
    'notes_apple_create': ('notes.create', _same('folder', 'title', 'text')),
    'notes_apple_append': ('notes.append', _same('id', 'text')),
    'calendar_mac_events': ('calendar.events', _same('from', 'to')),
    'calendar_mac_create_event': ('calendar.create', _same('calendar', 'title', 'start', 'end', 'location', 'notes')),
    'contacts_mac_search': ('contacts.search', _same('query')),
    'messages_apple_recent': ('messages.recent', _same('limit')),
    'messages_apple_thread': ('messages.thread', _same('id', 'limit')),
    'messages_apple_search': ('messages.search', _same('query', 'days')),
}
SOURCE = {'reminders': 'mac_reminders', 'notes': 'mac_notes', 'calendar': 'mac_calendar', 'contacts': 'mac_contacts', 'messages': 'mac_messages'}
APP_WORDS = {'reminders': 'Reminders', 'notes': 'Notes', 'calendar': 'Calendar', 'contacts': 'Contacts',
             'messages_read': 'reading Messages', 'messages_send': 'sending Messages'}
GRANT_WORDS = {'full_disk_access': 'Full Disk Access', 'reminders': 'Reminders', 'calendars': 'Calendars', 'contacts': 'Contacts',
               'automation_notes': 'Automation for Notes', 'automation_messages': 'Automation for Messages'}


def words(e):
    """A refusal or fault from the Companion, in words for the model. Nothing was done in any of these cases."""
    k, d = e.kind, e.detail
    if k == 'not_paired':
        return ('No Mac Companion is paired with this server, so Reminders, Notes, Messages and the Mac\'s Calendar and Contacts are '
                'not available. The owner pairs it on Dashboard > Machines (the Mac\'s Apple section).')
    if k == 'app_off':
        return ('The owner has switched %s off for the assistant (Dashboard > Machines > Mac > Apple). Nothing was read or changed. '
                'Do not ask them to switch it on unless their request needs it.') % APP_WORDS.get(d, d or 'this app')
    if k in ('unreachable', 'unsupported'):
        return 'The Mac did not answer (asleep, offline, or the Companion app is not running). Nothing was done; say so in one line.'
    if k == 'permission_missing':
        return 'The Companion on the Mac does not have the %s permission yet. The owner grants it from the Companion\'s checklist on the Mac. Nothing was done.' % GRANT_WORDS.get(d, d or 'needed')
    if k == 'lost':
        return 'The Mac took the request but its answer was lost: it may have been done. Read it back before trying again.'
    if k == 'not_found':
        return 'That item is not there any more (moved, completed or deleted on a device). Read the list again before acting.'
    if k == 'bad_args':
        return 'Not sent to the Mac: ' + (d or 'the arguments are outside what the Mac accepts') + '.'
    if k == 'busy':
        return 'The Mac\'s Companion is busy with another request. Try once more in a moment.'
    return 'The Mac\'s Companion refused this (%s). Nothing was done.' % k


class MacTools:
    def __init__(self, companions, lanes=None, wrap=None):
        self.c, self.lanes = companions, lanes
        self.wrap = wrap or (lambda text, source: text)

    def machine(self, want=None):
        """The Mac to ask: the one named, else the paired Mac that is online (the owner's machine order), else the only paired one."""
        paired = self.c.paired()
        if want:
            if want not in paired:
                raise CompanionError('not_paired')
            return want
        if not paired:
            raise CompanionError('not_paired')
        if len(paired) > 1 and self.lanes is not None:
            on = [m['name'] for m in self.lanes.machines() if m.get('online')]
            for name in getattr(self.lanes, 'machine_order', lambda: [])():
                if name in paired and name in on:
                    return name
            for name in paired:
                if name in on:
                    return name
        return paired[0]

    def _fence(self, value, source, key=None):
        if isinstance(value, dict):
            return {k: self._fence(v, source, k) for k, v in value.items()}
        if isinstance(value, list):
            return [self._fence(v, source, key) for v in value]
        if not isinstance(value, str) or not value or key in PLAIN:
            return value
        if key in HANDLE_KEYS and HANDLE.match(value):
            return value
        return self.wrap(value, source)

    def call(self, action, a, privileged=False):
        if action not in ACTIONS:
            raise ValueError('Unknown Mac action.')
        a = a if isinstance(a, dict) else {}
        op, build = ACTIONS[action]
        try:
            got = self.c.call(self.machine(a.get('machine') if isinstance(a.get('machine'), str) else None), op, build(a))
        except CompanionError as e:
            raise ValueError(words(e)) from None
        if privileged or action == 'mac_status':
            return got
        return self._fence(got, SOURCE.get(op.split('.')[0], 'mac'))
