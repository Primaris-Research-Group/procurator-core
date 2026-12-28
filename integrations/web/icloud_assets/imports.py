"""An iCloud original into the PROCURATOR Library: preview, decision, one item.

  WindowsSource.stage()   the PC's bytes into private staging (windows.py, staging.py)
  import_preview()        what exactly would be kept, for the owner to decide on. Writes nothing, reads no text, asks no model
  import_staged()         that same action, once `authorize` accepts it
  import_original()       the last step: checks the bytes against the action, asks `authorize`, then the library keeps it

`authorize(action)` is the owner's decision on exactly this action: every field, the hash of the bytes included. The broker passes
the callback; it must stand on the bound approval and its durable gate, never on a value from a tool call. No function here is a tool
or an RPC method.

What an import is: a snapshot for the owner's own chat, in the one model the action names. Packets off, not pinned, no Drive copy, no
automatic description, not in memory search, not forwarded from chat (library.py holds these rules). It stays when iCloud is
disconnected, until the owner deletes it in the Library.
"""
import hashlib
import re
import sqlite3
import unicodedata

import library

from .windows import BAD_NAME, MODEL, SHA

FIELDS = {'source_id', 'revision', 'name', 'collection', 'sha256', 'size'}
SOURCE_ID = re.compile(r'[a-f0-9]{8,64}')
REVISION = re.compile(r'[A-Za-z0-9._:-]{1,64}')
NOTE = 'Snapshot from iCloud; it does not follow later changes there.'
RETENTION = ('Your PROCURATOR Library keeps this copy. It does not change when the file changes in iCloud, and it stays after iCloud is '
             'disconnected, until you delete it in the Library.')
IMAGES = ('jpg', 'jpeg', 'png', 'gif', 'webp', 'heic', 'heif')      # any picture type under any of these: iCloud converts and keeps the name
OFFICE = ('docx', 'pptx', 'xlsx')
TEXT = ('txt', 'md', 'csv', 'json', 'eml')
OLE = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'                           # a password-protected Office file


def leaf(name):
    """A file name and nothing else: no folder, no control or direction characters, nothing Windows or Linux reads as a path."""
    return (isinstance(name, str) and 0 < len(name) <= 255 and name == name.strip() and name.strip('.') != '' and not BAD_NAME.search(name)
            and not any(unicodedata.category(c) in ('Cc', 'Cf', 'Cs', 'Zl', 'Zp') for c in name))


def _type_ok(name, kind, raw):
    """What the name claims is what the bytes are. A type the name does not claim is the library's to judge."""
    ext = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
    if ext in IMAGES:
        return kind == 'image'
    if ext == 'pdf':
        return b'%PDF-' in raw[:1024]
    if ext in OFFICE:
        return kind == ext or raw[:8] == OLE
    if ext in TEXT:
        return kind not in ('image', 'pdf', 'zip', 'archive') + OFFICE
    return True


def _checked(lib, action, raw):
    """(the action as fixed values, what the file is) or (None, a fixed word for what is wrong)."""
    if not isinstance(action, dict) or not FIELDS <= set(action) <= FIELDS | {'model'} or not isinstance(raw, (bytes, bytearray)):
        return None, 'fields'
    a = dict(action)
    if type(a['size']) is not int or not 0 < a['size'] <= library.MAX_UPLOAD or len(raw) != a['size']:
        return None, 'size'
    for k, rule in (('source_id', SOURCE_ID), ('revision', REVISION), ('collection', library.COLLECTION), ('sha256', SHA), ('model', MODEL)):
        if k in a and not (isinstance(a[k], str) and rule.fullmatch(a[k])):
            return None, k
    if not leaf(a['name']):
        return None, 'name'
    if hashlib.sha256(raw).hexdigest() != a['sha256']:
        return None, 'sha256'
    if library.unsupported_media(raw, a['name']):
        return None, 'type'
    kind = lib.kind_of(bytes(raw), a['name'])
    return (a, kind) if _type_ok(a['name'], kind, raw) else (None, 'type')


def _known(lib, a):
    return lib.import_known('icloud', a['source_id'], a['revision'], a['collection'], a.get('model'), a['sha256'])


def import_original(lib, action, raw, authorize):
    """{'status': 'imported', 'item': 'lib_...', ...}, or 'invalid', 'quota', 'denied', 'failed'. Nothing is kept unless it says 'imported'.
    The same import again gives the same item; another revision is another item, and the earlier one stays as it was."""
    a, kind = _checked(lib, action, raw)
    if a is None:
        return {'status': 'invalid', 'why': kind}
    raw = bytes(raw)
    held, _, clash = _known(lib, a)
    if clash:                                             # one revision cannot be two contents
        return {'status': 'invalid', 'why': 'revision'}
    if not held:
        try:
            lib.import_room(len(raw))                     # before the owner's decision is spent on something that cannot fit
        except library.LibraryError as e:
            return {'status': 'quota', 'why': str(e)}
    if authorize(dict(a)) is not True:
        return {'status': 'denied'}
    try:
        it = lib.add_import(raw, a['name'], a['collection'], 'icloud', a['source_id'], a['revision'], a.get('model'), NOTE)
    except library.LibraryFull as e:
        return {'status': 'quota', 'why': str(e)}
    except library.LibraryError as e:
        return {'status': 'failed', 'why': str(e)}
    except (OSError, sqlite3.Error):                      # rolled back: nothing was kept
        return {'status': 'failed', 'why': 'The library could not be written.'}
    text = {'ready': 'indexed', 'extracting': 'pending'}.get(it['status'], 'none')
    return {'status': 'imported', 'item': it['id'], 'sha256': it['sha256'], 'duplicate': it['duplicate'], 'text': text, 'retention': RETENTION}


def import_preview(lib, staging, stage, collection):
    """The exact action for the owner to decide on, and what it means. The model is the one the owner pinned with the PC. `action` is what import_staged() must be given back unchanged."""
    got = staging.get(stage)
    if not got:
        return {'status': 'expired'}
    meta, raw, left = got
    action = {'source_id': meta['id'], 'revision': meta['rev'], 'name': meta['name'], 'collection': collection, 'sha256': meta['sha256'],
              'size': meta['size'], 'model': meta['model']}
    a, kind = _checked(lib, action, raw)
    if a is None:
        return {'status': 'invalid', 'why': kind}
    held, earlier, clash = _known(lib, a)
    if clash:
        return {'status': 'invalid', 'why': 'revision'}
    if not held:
        try:
            lib.import_room(len(raw))
        except library.LibraryError as e:
            return {'status': 'quota', 'why': str(e)}
    return {'status': 'ready', 'untrusted': True, 'stage': stage, 'expires_in': left, 'action': a,
            'type': library.image_mime(raw) if kind == 'image' else {'json-chat?': 'json', 'zip': 'chat export', 'binary': 'other'}.get(kind, kind),
            'search': 'by name' if kind in ('image', 'binary') else 'by name and text',
            'already': held, 'earlier_revisions': earlier,
            'use': {'chat': True, 'only_model': a['model'], 'packets': False, 'pinned': False, 'drive_copy': False, 'described': False},
            'retention': RETENTION}


def import_staged(lib, staging, stage, action, authorize):
    """Import what is staged, when it is exactly what `action` says and `authorize` accepts that action. The staged file goes unless the
    answer was 'denied' (it then waits for the decision until it expires, or for discard())."""
    got = staging.get(stage)
    if not got:
        return {'status': 'expired'}
    meta, raw, _ = got
    same = (('source_id', 'id'), ('revision', 'rev'), ('name', 'name'), ('sha256', 'sha256'), ('size', 'size'), ('model', 'model'))
    if not isinstance(action, dict) or any(action.get(k) != meta[m] for k, m in same):
        return {'status': 'invalid', 'why': 'fields'}
    r = import_original(lib, action, raw, authorize)
    if r['status'] != 'denied':
        staging.discard(stage)
    return r


def disconnect(source, lib, staging, machine):
    """Take the PC's access away. Staged files go; imported copies stay, and the answer says so and how many."""
    r = source.unpin(machine)
    staging.clear()
    return {**r, 'kept_in_library': lib.imports_kept('icloud'), 'retention': RETENTION}
