"""Any file into the owner's own chat (web 0.59.13, Dec 27 2026).

The owner asked for his latest resume "in this chat, not by email". The library could only copy a picture, a video or a PDF into the
media store for an email or a post, so the assistant drafted an email, then said it could not, and then wrote a line "MEDIA:m_..."
(the chat system's own prompt teaches that line, for a file path or a web address) and called the file attached.

This sends the file itself, whatever it is: the bytes go out as they are stored, never opened, converted or renamed beyond what a file
name may hold. Four places a file can come from:
    item   a library item (lib_...)                  its original, unsealed when the library is encrypted
    media  a file already in the media store (m_...) checked against its sha256
    file   one the gateway put in the inbox folder: a Google Drive file, or a file the owner sent in the chat
    find   no sending: which files have a name with these words, newest first, and the one that is meant when the words settle it
The destination is not an argument. It is the owner's chat id of this server (broker.OWNER), so there is nobody else a file can go to
and nothing to approve; every file sent is in the activity log. A health-labelled library file goes only when the request comes from the
owner's own chat, never from a packet or a background task. Telegram takes 50 MB from a bot. Standard library only."""
import hashlib
import mimetypes
import os
import re
import threading
import time
import unicodedata

LIMIT = 49_900_000                 # Telegram: 50 MB for a file a bot sends, the form around it included
AGAIN_S = 60                       # the same file twice within a minute is a repeated call, not a second wish
WINDOW_S, PER_WINDOW = 600, 30     # a loop cannot fill the chat
INBOX = re.compile(r'[a-f0-9]{32}\.bin')
DRIVE = re.compile(r'[A-Za-z0-9_-]{10,120}')
LINK = 'https://drive.google.com/open?id='
# Endings a type may have; the first is added when a name has none of them. Types not listed keep the name as it is.
ENDINGS = {
    'application/pdf': ('.pdf',), 'image/jpeg': ('.jpg', '.jpeg', '.jpe', '.jfif'), 'image/png': ('.png',), 'image/gif': ('.gif',),
    'image/webp': ('.webp',), 'image/heic': ('.heic', '.heif'), 'video/mp4': ('.mp4', '.m4v'), 'video/quicktime': ('.mov', '.qt'),
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ('.docx', '.docm', '.dotx'),
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ('.xlsx', '.xlsm', '.xltx'),
    'application/vnd.openxmlformats-officedocument.presentationml.presentation': ('.pptx', '.pptm', '.potx', '.ppsx'),
    'application/msword': ('.doc', '.dot'), 'application/vnd.ms-excel': ('.xls',), 'application/vnd.ms-powerpoint': ('.ppt',),
    'application/zip': ('.zip',), 'message/rfc822': ('.eml',), 'text/csv': ('.csv',), 'text/markdown': ('.md', '.markdown'),
}
ANY_ENDING = re.compile(r'\.(?=[\w-]*[A-Za-z])[A-Za-z0-9_-]{1,14}$')      # .kicad_pcb, .3mf and .7z too; not the .1 of "v2.1"
FROM = {'library': 'From your library, added {date}', 'drive': 'From your Google Drive, last changed {date}', 'chat': 'You sent it here on {date}',
        'workspace': 'I made it on {date}', 'email': 'From an email'}
NO_DATE = {'library': 'From your library', 'drive': 'From your Google Drive', 'chat': 'You sent it here'}
# Words of a request that are not part of a file's name.
STOP = frozenset('a an and any attachment copy current doc document el en file files final from here in la las latest last los me mi mis most my new newest of on our please recent '
                 'send that the this to un una your archivo documento este esta mas reciente ultima ultimo'.split())
# What people call a type: "the budget Excel" is Budget 2027.xlsx. Tried first; when no name of that type fits, the other words decide.
TYPES = {w: tuple(e.split()) for words, e in {
    'excel spreadsheet sheet hoja': 'xlsx xls xlsm csv ods', 'word': 'docx doc docm rtf odt', 'powerpoint slides slide deck presentation presentacion diapositivas': 'pptx ppt pptm key odp',
    'photo picture image foto imagen screenshot': 'jpg jpeg png heic webp gif', 'video film movie clip pelicula': 'mp4 mov m4v webm mkv avi', 'audio song recording cancion grabacion': 'mp3 m4a wav ogg flac aac',
    'archive zip comprimido': 'zip tar tgz gz 7z rar', 'drawing cad dibujo plano': 'dwg dxf step stp sldprt slddrw stl iges igs 3dm f3d pdf'}.items() for w in words.split()}
NEWEST = re.compile(r'\b(?:latest|newest|last|most recent|current|ultim[oa]|mas reciente)\b')


class ChatFileError(ValueError):
    pass


def plain(text):
    """Lower case, no accents, everything but letters and digits a space: the same rule as docread.mjs norm()."""
    t = unicodedata.normalize('NFKD', str(text or '').lower())
    return re.sub(r'[^a-z0-9]+', ' ', ''.join(c for c in t if not '\u0300' <= c <= '\u036f')).strip()


def file_name(name, mime=''):
    """A name Telegram shows and every computer can save: the file's own, without path, quotes or control characters, with the ending
    its type has when the name lacks one (a library title such as "Q1 vendor comparison")."""
    n = os.path.basename(str(name or '').replace('\\', '/'))
    n = re.sub(r'\s+', ' ', re.sub(r'[\x00-\x1f\x7f"<>|:*?\u200e\u200f\u202a-\u202e\u2066-\u2069]', ' ', n)).strip(' .') or 'file'
    ends = ENDINGS.get((mime or '').split(';')[0].strip().lower())
    ending = '' if (n.lower().endswith(ends) if ends else ANY_ENDING.search(n)) else ends[0] if ends else '.txt' if str(mime).startswith('text/') else ''
    if len(n) + len(ending) > 120:
        stem, ext = os.path.splitext(n)
        n = stem[:120 - len(ext) - len(ending)].rstrip() + ext if len(ext) <= 15 else n[:120 - len(ending)]
    return n + ending


def file_mime(name, mime=''):
    m = (mime or '').split(';')[0].strip().lower()
    if m and m != 'application/octet-stream' and re.fullmatch(r'[a-z0-9.+-]+/[a-z0-9.+-]+', m):
        return m
    return mimetypes.guess_type(name)[0] or 'application/octet-stream'


def size_text(n):
    return '%.1f MB' % (n / 1048576) if n >= 1048576 else '%d KB' % max(1, round(n / 1024))


def caption(source, date=''):
    date = date if re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(date or '')) else ''
    return (FROM.get(source, '') if date or source == 'email' else NO_DATE.get(source, '')).replace('{date}', date)


def form(fields, name, data, mime):
    """The upload as a list of byte pieces and its length: the file is not copied again for the request (a small server, a 50 MB file)."""
    b = os.urandom(16).hex()
    head = ''.join('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (b, k, v) for k, v in fields)
    head += '--%s\r\nContent-Disposition: form-data; name="document"; filename="%s"\r\nContent-Type: %s\r\n\r\n' % (b, name, mime)
    pieces = [head.encode('utf-8'), bytes(data), ('\r\n--%s--\r\n' % b).encode()]
    return pieces, sum(map(len, pieces)), 'multipart/form-data; boundary=' + b


class Unconfirmed(RuntimeError):
    """The upload went out and no answer came back: the file may be in the chat."""


class ChatFiles:
    """send(data, name, caption, mime) puts one file in the owner's chat. library(), media() give the stores; log(entry) the activity log."""

    def __init__(self, send, library, media, inbox, log=lambda e: None, now=time.time):
        self.send, self.library, self.media, self.inbox, self.log, self.now = send, library, media, inbox, log, now
        self.lock, self.sent = threading.Lock(), []          # [(time, sha256)]

    # ---------- which file
    def find(self, words, scope, refs=None, also=None, library=True):
        """Files whose name holds these words, newest first: the library's, and the ones in also ([{file, name, at, size}]: files of the
        chat or of Drive, listed by the plugin). pick: the one that is meant, when the words settle it: a name given exactly, the
        only match, or the newest when the owner said latest."""
        said = [w for w in re.findall(r'[^\W_]+', str(words or '')[:200], re.U) if plain(w)]
        every = [plain(w) for w in said]
        named = [w for w in every if w not in STOP]
        newest = bool(NEWEST.search(plain(words)))
        if not every:
            raise ChatFileError('Give words from the file\'s name.')
        rows = []
        if library:
            lib = self.library()
            ok = lib.allowed(scope, refs)
            linked = set()
            with lib.db() as db:
                for r in db.execute('SELECT id, title, mime, bytes, created, origin_ref FROM items ORDER BY created DESC').fetchall():
                    # A copy kept when a Drive file went into the chat is that day's version: the file meant is the one in Drive, as it is now.
                    live = LINK + r['origin_ref'][6:] if str(r['origin_ref'] or '').startswith('drive:') else None
                    if r['id'] in ok and live not in linked:
                        rows.append({'file': live or r['id'], 'name': file_name(r['title'], r['mime']), 'at': time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(r['created'])), 'size': r['bytes'] or 0,
                                     'where': 'Google Drive' if live else 'library'})
                    if live:
                        linked.add(live)
        have = {(plain(r['name']), r['size']) for r in rows}
        for x in (also if isinstance(also, list) else [])[:400]:
            if isinstance(x, dict) and isinstance(x.get('file'), str) and isinstance(x.get('name'), str):
                size = x['size'] if isinstance(x.get('size'), int) else 0
                if (plain(x['name']), size) not in have:      # a file sent in the chat is in the library too: once in the list
                    rows.append({'file': x['file'][:600], 'name': x['name'][:200], 'at': str(x.get('at') or '')[:19].replace('T', ' '), 'size': size, 'where': str(x.get('where') or '')[:20]})
        rows.sort(key=lambda r: r['at'], reverse=True)
        whole = ' '.join(every)
        key = lambda r: plain(r['name'])
        stem = lambda r: plain(ANY_ENDING.sub('', r['name']))
        has = lambda r, w: re.search(r'(?:^| )' + w, key(r)) or (w in TYPES and key(r).rpartition(' ')[2] in TYPES[w])
        holds = lambda want: [r for r in rows if want and all(has(r, w) for w in want)]
        proper = [w for w in named if w not in TYPES]
        exact = [r for r in rows if whole in (key(r), stem(r))]
        hits = exact or holds(every) or holds(named) or holds(proper) or (rows if newest and not named else [])
        pick = hits[0]['file'] if hits and (len(hits) == 1 or newest) else None
        return {'pick': pick, 'total': len(hits), 'words': [w for w in said if plain(w) in proper] or [w for w in said if plain(w) in named] or said,
                'files': [{'file': r['file'], 'name': r['name'], 'date': r['at'][:10], 'size': size_text(r['size']) if r['size'] else '', 'where': r['where']} for r in hits[:12]]}

    def pick(self, a, scope, refs, direct):
        """(bytes, name, mime, where it is from, its date)"""
        given = [k for k in ('item', 'media', 'file') if a.get(k)]
        if len(given) != 1:
            raise ChatFileError('Give one file.')
        if a.get('item'):
            lib, iid = self.library(), a['item']
            if iid not in lib.allowed(scope, refs):
                raise ChatFileError('That library item does not exist, or the owner has not shared it with this conversation (Library tab).')
            if lib.item(iid)['labels'] and not direct:
                raise ChatFileError('This file is labelled as health information: it goes into the chat only when the owner asks for it there.')
            data, it = lib.original_bytes(iid)
            if hashlib.sha256(data).hexdigest() != it['sha256']:
                raise ChatFileError('The stored original of "%s" does not match its record, so it was not sent.' % it['title'][:80])
            return data, it['title'], it.get('mime') or '', 'library', it.get('added') or ''
        if a.get('media'):
            store = self.media()
            m = store.meta(a['media'])
            return store.read_verified(m), m['name'], m['mime'], {'library': 'library', 'drive': 'drive', 'email': 'email'}.get(m.get('source'), ''), ''
        name = a['file']
        if not isinstance(name, str) or not INBOX.fullmatch(name):
            raise ChatFileError('Unknown inbox file.')
        path = self.inbox() / name
        try:
            if path.is_symlink() or not path.is_file():
                raise ChatFileError('That file did not reach the server. Try again.')
            if path.stat().st_size > LIMIT:
                raise ChatFileError(TOO_BIG % size_text(path.stat().st_size))
            data = path.read_bytes()
        finally:
            try:
                path.unlink()
            except OSError:
                pass
        source = a.get('source') if a.get('source') in ('drive', 'chat', 'workspace') else ''
        return data, a.get('name') or 'file', str(a.get('mime') or '')[:120], source, str(a.get('date') or '')[:10]

    # ---------- into the chat
    def call(self, a, scope='chat', refs=None, direct=False):
        if a.get('find') is not None:
            return self.find(a['find'], scope, refs, a.get('also'), a.get('library') is not False)
        data, name, mime, source, date = self.pick(a, scope, refs, direct)
        if not data:
            raise ChatFileError('That file is empty, so there is nothing to send.')
        if len(data) > LIMIT:
            raise ChatFileError(TOO_BIG % size_text(len(data)))
        name = file_name(name, mime)
        sha, now = hashlib.sha256(data).hexdigest(), self.now()
        with self.lock:
            self.sent = [(t, s) for t, s in self.sent if now - t < WINDOW_S]
            if any(s == sha and now - t < AGAIN_S for t, s in self.sent):
                return {'sent': True, 'already': True, 'name': name, 'size': size_text(len(data)), 'note': 'This file went into the chat less than a minute ago and is there. It was not sent twice.'}
            if len(self.sent) >= PER_WINDOW:
                raise ChatFileError('%d files went into the chat in the last ten minutes. Wait a little, or send several files as one .zip.' % PER_WINDOW)
            self.sent.append((now, sha))
        try:
            self.send(data, name, caption(source, date), file_mime(name, mime))
        except Unconfirmed:
            self.note(name, len(data), sha, 'uncertain')
            return {'sent': 'unknown', 'name': name, 'note': 'Telegram did not confirm in time. The file may be in the chat already: ask the owner to look, and do not send it again unless they say it is missing.'}
        except Exception as e:
            with self.lock:
                self.sent = [x for x in self.sent if x != (now, sha)]
            raise ChatFileError('Not sent: %s' % (str(e)[:200] or 'Telegram did not take the file.'))
        self.note(name, len(data), sha, 'completed')
        kept = self.keep(data, name, source, a.get('drive_id'))
        return {'sent': True, **kept, 'where': 'the owner\'s Telegram chat', 'name': name, 'size': size_text(len(data)),
                'note': 'The file itself is in the chat now. Say so in one short line. Offer no email and write no MEDIA: line.'
                        + (' It is also in the library on the dashboard.' if kept.get('library') else '')}

    def keep(self, data, name, source, drive_id=None):
        """The owner wants the same file on the dashboard too (Library tab: Download, Send to chat). A library file is there already; a
        copy of one from Google Drive, an email or this chat goes in now, while saving files is on (/library auto) and it is not over
        the library's 25 MB. A document the assistant made follows its own switch (/library outputs)."""
        if source == 'library':
            return {'library': True}
        try:
            lib = self.library()
            if source == 'workspace':
                it = lib.save_output(data, name, name) if lib.settings().get('outputs') else None
            else:
                it = lib.capture(data, name, source={'drive': 'drive', 'email': 'email'}.get(source, 'telegram'), 
                                 origin_ref='drive:' + drive_id if source == 'drive' and isinstance(drive_id, str) and DRIVE.fullmatch(drive_id) else 'chatfile', a={'mirror': False} if source == 'drive' else None) \
                    if lib.settings().get('auto') else None
            return {'library': it['id']} if it else {'library': False}
        except Exception as e:
            return {'library': False, 'library_note': str(e)[:160] if isinstance(e, ValueError) else 'The library could not keep a copy.'}

    def note(self, name, size, sha, status):
        try:
            self.log({'key': 'chatfile-%s-%d' % (sha[:12], int(self.now())), 'kind': 'other', 'title': 'File sent into the chat: ' + name[:150], 'status': status,
                      'details': '%s, sha256 %s. Only to the owner\'s own chat.' % (size_text(size), sha[:16])})
        except Exception:
            pass


TOO_BIG = 'This file is %s. Telegram takes files of up to 50 MB from an assistant, so it cannot go into the chat.'
