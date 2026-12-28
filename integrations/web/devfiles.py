"""Developer files (0.59.8, Dec 26 2026): source code in any common encoding, and archives read file by file.

The owner sends build material in the chat: a script, a page, a .zip of a project. Until now a text file was kept only when
it was UTF-8, and an archive that was not a chat export was stored unopened. This module reads both, for the library
(library.py) and for owner_file_read (docread.py). Standard library only.

  text_of(raw)              the text of a file that is text (UTF-8, a byte order mark, or a Windows/Latin code page), else None
  archive_kind(raw, name)   'zip' or 'tar' (also .tar.gz, .tgz, .tar.bz2, .tar.xz), else None
  read_archive(raw, name)   what the archive holds: every entry listed, the text files read

Nothing is ever written to disk or run, so a path inside an archive is only a label; it is cleaned before it is shown.
An archive is opened within fixed limits (entries, bytes per file, bytes in all, and how far it may expand), and what was
left unread is said in the listing rather than dropped silently. Files that look like keys or passwords are listed, never
read: the library's text is searched and quoted, and a key has no business there.
"""
import io
import re
import tarfile
import zipfile

MAX_ENTRIES = 5000                    # entries looked at; more than this and the archive is kept unopened
LIST_MAX = 1500                       # lines in the contents list
READ_FILES = 600                      # text files read
FILE_MAX = 400 * 1024                 # bytes read of one file (a longer text file is read up to here and marked)
TEXT_TOTAL = 12 * 1024 * 1024         # bytes of text read from one archive
EXPANDED_MAX = 500 * 1024 * 1024      # what the archive says it unpacks to; more and it is kept unopened
SKIP_DIRS = ('.git', 'node_modules', '__pycache__', '.venv', 'venv', '.idea', '.vscode', '__MACOSX', '.svn', '.hg', '.tox', '.mypy_cache', '.pytest_cache')
SECRET_FILE = re.compile(r'(^|/)(\.env(\.[^/]*)?|[^/]*\.pem|[^/]*\.key|[^/]*\.p12|[^/]*\.pfx|[^/]*\.jks|[^/]*\.keystore|id_rsa[^/]*|id_ed25519[^/]*|id_ecdsa[^/]*'
                         r'|\.npmrc|\.pypirc|\.netrc|\.htpasswd|credentials[^/]*\.json|[^/]*service[-_]account[^/]*\.json|secrets?\.(json|ya?ml|toml|env)|wp-config\.php)$', re.I)
NESTED = ('.zip', '.tar', '.tgz', '.gz', '.bz2', '.xz', '.7z', '.rar', '.jar', '.war', '.whl', '.phar')
TAR_NAMES = ('.tar', '.tar.gz', '.tgz', '.tar.bz2', '.tbz2', '.tar.xz', '.txz')


class ArchiveError(ValueError):
    """Why an archive was not opened, in words the owner can read."""


def text_of(raw):
    """The text of bytes that are a text file, else None. UTF-8 first (with or without a byte order mark), then UTF-16 and
    UTF-32 by their byte order marks, then a Windows code page for older source files (PHP, HTML, CSV from Excel). Bytes
    with a NUL, with more than a trace of control characters, or mostly outside plain ASCII, are not text."""
    if not raw:
        return None
    if raw[:3] == b'\xef\xbb\xbf':
        try:
            return raw[3:].decode('utf-8')
        except UnicodeDecodeError:
            return None
    for bom, enc in ((b'\xff\xfe\x00\x00', 'utf-32-le'), (b'\x00\x00\xfe\xff', 'utf-32-be'), (b'\xff\xfe', 'utf-16-le'), (b'\xfe\xff', 'utf-16-be')):
        if raw.startswith(bom):
            try:
                text = raw[len(bom):].decode(enc)
            except UnicodeDecodeError:
                return None
            return None if '\x00' in text else text
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        pass
    if b'\x00' in raw:
        return None
    head = raw[:200000]
    control = sum(1 for b in head if b < 9 or 13 < b < 32 and b != 27 or b == 127)
    high = sum(1 for b in head if b >= 128)
    # Western text has a few accented letters among plain ones; bytes that are mostly high are some other format.
    if control * 200 > len(head) or high * 10 > len(head) * 3:
        return None
    return raw.decode('cp1252', 'replace')


def archive_kind(raw, name=None):
    """'zip' or 'tar' for bytes that are one (decided from the bytes; the name only settles a compressed tar), else None."""
    if raw[:4] in (b'PK\x03\x04', b'PK\x05\x06'):
        return 'zip'
    if raw[257:262] == b'ustar':
        return 'tar'
    n = (name or '').lower()
    if (raw[:2] == b'\x1f\x8b' or raw[:3] == b'BZh' or raw[:6] == b'\xfd7zXZ\x00') and n.endswith(TAR_NAMES):
        return 'tar'
    return None


def clean_path(p):
    """An entry's path as a label: forward slashes, no drive, no leading slash, no '.' or '..' parts, no control characters."""
    p = re.sub(r'[\x00-\x1f\x7f]', '', str(p or '')).replace('\\', '/')
    p = re.sub(r'^[A-Za-z]:', '', p)
    return '/'.join(x for x in p.split('/') if x not in ('', '.', '..'))[:300]


def _size(n):
    return '%d bytes' % n if n < 1024 else '%.1f KB' % (n / 1024) if n < 1048576 else '%.1f MB' % (n / 1048576)


def _skipped_dir(path):
    parts = path.split('/')[:-1]
    return next((d for d in parts if d in SKIP_DIRS), None)


def _zip_entries(raw):
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
        infos = z.infolist()
    except (zipfile.BadZipFile, ValueError, OSError, NotImplementedError):
        raise ArchiveError('The .zip could not be opened (it may be damaged or use a format this server cannot read).')
    if len(infos) > MAX_ENTRIES:
        raise ArchiveError('The archive holds %d entries; archives up to %d are opened.' % (len(infos), MAX_ENTRIES))
    if sum(i.file_size for i in infos) > EXPANDED_MAX:
        raise ArchiveError('The archive unpacks to more than %d MB; it is kept unopened.' % (EXPANDED_MAX // 1048576))

    def reader(info):
        def read(limit):
            with z.open(info) as f:
                return f.read(limit)
        return read
    for i in infos:
        if i.is_dir():
            continue
        mode = (i.external_attr >> 16) & 0o170000
        why = 'a link' if mode == 0o120000 else 'password-protected' if i.flag_bits & 1 else None
        yield clean_path(i.filename), i.file_size, why, reader(i)


def _tar_entries(raw):
    try:
        t = tarfile.open(fileobj=io.BytesIO(raw), mode='r:*')
    except (tarfile.TarError, OSError, EOFError, ValueError):
        raise ArchiveError('The archive could not be opened (it may be damaged or use a format this server cannot read).')
    seen = total = 0
    while True:
        try:
            m = t.next()
        except (tarfile.TarError, OSError, EOFError, ValueError):
            raise ArchiveError('The archive could not be read to its end (it may be damaged).')
        if m is None:
            return
        seen += 1
        total += max(0, m.size)
        # Checked before the next entry is looked for: reaching it means unpacking everything before it.
        if seen > MAX_ENTRIES:
            raise ArchiveError('The archive holds more than %d entries; it is kept unopened.' % MAX_ENTRIES)
        if total > EXPANDED_MAX:
            raise ArchiveError('The archive unpacks to more than %d MB; it is kept unopened.' % (EXPANDED_MAX // 1048576))
        if m.isdir():
            continue
        why = None if m.isfile() else 'a link' if (m.issym() or m.islnk()) else 'not a regular file'

        def read(limit, m=m):
            f = t.extractfile(m)
            return f.read(limit) if f else b''
        yield clean_path(m.name), m.size, why, read


def read_archive(raw, name=None):
    """{'format', 'entries': [{'path', 'bytes', 'part' or None, 'why'}], 'files': [{'path', 'text', 'cut'}], 'counts'}.
    entries: every file, in the archive's order; part = the 1-based number of the text read for it (files[part - 1]), None
    when it was not read and why. Raises ArchiveError when the archive is not opened at all."""
    kind = archive_kind(raw, name)
    if not kind:
        raise ArchiveError('This is not a .zip or .tar archive.')
    entries, files, used, counts = [], [], 0, {'files': 0, 'bytes': 0, 'read': 0, 'not_text': 0, 'secret': 0, 'skipped_dirs': {}, 'over_limit': 0}
    for path, size, why, read in (_zip_entries(raw) if kind == 'zip' else _tar_entries(raw)):
        if not path:
            continue
        counts['files'] += 1
        counts['bytes'] += max(0, size)
        skipped = _skipped_dir(path)
        if skipped:
            counts['skipped_dirs'][skipped] = counts['skipped_dirs'].get(skipped, 0) + 1
            continue
        e = {'path': path, 'bytes': size, 'part': None, 'why': why}
        entries.append(e)
        if why:
            continue
        if SECRET_FILE.search(path):
            e['why'] = 'looks like a key or password file; not read'
            counts['secret'] += 1
            continue
        if path.lower().endswith(NESTED):
            e['why'] = 'an archive inside the archive; not opened'
            continue
        if len(files) >= READ_FILES or used >= TEXT_TOTAL:
            e['why'] = 'not read: the archive has more text than is read at once'
            counts['over_limit'] += 1
            continue
        try:
            data = read(FILE_MAX + 1)
        except Exception:
            e['why'] = 'could not be unpacked'
            continue
        cut = len(data) > FILE_MAX
        text = text_of(data[:FILE_MAX])
        if text is None and cut:
            # a multi-byte character may have been split at the limit
            text = next((t for t in (text_of(data[:FILE_MAX - k]) for k in (1, 2, 3)) if t is not None), None)
        if text is None or not text.strip():
            e['why'] = 'empty' if not data else 'not text'
            counts['not_text'] += bool(data)
            continue
        files.append({'path': path, 'text': text, 'cut': cut})
        used += len(data)
        e['part'] = len(files)
        if cut:
            e['why'] = 'long: the first %s are read' % _size(FILE_MAX)
        counts['read'] += 1
    if not counts['files']:
        raise ArchiveError('The archive is empty.')
    return {'format': kind, 'entries': entries, 'files': files, 'counts': counts}


def summary(info):
    c = info['counts']
    return '%d file%s, %s unpacked; %d read as text' % (c['files'], '' if c['files'] == 1 else 's', _size(c['bytes']), c['read'])


def listing(info, name, how='part'):
    """The contents list: one line per file with the number that reads it. how: 'part' (library_read part N) or 'section'
    (the text follows in this same document under '===== path =====')."""
    c = info['counts']
    out = ['Archive %s (%s): %s.' % (name or 'archive', info['format'], summary(info))]
    if how == 'part':
        out.append('Each file read as text is one part of this item: library_read with this item and the part number shown.')
    else:
        out.append('The text of each file read follows this list, under a line "===== path =====".')
    notes = []
    for d, n in sorted(c['skipped_dirs'].items()):
        notes.append('%s/ (%d file%s) is not listed or read' % (d, n, '' if n == 1 else 's'))
    if c['secret']:
        notes.append('%d file%s that look%s like keys or passwords are listed but not read' % (c['secret'], '' if c['secret'] == 1 else 's', 's' if c['secret'] == 1 else ''))
    if c['over_limit']:
        notes.append('%d more text file%s were not read (the limit is %d files or %d MB of text per archive)' % (c['over_limit'], '' if c['over_limit'] == 1 else 's', READ_FILES, TEXT_TOTAL // 1048576))
    if notes:
        out.append('Note: ' + '; '.join(notes) + '.')
    out.append('')
    for e in info['entries'][:LIST_MAX]:
        mark = ('part %d' % e['part'] if how == 'part' else 'read') if e['part'] else 'not read'
        out.append('%s  [%s; %s%s]' % (e['path'], _size(max(0, e['bytes'])), mark, (': ' + e['why']) if e['why'] and not e['part'] else (', ' + e['why']) if e['why'] else ''))
    if len(info['entries']) > LIST_MAX:
        out.append('... and %d more files not listed here.' % (len(info['entries']) - LIST_MAX))
    return '\n'.join(out)


def as_one_text(info, name, limit=1900000):
    """The archive as one document for owner_file_read: the contents list, then each file's text under its path. limit: the
    characters of file text shown (a document is paged up to offset 2,000,000)."""
    out, used = [listing(info, name, how='section')], 0
    for f in info['files']:
        if used + len(f['text']) > limit:
            out.append('\n===== (the rest is not shown here: the archive has more text than one reading holds; it is in the library, part by part) =====')
            break
        out.append('\n===== %s =====\n%s' % (f['path'], f['text']))
        used += len(f['text'])
    return '\n'.join(out)
