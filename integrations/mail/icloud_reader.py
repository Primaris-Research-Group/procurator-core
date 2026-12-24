"""Read-only, folder-bound iCloud browsing with UID pagination and safe search."""
import base64
import datetime
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr
import hashlib
import imaplib
import json
import sys
from html.parser import HTMLParser
import re
from icloud_mail import ICloudMailbox

MAX_PAGE = 50
BODY_BYTES = 131072
# 0.58.5 hotfix 4 (Dec 21, T-147): reading one message fetched only its first BODY_BYTES, cut the text at 20,000 characters and
# called every read an excerpt, so a task could never quote a long attorney thread in full. A read now fetches the whole message
# up to READ_BYTES (anything bigger is attachments, which have their own reader) and returns the text in pages of BODY_PAGE
# characters with offset / next_offset; body_complete says when the whole text has been returned.
READ_BYTES = 8 * 1048576
BODY_PAGE = 20000
# 0.9.3: attachments are read from whole emails up to this size, one attachment up to MAX_ATTACHMENT_BYTES.
MAX_MESSAGE_BYTES = 30 * 1048576
MAX_ATTACHMENT_BYTES = 20 * 1048576
MAX_ATTACHMENTS = 30


def uid(value):
    if not isinstance(value, str) or not re.fullmatch(r'[1-9][0-9]{0,9}', value) or int(value) > 4294967295:
        raise ValueError('Use a message UID or mailbox identity returned by the same folder listing.')
    return value


def search_text(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 200 or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError('Search text must be 1–200 visible characters without line breaks.')
    return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'


def criteria(filters, before_uid=None):
    allowed = {'from', 'to', 'cc', 'subject', 'text', 'since', 'before', 'unread', 'flagged'}
    if not isinstance(filters, dict) or set(filters)-allowed:
        raise ValueError('Unsupported iCloud search filter.')
    terms = []
    for key in ('from', 'to', 'cc', 'subject', 'text'):
        if key in filters:
            terms += [key.upper(), search_text(filters[key])]
    for key in ('since', 'before'):
        if key in filters:
            value = filters[key]
            if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
                raise ValueError('Use YYYY-MM-DD for received-date filters.')
            day = datetime.date.fromisoformat(value)
            months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']
            terms += [key.upper(), f'{day.day:02d}-{months[day.month-1]}-{day.year:04d}']
    if 'unread' in filters:
        if type(filters['unread']) is not bool:
            raise ValueError('Unread must be true or false.')
        terms.append('UNSEEN' if filters['unread'] else 'SEEN')
    if 'flagged' in filters:
        if type(filters['flagged']) is not bool:
            raise ValueError('Flagged must be true or false.')
        terms.append('FLAGGED' if filters['flagged'] else 'UNFLAGGED')
    if before_uid is not None:
        uid(before_uid)
        if int(before_uid) == 1:
            return None
        terms += ['UID', f'1:{int(before_uid)-1}']
    return terms or ['ALL']


def server_said(error):
    """0.56.3: what the mail server answered to a refused search, safe to show and to log: no addresses, one line, 100 characters."""
    text = str(error)
    text = re.sub(r"\[?b['\"]", '', text).replace("']", '').replace('\"]', '')
    text = re.sub(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', '[address]', text)
    return ' '.join(text.split())[:100] or 'no reason given'


def relaxed(terms):
    """A search by sender or recipient that the server refused, as a search of the message text for the same words; None when
    the search has no such term. (Dec 6: iCloud refused two searches by sender address and the reply could only say 'refused'.)"""
    if not terms or not any(t in ('FROM', 'TO', 'CC') for t in terms):
        return None
    out, i, changed = [], 0, False
    while i < len(terms):
        if terms[i] in ('FROM', 'TO', 'CC') and i + 1 < len(terms):
            out += ['TEXT', terms[i + 1]]; i += 2; changed = True
        else:
            out.append(terms[i]); i += 1
    return out if changed else None


def display_name(wire):
    value = wire.decode('ascii', errors='replace')
    if value.startswith('"') and value.endswith('"'):
        value = re.sub(r'\\(.)', r'\1', value[1:-1])
    def decode(match):
        if not match[1]:
            return '&'
        try:
            raw = match[1].replace(',', '/')
            return base64.b64decode(raw+'='*((-len(raw)) % 4)).decode('utf-16-be')
        except (ValueError, UnicodeError):
            return match[0]
    return re.sub(r'&([^-]*)-', decode, value)[:200]


class PlainHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = 0
        self.parts = []
    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.hidden += 1
        if tag in ('p', 'br', 'div', 'li') and not self.hidden:
            self.parts.append('\n')
    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self.hidden = max(0, self.hidden-1)
    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


class LinkHTML(HTMLParser):
    """0.38.0 (open a page from an email): every <a href> with its visible text (and the alt text of an image inside it)."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = 0
        self.current = None
        self.links = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ('script', 'style'):
            self.hidden += 1
        elif tag == 'a':
            self.current = {'url': (a.get('href') or '').strip(), 'text': []}
        elif tag == 'img' and self.current is not None and a.get('alt'):
            self.current['text'].append(a['alt'])
    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self.hidden = max(0, self.hidden-1)
        elif tag == 'a' and self.current is not None:
            self.links.append((self.current['url'], ' '.join(' '.join(self.current['text']).split())[:120]))
            self.current = None
    def handle_data(self, data):
        if self.current is not None and not self.hidden:
            self.current['text'].append(data)


def part_text(part):
    """One text part as text: decoded whatever its charset label says, HTML turned to text."""
    try:
        content = str(part.get_content())
    except (LookupError, UnicodeError, ValueError):
        content = (part.get_payload(decode=True) or b'').decode('utf-8', errors='replace')
    if part.get_content_type() == 'text/html':
        parser = PlainHTML()
        parser.feed(content)
        content = ''.join(parser.parts)
    return content


def inline_texts(message):
    """Dec 23: Mail on the iPhone writes "text, picture, more text" as three parts side by side. Only the first is the body in MIME
    terms, so the rest was never shown and went along in a forward as a file called "attachment". These are those further text
    parts: plain text, beside the body, with no file name and not marked as an attachment."""
    if message.get_content_type() != 'multipart/mixed':
        return []
    body = message.get_body(preferencelist=('plain', 'html'))
    out = []
    for part in message.iter_parts():
        if part is body or part.is_multipart():
            continue
        if part.get_content_type() == 'text/plain' and not part.get_filename() and part.get_content_disposition() != 'attachment':
            out.append(part)
    return out


def message_text(message):
    """All the text a person reading the message sees: the body and any text placed after a picture or file. None when there is none."""
    body = message.get_body(preferencelist=('plain', 'html'))
    if body is None:
        return None
    text = part_text(body)
    for part in inline_texts(message):
        more = part_text(part)
        if more.strip():
            text = text.rstrip('\r\n') + '\n\n' + more
    return text


def clean_name(name, fallback='attachment'):
    """A file name as a mail app would show it: no folders, no control characters."""
    name = ''.join(ch for ch in str(name or '') if ch.isprintable()).replace('/', '_').replace('\\', '_').strip().lstrip('.').strip()
    return name[:200] or fallback


PLAIN_URL = re.compile(r'https?://[^\s<>"\')\]]+')
MAX_LINKS = 60


def message_links(message):
    """[{'url', 'text'}] for every http(s) link in a message's HTML and plain-text parts, in order, without duplicates."""
    out, index = [], {}
    for part in message.walk():
        ctype = part.get_content_type()
        if part.is_multipart() or part.get_content_disposition() == 'attachment' or ctype not in ('text/html', 'text/plain'):
            continue
        try:
            content = str(part.get_content())
        except (LookupError, UnicodeError):
            content = (part.get_payload(decode=True) or b'').decode('utf-8', errors='replace')
        if ctype == 'text/html':
            parser = LinkHTML()
            parser.feed(content)
            pairs = parser.links
        else:
            pairs = [(m.group(0).rstrip('.,;:!?'), '') for m in PLAIN_URL.finditer(content)]
        for url, text in pairs:
            if not re.match(r'(?i)https?://[^/\s]', url) or len(url) > 4000:
                continue
            if url in index:
                if text and not out[index[url]]['text']:
                    out[index[url]]['text'] = text
                continue
            index[url] = len(out)
            out.append({'url': url, 'text': text})
            if len(out) >= MAX_LINKS:
                return out
    return out


def fetched_messages(chunks, requested):
    """UID can precede or follow a literal. Never confuse sequence numbers with UIDs."""
    groups = []
    metadata, bodies = [], []
    def finish():
        if bodies:
            groups.append((b' '.join(metadata), b''.join(bodies)))
    for item in chunks:
        if isinstance(item, tuple) and isinstance(item[0], bytes) and isinstance(item[1], bytes):
            if bodies and re.match(rb'^\d+\s+\(', item[0]):
                finish()
                metadata, bodies = [], []
            metadata.append(item[0])
            bodies.append(item[1])
        elif isinstance(item, bytes):
            metadata.append(item)
    finish()
    output = {}
    for meta, raw in groups:
        values = re.findall(rb'\bUID (\d+)\b', meta)
        if len(values) != 1:
            raise RuntimeError('The mail server did not return one unambiguous UID for a message.')
        identifier = values[0].decode('ascii')
        if identifier not in requested or identifier in output:
            raise RuntimeError('The mail server returned an unexpected message identity.')
        output[identifier] = (raw, b'\\Seen' not in meta, b'\\Flagged' in meta)
    return output


class ICloudReader(ICloudMailbox):
    tools = 'icloud'          # which tools the hints name (0.59.2: a Gmail, Yahoo or AOL mailbox was sent to the iCloud ones)

    @staticmethod
    def inventory(client):
        ok, rows = client.list()
        if ok != 'OK':
            raise RuntimeError('iCloud folders could not be listed.')
        result = {}
        for row in rows:
            if not isinstance(row, bytes):
                continue
            match = re.fullmatch(rb'\(([^)]*)\)\s+(?:"(?:\\.|[^"\\])*"|NIL)\s+(.+)', row)
            if not match:
                continue
            flags, wire = match.groups()
            if b'\\noselect' in flags.lower().split() or len(wire) > 1024 or b'\r' in wire or b'\n' in wire:
                continue
            label = display_name(wire)
            identifier = 'inbox' if label.upper() == 'INBOX' else 'f_'+hashlib.sha256(wire).hexdigest()[:16]
            if identifier in result:
                raise RuntimeError('Ambiguous iCloud folder identity.')
            result[identifier] = {'wire': wire, 'name': label}
        return result

    def folders(self, limit=100, offset=0):
        if type(limit) is not int or not 1 <= limit <= 100 or type(offset) is not int or not 0 <= offset <= 10000:
            raise ValueError('Folder pages use limit 1–100 and a nonnegative offset up to 10000.')
        with self.connect() as client:
            folders = self.inventory(client)
        ordered = sorted(folders.items(), key=lambda x: (x[0] != 'inbox', x[1]['name'].casefold()))
        return {'folders': [{'folder_id': k, 'name': v['name']} for k, v in ordered[offset:offset+limit]],
                'next_offset': offset+limit if len(ordered) > offset+limit else None,
                'total_folders': len(ordered), 'read_only': True}

    def message(self, folder_id, uidvalidity, message_uid):
        """One message, parsed (headers and the bounded body), read-only (BODY.PEEK). 0.38.0."""
        if not isinstance(folder_id, str) or not re.fullmatch(r'inbox|f_[a-f0-9]{16}', folder_id):
            raise ValueError('Use a folder_id returned by mail_icloud_folders.')
        uid(message_uid)
        uid(uidvalidity)
        with self.connect() as client:
            folders = self.inventory(client)
            if folder_id not in folders:
                raise ValueError('That folder is no longer available; refresh the folder list.')
            validity = self.select(client, folders[folder_id]['wire'])
            if uidvalidity != validity:
                raise ValueError('Mailbox UIDVALIDITY changed. Find the message again with mail_icloud_search.')
            ok, chunks = client.uid('fetch', message_uid, f'(UID FLAGS RFC822.SIZE BODY.PEEK[]<0.{BODY_BYTES}>)')
            if ok != 'OK':
                raise RuntimeError('iCloud message read did not complete.')
            fetched = fetched_messages(chunks, {message_uid})
        if message_uid not in fetched:
            raise ValueError('That message is no longer in this folder.')
        raw = fetched[message_uid][0]
        if len(raw) > BODY_BYTES + 4096:
            raise RuntimeError('iCloud returned more content than the requested bound.')
        return BytesParser(policy=policy.default).parsebytes(raw)

    def _whole(self, folder_id, uidvalidity, message_uid):
        """0.9.3 (Nov 22): the whole message (attachments included), read-only, at most MAX_MESSAGE_BYTES."""
        if not isinstance(folder_id, str) or not re.fullmatch(r'inbox|f_[a-f0-9]{16}', folder_id):
            raise ValueError('Use a folder_id returned by mail_icloud_folders.')
        uid(message_uid)
        uid(uidvalidity)
        with self.connect() as client:
            folders = self.inventory(client)
            if folder_id not in folders:
                raise ValueError('That folder is no longer available; refresh the folder list.')
            validity = self.select(client, folders[folder_id]['wire'])
            if uidvalidity != validity:
                raise ValueError('Mailbox UIDVALIDITY changed. Find the message again with mail_icloud_search.')
            ok, rows = client.uid('fetch', message_uid, '(UID RFC822.SIZE)')
            size = re.search(rb'RFC822\.SIZE (\d+)', b' '.join(x if isinstance(x, bytes) else b' '.join(x) for x in rows or [] if x))
            if ok != 'OK' or not size:
                raise ValueError('That message is no longer in this folder.')
            if int(size.group(1)) > MAX_MESSAGE_BYTES:
                raise ValueError('This email is %d MB; attachments are read from emails up to %d MB.' % (int(size.group(1)) // 1048576, MAX_MESSAGE_BYTES // 1048576))
            ok, chunks = client.uid('fetch', message_uid, '(UID FLAGS BODY.PEEK[])')
            if ok != 'OK':
                raise RuntimeError('iCloud message read did not complete.')
            fetched = fetched_messages(chunks, {message_uid})
        if message_uid not in fetched:
            raise ValueError('That message is no longer in this folder.')
        return BytesParser(policy=policy.default).parsebytes(fetched[message_uid][0])

    @staticmethod
    def _parts(message):
        out = []
        text = {id(p) for p in inline_texts(message)}        # shown as text (message_text), so not files
        for part in message.iter_attachments():
            if id(part) in text:
                continue
            if part.get_content_maintype() == 'message':
                # Dec 23: an email attached to the email was left out, so it could be neither read nor forwarded. It is a .eml file.
                inner = part.get_payload()
                inner = inner[0] if isinstance(inner, list) and inner else None
                try:
                    data = inner.as_bytes() if inner is not None else b''
                except Exception:
                    data = b''
                if not data:
                    continue
                name = clean_name(part.get_filename() or ' '.join(str(inner.get('subject') or 'Attached message').split())[:80])
                out.append((part, name if name.lower().endswith('.eml') else name + '.eml', 'message/rfc822', data))
                continue
            if part.is_multipart():
                continue
            data = part.get_payload(decode=True) or b''
            out.append((part, clean_name(part.get_filename(), 'attachment.' + part.get_content_subtype()), part.get_content_type()[:100], data))
        return out[:MAX_ATTACHMENTS]

    def attachments(self, folder_id, uidvalidity, message_uid):
        """The attachments of one email: index (1..n), file name, type and size. Nothing is downloaded to disk."""
        message = self._whole(folder_id, uidvalidity, message_uid)
        return {'uid': message_uid, 'folder_id': folder_id, 'uidvalidity': uidvalidity,
                **{k: str(message.get(k, ''))[:(300 if k == 'subject' else 250)] for k in ('from', 'subject', 'date')},
                'attachments': [{'index': i + 1, 'filename': name, 'content_type': ctype, 'size': len(data)}
                                for i, (part, name, ctype, data) in enumerate(self._parts(message))]}

    def attachment(self, folder_id, uidvalidity, message_uid, index):
        """One attachment's bytes, for the document reader (0.9.3). index from attachments()."""
        if type(index) is not int or not 1 <= index <= MAX_ATTACHMENTS:
            raise ValueError('index is the attachment number from mail_icloud_attachments (1, 2, ...).')
        parts = self._parts(self._whole(folder_id, uidvalidity, message_uid))
        if index > len(parts):
            raise ValueError('That email has %d attachment(s).' % len(parts))
        part, name, ctype, data = parts[index - 1]
        if len(data) > MAX_ATTACHMENT_BYTES:
            raise ValueError('That attachment is %d MB; the reader takes files up to %d MB.' % (len(data) // 1048576, MAX_ATTACHMENT_BYTES // 1048576))
        return {'filename': name, 'content_type': ctype, 'size': len(data), 'data': data}

    def links(self, folder_id, uidvalidity, message_uid):
        """0.38.0 (Nov 16): the links of one message with the sender's address and the receiving server's authentication
        results, so the browser service can open a page straight from the email after checking who sent it."""
        message = self.message(folder_id, uidvalidity, message_uid)
        address = parseaddr(str(message.get('from', '')))[1].strip().lower()
        auth = [' '.join(str(v).split())[:1500] for v in (message.get_all('Authentication-Results') or [])][:8]
        return {'uid': message_uid, 'folder_id': folder_id, 'uidvalidity': uidvalidity,
                **{k: str(message.get(k, ''))[:(300 if k == 'subject' else 250)] for k in ('from', 'subject', 'date', 'message-id')},
                'from_address': address[:250], 'authentication_results': auth, 'links': message_links(message)}

    def whole_text(self, record, message, offset, whole):
        """The text of one parsed message, a page at a time, into its record. 0.59.2: on its own, for IMAP and for a Gmail read with the
        Google sign-in (gmail_reader.py)."""
        # 0.58.5 hotfix 6 (T-150): one message read in full carries Cc and the whole address lines (they were cut at 250
        # characters, and Cc was missing), so a verbatim record of it is complete.
        for k in ('from', 'to', 'cc'):
            value = str(message.get(k, '') or '')[:4000]
            if value or k != 'cc':
                record[k] = value
        content = message_text(message)
        if content is None:
            content = '(No readable body in this message.)'
        total = len(content)
        if offset > total:
            raise ValueError('offset %d is past the end of this message text (%d characters).' % (offset, total))
        record.update(body=content[offset:offset + BODY_PAGE], body_offset=offset, body_chars=total, attachments_downloaded=False)
        # 0.9.3: attachments can be read now (mail_icloud_attachments, then mail_icloud_attachment_read).
        names = [name[:120] for _, name, _, _ in self._parts(message)][:10]
        if names or message.get_content_type() == 'multipart/mixed':
            record.update(attachments_seen=names, attachments_hint='List them with mail_%s_attachments (same %sfolder_id, uidvalidity, uid) and read one with mail_%s_attachment_read.' % (self.tools, 'mailbox, ' if self.tools == 'imap' else '', self.tools))
        while len(json.dumps(record).encode()) > 60000 and len(record['body']) > 1000:
            record['body'] = record['body'][:int(len(record['body'])*0.8)]   # the rest comes with next_offset
        end = offset + len(record['body'])
        record['next_offset'] = end if end < total else None
        record['body_complete'] = whole and end >= total
        record['excerpt_only'] = not record['body_complete']
        if record['next_offset'] is not None:
            record['how_to_continue'] = ('More text follows: read again with offset=%d (same uid, uidvalidity and folder_id) '
                                         'until body_complete is true.' % end)
        elif not whole:
            record['how_to_continue'] = ('This email is larger than %d MB (attachments); its text was read from the first %d MB. '
                                         'Read the attachments with the attachment tools.' % (READ_BYTES // 1048576, READ_BYTES // 1048576))

    def browse(self, folder_id='inbox', limit=25, before_uid=None, uidvalidity=None, filters=None, message_uid=None, offset=0):
        if not isinstance(folder_id, str) or not re.fullmatch(r'inbox|f_[a-f0-9]{16}', folder_id):
            raise ValueError('Use a folder_id returned by mail_icloud_folders.')
        if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
            raise ValueError('Use 1–50 messages per page; follow next_before_uid for older mail.')
        filters = {} if filters is None else filters
        terms = criteria(filters, before_uid)
        if before_uid is not None or message_uid is not None:
            uid(uidvalidity)
        if message_uid is not None:
            uid(message_uid)
        if type(offset) is not int or not 0 <= offset <= 10000000:
            raise ValueError('offset is the text position to continue from (next_offset of the previous read).')
        with self.connect() as client:
            folders = self.inventory(client)
            if folder_id not in folders:
                raise ValueError('That folder is no longer available; refresh the folder list.')
            folder = folders[folder_id]
            validity = self.select(client, folder['wire'])
            if uidvalidity is not None and uidvalidity != validity:
                raise ValueError('Mailbox UIDVALIDITY changed. Start a fresh page in this folder.')
            search_note = None
            if message_uid is None:
                charset = ['CHARSET', 'UTF-8'] if any(not s.isascii() for s in (terms or [])) else []
                if terms is None:
                    matches = []
                else:
                    # 0.56.3 (Dec 6): a refused search says what the server answered, and a search by sender or recipient is
                    # tried once more as a search of the message text before giving up.
                    def run(t):
                        try:
                            ok, found = client.uid('search', *charset, *(s.encode('utf-8') for s in t))
                            return (ok, found, None) if ok == 'OK' else (ok, found, server_said(found[0] if found else ok))
                        except imaplib.IMAP4.abort:
                            raise
                        except imaplib.IMAP4.error as e:
                            return 'BAD', None, server_said(e)
                    ok, found, refused = run(terms)
                    if ok != 'OK':
                        alt = relaxed(terms)
                        sys.stderr.write('[procurator-mail] icloud search refused: %s%s\n' % (refused, '; trying the message text instead' if alt else ''))
                        if alt:
                            ok, found, again = run(alt)
                            if ok == 'OK':
                                search_note = ('iCloud refused the search by sender or recipient (%s), so the message text was searched for the same words. '
                                               'The list may include messages that only mention them.' % refused)
                        if ok != 'OK':
                            raise RuntimeError('iCloud refused this search (%s). Try one filter at a time, or a word from the subject.' % refused)
                    # 0.58.5 hotfix 4 (Dec 21, T-147): when nothing matches, iCloud sends no SEARCH line and imaplib answers [None].
                    # That was taken for a broken answer, so every search of a folder without a match (Archive, Junk) and every
                    # listing of an empty folder failed. No line means no matches; several lines are one answer.
                    lines = [x for x in (found or []) if x is not None]
                    if any(not isinstance(x, bytes) for x in lines) or sum(len(x) for x in lines) > 8000000:
                        raise RuntimeError('iCloud returned an invalid or oversized UID search.')
                    matches = sorted({uid(x.decode('ascii')) for line in lines for x in line.split()}, key=int, reverse=True)
                    if before_uid is not None:
                        matches = [x for x in matches if int(x) < int(before_uid)]
                identifiers = matches[:limit]
                more = len(matches) > limit
            else:
                identifiers, more = [message_uid], False
            output, consumed, output_bytes = [], [], 0
            if identifiers:
                body = f'BODY.PEEK[]<0.{READ_BYTES}>' if message_uid else 'BODY.PEEK[HEADER.FIELDS (FROM TO SUBJECT DATE MESSAGE-ID)]<0.4096>'
                ok, chunks = client.uid('fetch', ','.join(identifiers), f'(UID FLAGS RFC822.SIZE {body})')
                if ok != 'OK':
                    raise RuntimeError('iCloud message read did not complete.')
                fetched = fetched_messages(chunks, set(identifiers))
                for identifier in identifiers:
                    if identifier not in fetched:
                        consumed.append(identifier)
                        continue  # The message may have been removed concurrently; never substitute another UID.
                    raw, unread, flagged = fetched[identifier]
                    if len(raw) > (READ_BYTES if message_uid else 4096)+4096:
                        raise RuntimeError('iCloud returned more content than the requested bound.')
                    message = BytesParser(policy=policy.default).parsebytes(raw)
                    record = {'uid': identifier, 'unread': unread, 'flagged': flagged,
                              **{k: str(message.get(k, ''))[:(300 if k == 'subject' else 250)] for k in ('from', 'to', 'subject', 'date', 'message-id')}}
                    if message_uid:
                        self.whole_text(record, message, offset, len(raw) < READ_BYTES)     # a partial fetch shorter than asked for is the whole message
                    size = len(json.dumps(record).encode())
                    if output and output_bytes+size > 65000:
                        more = True
                        break
                    output.append(record)
                    consumed.append(identifier)
                    output_bytes += size
            return {'folder_id': folder_id, 'folder_name': folder['name'], 'uidvalidity': validity,
                    'untrusted_email_data': output, 'next_before_uid': consumed[-1] if more and consumed else None,
                    'has_more': more, 'filters': filters, 'read_only': True, **({'search_note': search_note} if search_note else {}),
                    'pagination_note': 'Keep folder_id, uidvalidity and filters unchanged when following next_before_uid. Newer arrivals will not shift older UID pages.'}
