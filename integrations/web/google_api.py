"""Google Calendar, Tasks, Contacts, Drive and Docs with the owner's own "Sign in with Google" (0.59.1).

Until now these needed a separate program (gog) and account files that only the first server had, set up by hand. A new server asked
the owner for the permissions on the panel and then had nothing that used them. This module does the work with the sign-in the panel
already keeps (oauth_store.py), so one sign-in turns everything on and no other program is needed.

It takes the same short list of commands the rest of PROCURATOR already builds for gog, and answers in the same shapes, so the calendar
rules, approvals, checks and tools above it did not change (integrations/mail/google_pim.py, web-plugin/docread.mjs,
google-output/core.cjs). A server that has gog keeps using gog.

What it will not do, whatever it is asked: delete or share a Drive file, empty a trash, send, change or delete mail, or run a command
that is not in COMMANDS below. Since 0.59.2 it reads a Gmail that was connected for reading (mail_*), for the mail service only. Each command says whether it reads or writes, which permission it needs and which door may ask for it:
  'pim'    the mail service, over the owner socket (calendar, tasks, contacts; its own approval rules come first)
  'read'   the assistant's Drive reading tools
  'docs'   the document service (its own workspace rules come first)
Tokens stay in this process: no answer, error or log line carries one.
"""
import datetime as dt
import json
import os
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CAL = 'https://www.googleapis.com/calendar/v3'
TASKS = 'https://tasks.googleapis.com/tasks/v1'
PEOPLE = 'https://people.googleapis.com/v1'
DRIVE = 'https://www.googleapis.com/drive/v3'
UPLOAD = 'https://www.googleapis.com/upload/drive/v3/files'
DOCS = 'https://docs.googleapis.com/v1/documents'
AUTH = 'https://www.googleapis.com/auth/'
FEATURES = {   # feature: (scopes, any one of which is enough; the API to switch on in Google Cloud; its name for the owner)
    'calendar': ((AUTH + 'calendar',), 'calendar-json.googleapis.com', 'Google Calendar'),
    'tasks': ((AUTH + 'tasks',), 'tasks.googleapis.com', 'Google Tasks'),
    'contacts': ((AUTH + 'contacts.readonly', AUTH + 'contacts'), 'people.googleapis.com', 'Google Contacts'),
    'send': ((AUTH + 'gmail.send',), 'gmail.googleapis.com', 'Sending Gmail'),
    'drive': ((AUTH + 'drive',), 'drive.googleapis.com', 'Google Drive'),
    'docs': ((AUTH + 'drive',), 'docs.googleapis.com', 'Google Docs'),
}
GMAIL = 'https://gmail.googleapis.com/gmail/v1/users/me'
# Not one of the six: asked for on its own, for a Gmail without app passwords (accounts.GOOGLE_OAUTH 'purposes').
MAIL = ((AUTH + 'gmail.readonly', AUTH + 'gmail.modify', 'https://mail.google.com/'), 'gmail.googleapis.com', 'Reading Gmail')
MAX_MAIL = 30 * 1024 * 1024
MESSAGE_ID = re.compile(r'[0-9a-f]{8,24}')
LABEL_ID = re.compile(r'[A-Za-z0-9_-]{1,80}')
ACTIONS = ('google_status', 'google_pim', 'google_read', 'google_docs', 'google_docs_info', 'google_test', 'google_mail')
MAX_FILE = 20 * 1024 * 1024
FILE_FIELDS = 'id,name,mimeType,modifiedTime,size,trashed,parents,driveId,webViewLink'
FIELD_LIST = re.compile(r'[A-Za-z,]{2,200}')
FILE_ID = re.compile(r'[A-Za-z0-9_-]{10,120}|root')
INBOX = Path('/run/procurator-web/inbox')
INBOX_NAME = re.compile(r'[a-f0-9]{32}\.bin')
FOLDER = 'application/vnd.google-apps.folder'
DOC = 'application/vnd.google-apps.document'
EXPORT = {'txt': 'text/plain', 'csv': 'text/csv', 'pdf': 'application/pdf', 'png': 'image/png',      # png: a drawing
          'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
          'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
          'pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation'}
SEND_FILE = 50_000_000                  # 0.59.13: a file on its way into the owner's chat (Telegram's limit) may be larger than one that is read
WORKSPACE_NAME = 'PROCURATOR'
GLOBAL_FLAGS = {'--readonly', '--json', '--no-input', '--gmail-no-send', '--force'}


class GoogleError(ValueError):
    """Words the owner can act on. `kind`: reconnect, permission, api_off, not_found, limit, refused, network."""

    def __init__(self, message, kind='refused'):
        super().__init__(message)
        self.kind = kind


def _http(method, url, headers, data=None, timeout=60, limit=MAX_FILE + 1048576):
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(limit + 1)
    except urllib.error.HTTPError as e:
        body = e.read(65536)
        e.close()
        return e.code, body
    except (urllib.error.URLError, TimeoutError, OSError):
        raise GoogleError('This server could not reach Google. Try again shortly.', 'network') from None


def refusal(status, body, feature, write):
    """One of Google's error answers in plain words."""
    try:
        err = json.loads(body or b'{}').get('error') or {}
    except ValueError:
        err = {}
    if not isinstance(err, dict):
        err = {}
    text = json.dumps(err)
    _, api, name = MAIL if feature == 'mail' else FEATURES[feature]
    if feature == 'mail' and 'Mail service not enabled' in text:
        return GoogleError('Gmail is not switched on for this account by the school or company that runs it.', 'refused')
    if status == 401:
        return GoogleError('Google did not accept the sign-in any more. Connect Google again: Settings › Connections › Google.', 'reconnect')
    if 'SERVICE_DISABLED' in text or 'accessNotConfigured' in text:
        return GoogleError('%s is switched off in your Google Cloud project. Switch it on, wait a minute and try again: '
                           'https://console.cloud.google.com/apis/library/%s' % (name, api), 'api_off')
    if 'ACCESS_TOKEN_SCOPE_INSUFFICIENT' in text or 'insufficientPermissions' in text or 'insufficient authentication scopes' in text:
        return permission(feature)
    if 'exportSizeLimitExceeded' in text:
        return GoogleError('Google does not convert a file this large (its limit is 10 MB for the converted file).', 'limit')
    if status == 404:
        return GoogleError('Google says this item was not found (or the account cannot see it).', 'not_found')
    if status == 429 or 'rateLimitExceeded' in text or 'userRateLimitExceeded' in text:
        return GoogleError('Google asked to slow down. Try again in a minute.', 'limit')
    why = re.sub(r'[A-Za-z0-9_-]{40,}', '…', re.sub(r'[^\w .,:()/…-]', '', str(err.get('message') or '')))[:160]
    return GoogleError('%s refused the request (HTTP %s%s).%s' % (name, status, ': ' + why if why else '',
                       ' Check the result before retrying; reuse the same request_id.' if write and status >= 500 else ''))


def permission(feature):
    if feature == 'mail':
        return GoogleError('This account was not connected for reading Gmail. On the dashboard: Settings › Connections › Google, "Read a Gmail with Google sign-in".', 'permission')
    return GoogleError('%s was not ticked when Google was connected. Connect Google again (Settings › Connections › Google) and leave every box ticked.'
                       % FEATURES[feature][2], 'permission')


# ---------------------------------------------------------------- the commands
class Args:
    """A command's words after its name: positions and flags, exactly as declared. An undeclared flag is refused."""

    def __init__(self, words, values=(), switches=(), many=()):
        self.pos, self.v, self.on, self.many = [], {}, set(), {k: [] for k in many}
        i, data = 0, False
        while i < len(words):
            w = words[i]
            if data or not w.startswith('--'):
                self.pos.append(w)
            elif w == '--':
                data = True                          # everything after it is text, even if it starts with a dash
            elif w in switches:
                self.on.add(w)
            elif (w in values or w in self.many) and i + 1 < len(words):
                i += 1
                if w in self.many:
                    self.many[w].append(words[i])
                else:
                    self.v[w] = words[i]
            else:
                raise GoogleError('That Google command is not available on this server.')
            i += 1

    def get(self, k, default=None):
        return self.v.get(k, default)

    def text(self, k):
        """Text built by google_pim.clean(): one space in front of a leading dash is its guard, not the owner's text."""
        s = self.v.get(k)
        return s[1:] if isinstance(s, str) and s.startswith(' -') else s


def q(s):
    return urllib.parse.quote(str(s), safe='')


def zone(name):
    from zoneinfo import ZoneInfo
    try:
        return ZoneInfo(name)
    except Exception:
        return dt.timezone.utc


class GoogleApi:
    def __init__(self, oauth, state=None, inbox=None, http=_http, now=time.time, tz=None):
        self.oauth, self.http, self.now = oauth, http, now
        self.inbox = Path(inbox or INBOX)
        self.state = Path(state or os.environ.get('PROCURATOR_WEB_STATE', '/var/lib/procurator-web')) / 'google-workspace.json'
        self.tz = tz or 'America/New_York'

    # -- who is connected and what they allowed
    def accounts(self):
        with self.oauth.db() as db:
            rows = db.execute("SELECT a.alias, a.display, g.scopes FROM oauth_accounts a JOIN oauth_grants g ON g.id=a.grant_id "
                              "WHERE a.provider='google' AND a.status='active' AND g.status='connected' ORDER BY a.created").fetchall()
        out = []
        for r in rows:
            try:
                have = set(json.loads(r['scopes'] or '[]'))
            except (ValueError, TypeError):
                have = set()
            out.append({'alias': r['alias'], 'address': r['display'], 'features': {f: bool(have & set(s[0])) for f, s in FEATURES.items()}, 'mail': bool(have & set(MAIL[0]))})
        return out

    def main(self):
        """Without the accounts connected only so that their mail can be read (0.59.2): those are mailboxes, not "Google"."""
        return [r for r in self.accounts() if any(r['features'].values()) or not r['mail']]

    def account(self, feature):
        """The first connected account that allowed this feature (one Google account per server; the first one connected wins)."""
        rows = self.main()
        if not rows:
            raise GoogleError('Google is not connected yet: Settings › Connections › Google. Nothing was looked up or changed.', 'reconnect')
        for r in rows:
            if r['features'][feature]:
                return r
        raise permission(feature)

    def status(self):
        every, rows = self.accounts(), self.main()
        return {'connected': bool(rows), 'address': rows[0]['address'] if rows else None,
                'mail': [{'alias': r['alias'], 'address': r['address']} for r in every if r['mail']],
                'features': {f: any(r['features'][f] for r in rows) for f in FEATURES}, 'accounts': [r['address'] for r in rows]}

    # -- one request
    def ask(self, feature, method, url, params=None, body=None, raw=None, ctype=None, write=False, want='json', timeout=60, alias=None, limit=None):
        token = self.oauth.access_token('google', alias or self.account(feature)['alias'])
        if params:
            url += '?' + urllib.parse.urlencode([(k, v) for k, v in params if v is not None])
        headers = {'Authorization': 'Bearer ' + token, 'Accept': 'application/json' if want == 'json' else '*/*'}
        data = raw
        if body is not None:
            data, ctype = json.dumps(body).encode(), 'application/json; charset=UTF-8'
        if data is not None:
            headers['Content-Type'] = ctype
        elif method in ('POST', 'PATCH'):
            data = b''
        status, got = self.http(method, url, headers, data, timeout, **({'limit': limit} if limit else {}))
        if not 200 <= status < 300:
            raise refusal(status, got, feature, write)
        if want == 'bytes':
            if len(got) > (limit or MAX_FILE):
                raise GoogleError('That file is larger than %d MB; it cannot be %s.' % ((50, 'sent into the chat') if limit else (20, 'read here')), 'limit')
            return got
        try:
            return json.loads(got) if got.strip() else {}
        except ValueError:
            raise GoogleError('Google sent an answer that could not be read. Try again shortly.', 'network') from None

    # ------------------------------------------------------------ calendar
    def cal_calendars(self, a):
        return {'calendars': self.ask('calendar', 'GET', CAL + '/users/me/calendarList', [('maxResults', 250)]).get('items') or []}

    def _moment(self, text, tz, end=False):
        """A date-time as it is; a date as the start of that day in the owner's time zone (as an end: the end of that day)."""
        if 'T' in text:
            return text
        d = dt.datetime.combine(dt.date.fromisoformat(text), dt.time(), zone(tz)) + (dt.timedelta(days=1) if end else dt.timedelta())
        return d.isoformat()

    def cal_events(self, a):
        tz, top = a.get('--timezone', self.tz), min(int(a.get('--max', '25')), 250)
        now = dt.datetime.fromtimestamp(self.now(), zone(tz))
        start = a.get('--from')
        begin = self._moment(start, tz) if start else now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat() if a.get('--days') else now.isoformat()
        if a.get('--to'):
            finish = self._moment(a.get('--to'), tz, end=True)
        else:
            finish = (dt.datetime.fromisoformat(begin.replace('Z', '+00:00')) + dt.timedelta(days=int(a.get('--days', '7')))).isoformat()
        params = [('timeMin', begin), ('timeMax', finish), ('singleEvents', 'true'), ('orderBy', 'startTime'), ('maxResults', top), ('timeZone', tz), ('q', a.text('--query'))]
        cals = [(c['id'], c.get('summary')) for c in self.cal_calendars(a)['calendars'] if c.get('selected', True) and not c.get('deleted')] if '--all' in a.on else [(a.pos[0], None)]
        out = []
        for cid, name in cals[:25]:
            try:
                items = self.ask('calendar', 'GET', '%s/calendars/%s/events' % (CAL, q(cid)), params).get('items') or []
            except GoogleError as e:
                if '--all' in a.on and e.kind == 'not_found':
                    continue                         # a subscribed calendar that is gone
                raise
            out += [{**x, 'calendar': name or cid, 'calendarId': cid} for x in items]
        when = lambda e: dt.datetime.fromisoformat(self._moment((e.get('start') or {}).get('dateTime') or (e.get('start') or {}).get('date') or '1970-01-01', tz).replace('Z', '+00:00'))
        return {'events': sorted(out, key=when)[:top]}

    def cal_event(self, a):
        return {'event': self.ask('calendar', 'GET', '%s/calendars/%s/events/%s' % (CAL, q(a.pos[0]), q(a.pos[1])))}

    def cal_freebusy(self, a):
        ids = [c['id'] for c in self.cal_calendars(a)['calendars'] if c.get('selected', True)][:50]
        r = self.ask('calendar', 'POST', CAL + '/freeBusy', body={'timeMin': a.get('--from'), 'timeMax': a.get('--to'), 'timeZone': self.tz, 'items': [{'id': i} for i in ids]})
        return {'calendars': {k: {'busy': v.get('busy') or []} for k, v in (r.get('calendars') or {}).items()}}

    def _event_body(self, a, both=True):
        b = {}
        for flag, key in (('--summary', 'summary'), ('--location', 'location'), ('--description', 'description')):
            if a.get(flag) is not None:
                b[key] = a.text(flag)
        for flag, key, tzflag in (('--from', 'start', '--start-timezone'), ('--to', 'end', '--end-timezone')):
            v = a.get(flag)
            if v is None:
                continue
            tz = a.get(tzflag) or a.get('--timezone') or self.tz
            if '--all-day' in a.on:
                b[key] = {'date': v, 'dateTime': None} if not both else {'date': v}
            else:
                b[key] = {'dateTime': v, 'timeZone': tz, **({} if both else {'date': None})}
        if '--all-day' in a.on and b.get('start') and b.get('end') and b['end']['date'] <= b['start']['date']:
            # Google's all-day end is the day after; "all day on the 24th" is asked as 24 to 24.
            b['end']['date'] = (dt.date.fromisoformat(b['start']['date']) + dt.timedelta(days=1)).isoformat()
        if a.many['--reminder']:
            unit = {'m': 1, 'h': 60, 'd': 1440}
            b['reminders'] = {'useDefault': False, 'overrides': [{'method': r.split(':')[0], 'minutes': min(40320, int(r.split(':')[1][:-1]) * unit[r[-1]])} for r in a.many['--reminder']]}
        return b

    def cal_create(self, a):
        b = self._event_body(a)
        if a.get('--attendees'):
            b['attendees'] = [{'email': x} for x in a.get('--attendees').split(',')]
        return {'event': self.ask('calendar', 'POST', '%s/calendars/%s/events' % (CAL, q(a.pos[0])), [('sendUpdates', a.get('--send-updates', 'none'))], b, write=True)}

    def cal_update(self, a):
        url = '%s/calendars/%s/events/%s' % (CAL, q(a.pos[0]), q(a.pos[1]))
        b = self._event_body(a, both=False)
        if a.get('--add-attendee'):
            now = self.ask('calendar', 'GET', url).get('attendees') or []
            have = {str(x.get('email')).lower() for x in now}
            b['attendees'] = now + [{'email': x} for x in a.get('--add-attendee').split(',') if x.lower() not in have]
        return {'event': self.ask('calendar', 'PATCH', url, [('sendUpdates', a.get('--send-updates', 'none'))], b, write=True)}

    def cal_delete(self, a):
        self.ask('calendar', 'DELETE', '%s/calendars/%s/events/%s' % (CAL, q(a.pos[0]), q(a.pos[1])), [('sendUpdates', a.get('--send-updates', 'none'))], write=True)
        return {'deleted': True}

    # ------------------------------------------------------------ tasks
    def task_lists(self, a):
        return {'tasklists': self.ask('tasks', 'GET', TASKS + '/users/@me/lists', [('maxResults', 100)]).get('items') or []}

    def task_list(self, a):
        url, top = '%s/lists/%s/tasks' % (TASKS, q(a.pos[0])), min(int(a.get('--max', '100')), 100)
        # Open ones first, so a long list of finished tasks never pushes them out of the answer.
        rows = self.ask('tasks', 'GET', url, [('maxResults', top), ('showCompleted', 'false')]).get('items') or []
        done = [t for t in self.ask('tasks', 'GET', url, [('maxResults', top), ('showCompleted', 'true'), ('showHidden', 'true')]).get('items') or [] if t.get('status') == 'completed']
        return {'tasks': (rows + done)[:top]}

    def _task_body(self, a):
        b = {}
        if a.get('--title') is not None:
            b['title'] = a.text('--title')
        if a.get('--notes') is not None:
            b['notes'] = a.text('--notes')
        if a.get('--due') is not None:
            b['due'] = a.get('--due')[:10] + 'T00:00:00.000Z'        # Google keeps the day only
        return b

    def task_add(self, a):
        return {'task': self.ask('tasks', 'POST', '%s/lists/%s/tasks' % (TASKS, q(a.pos[0])), body=self._task_body(a), write=True)}

    def task_done(self, a):
        return {'task': self.ask('tasks', 'PATCH', '%s/lists/%s/tasks/%s' % (TASKS, q(a.pos[0]), q(a.pos[1])), body={'status': 'completed'}, write=True)}

    def task_update(self, a):
        return {'task': self.ask('tasks', 'PATCH', '%s/lists/%s/tasks/%s' % (TASKS, q(a.pos[0]), q(a.pos[1])), body=self._task_body(a), write=True)}

    # ------------------------------------------------------------ contacts
    def contacts_search(self, a):
        mask = [('readMask', 'names,emailAddresses,phoneNumbers')]
        url = PEOPLE + '/people:searchContacts'
        if self.now() - getattr(self.oauth, '_contacts_warm', 0) > 600:     # Google asks for one empty search first, to load its cache
            self.ask('contacts', 'GET', url, [('query', '')] + mask)
            self.oauth._contacts_warm = self.now()
        r = self.ask('contacts', 'GET', url, [('query', a.pos[0].strip()), ('pageSize', min(int(a.get('--max', '10')), 30))] + mask)
        out = []
        for x in r.get('results') or []:
            p = x.get('person') or {}
            one = lambda key, field: next((str(v.get(field)) for v in p.get(key) or [] if v.get(field)), None)
            out.append({'name': one('names', 'displayName'), 'email': one('emailAddresses', 'value'), 'phone': one('phoneNumbers', 'value')})
        return {'contacts': out}

    # ------------------------------------------------------------ drive and docs
    @staticmethod
    def _file_id(value):
        if not isinstance(value, str) or not FILE_ID.fullmatch(value):
            raise GoogleError('That is not a Drive file ID.')
        return value

    def drive_get(self, a):
        fields = a.get('--fields', FILE_FIELDS)
        if not FIELD_LIST.fullmatch(fields):
            raise GoogleError('That Google command is not available on this server.')
        return {'file': self.ask('drive', 'GET', '%s/files/%s' % (DRIVE, self._file_id(a.pos[0])), [('fields', fields), ('supportsAllDrives', 'true')])}

    def _list(self, query, top, order=None):
        r = self.ask('drive', 'GET', DRIVE + '/files', [('q', query), ('pageSize', min(int(top), 200)), ('fields', 'files(%s)' % FILE_FIELDS), ('orderBy', order),
                                                        ('supportsAllDrives', 'true'), ('includeItemsFromAllDrives', 'true')])
        return {'files': r.get('files') or []}

    def drive_search(self, a):
        text = a.pos[0]
        if '--raw-query' in a.on:
            return self._list(text, a.get('--max', '20'))
        words = text.replace('\\', '\\\\').replace("'", "\\'")
        # By name first, then by what is inside: Google cannot sort a full-text search, and people mostly remember the name.
        named = self._list("name contains '%s' and trashed = false" % words, a.get('--max', '20'), 'modifiedTime desc')['files']
        inside = self._list("fullText contains '%s' and trashed = false" % words, a.get('--max', '20'))['files']
        seen = {f['id'] for f in named}
        return {'files': (named + [f for f in inside if f['id'] not in seen])[:min(int(a.get('--max', '20')), 200)]}

    def drive_ls(self, a):
        return self._list("'%s' in parents and trashed = false" % self._file_id(a.get('--parent') or 'root'), a.get('--max', '100'), 'folder,name')

    def drive_download(self, a):
        fid = self._file_id(a.pos[0])
        cap = SEND_FILE if '--large' in a.on else None
        if a.get('--format'):
            if a.get('--format') not in EXPORT:
                raise GoogleError('That Google command is not available on this server.')
            return self.ask('drive', 'GET', '%s/files/%s/export' % (DRIVE, fid), [('mimeType', EXPORT[a.get('--format')])], want='bytes', timeout=120, limit=cap)
        return self.ask('drive', 'GET', '%s/files/%s' % (DRIVE, fid), [('alt', 'media'), ('supportsAllDrives', 'true')], want='bytes', timeout=180, limit=cap)

    def docs_cat(self, a):
        """The text of a Google Doc, every tab, tables cell by cell."""
        d = self.ask('docs', 'GET', '%s/%s' % (DOCS, self._file_id(a.pos[0])), [('includeTabsContent', 'true')], timeout=120)

        def body(content):
            out = []
            for el in content or []:
                if 'paragraph' in el:
                    out.append(''.join((x.get('textRun') or {}).get('content') or (x.get('person') or {}).get('personProperties', {}).get('name', '')
                                       or (x.get('richLink') or {}).get('richLinkProperties', {}).get('title', '') for x in el['paragraph'].get('elements') or []))
                elif 'table' in el:
                    for row in el['table'].get('tableRows') or []:
                        out.append('\t'.join(body(c.get('content')).strip() for c in row.get('tableCells') or []) + '\n')
                elif 'tableOfContents' in el:
                    out.append(body(el['tableOfContents'].get('content')))
            return ''.join(out)

        def tabs(items):
            out = []
            for t in items or []:
                out.append(((t.get('tabProperties') or {}).get('title') or '', body(((t.get('documentTab') or {}).get('body') or {}).get('content'))))
                out += tabs(t.get('childTabs'))
            return out
        parts = tabs(d.get('tabs')) or [('', body((d.get('body') or {}).get('content')))]
        text = parts[0][1] if len(parts) == 1 else '\n'.join('[%s]\n%s' % p if p[0] else p[1] for p in parts)
        cap = int(a.get('--max-bytes', '0') or 0)
        return text.encode()[:cap].decode(errors='ignore') if cap else text

    def drive_mkdir(self, a):
        return {'folder': self.ask('drive', 'POST', DRIVE + '/files', [('fields', FILE_FIELDS)], {'name': a.pos[0], 'mimeType': FOLDER, **({'parents': [self._file_id(a.get('--parent'))]} if a.get('--parent') else {})}, write=True)}

    def drive_upload(self, a):
        """One finished page from the document service, turned into a Google Doc by Google. The file comes by its inbox name only."""
        name = a.pos[0]
        if not INBOX_NAME.fullmatch(name) or a.get('--mime-type') != 'text/html' or a.get('--convert-to') != 'doc':
            raise GoogleError('That Google command is not available on this server.')
        path = self.inbox / name
        try:
            if path.is_symlink() or path.stat().st_size > MAX_FILE:
                raise GoogleError('That document is too large.')
            data = path.read_bytes()
        except OSError:
            raise GoogleError('The prepared document was not found.') from None
        finally:
            try:
                path.unlink()
            except OSError:
                pass
        mark = 'procurator-' + secrets.token_hex(16)
        meta = {'name': a.get('--name'), 'mimeType': DOC, 'parents': [self._file_id(a.get('--parent'))]}
        raw = ('--%s\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n%s\r\n--%s\r\nContent-Type: text/html; charset=UTF-8\r\n\r\n' % (mark, json.dumps(meta), mark)).encode() + data + ('\r\n--%s--\r\n' % mark).encode()
        return {'file': self.ask('drive', 'POST', UPLOAD, [('uploadType', 'multipart'), ('fields', FILE_FIELDS)], raw=raw, ctype='multipart/related; boundary=' + mark, write=True, timeout=180)}

    def drive_move(self, a):
        fid = self._file_id(a.pos[0])
        old = self.drive_get(Args([fid, '--fields', 'parents'], values=('--fields',)))['file'].get('parents') or []
        return {'file': self.ask('drive', 'PATCH', '%s/files/%s' % (DRIVE, fid), [('addParents', self._file_id(a.get('--parent'))), ('removeParents', ','.join(old) or None), ('fields', FILE_FIELDS)], {}, write=True)}

    def drive_copy(self, a):
        return {'file': self.ask('drive', 'POST', '%s/files/%s/copy' % (DRIVE, self._file_id(a.pos[0])), [('fields', FILE_FIELDS)], {'name': a.pos[1], 'parents': [self._file_id(a.get('--parent'))]}, write=True)}

    def docs_replace(self, a):
        r = self.ask('docs', 'POST', '%s/%s:batchUpdate' % (DOCS, self._file_id(a.pos[0])), write=True,
                     body={'requests': [{'replaceAllText': {'containsText': {'text': a.pos[1], 'matchCase': '--match-case' in a.on}, 'replaceText': a.pos[2] if len(a.pos) > 2 else ''}}]})
        n = ((r.get('replies') or [{}])[0].get('replaceAllText') or {}).get('occurrencesChanged') or 0
        return {'replacements': n}

    # command: (method, reads or writes, doors, positions least and most, flags with a value, flags without, flags that repeat)
    COMMANDS = {
        ('calendar', 'calendars'): ('cal_calendars', 'read', 'pim', 0, 0, (), (), ()),
        ('calendar', 'events'): ('cal_events', 'read', 'pim', 0, 1, ('--from', '--to', '--days', '--query', '--max', '--timezone', '--sort'), ('--all',), ()),
        ('calendar', 'event'): ('cal_event', 'read', 'pim', 2, 2, (), (), ()),
        ('calendar', 'freebusy'): ('cal_freebusy', 'read', 'pim', 0, 0, ('--from', '--to'), ('--all',), ()),
        ('calendar', 'create'): ('cal_create', 'write', 'pim', 1, 1, ('--summary', '--location', '--description', '--from', '--to', '--timezone', '--attendees', '--send-updates'), ('--all-day',), ('--reminder',)),
        ('calendar', 'update'): ('cal_update', 'write', 'pim', 2, 2, ('--summary', '--location', '--description', '--from', '--to', '--start-timezone', '--end-timezone', '--add-attendee', '--send-updates'), ('--all-day',), ('--reminder',)),
        ('calendar', 'delete'): ('cal_delete', 'write', 'pim', 2, 2, ('--send-updates',), (), ()),
        ('tasks', 'lists'): ('task_lists', 'read', 'pim', 0, 0, (), (), ()),
        ('tasks', 'list'): ('task_list', 'read', 'pim', 1, 1, ('--max',), (), ()),
        ('tasks', 'add'): ('task_add', 'write', 'pim', 1, 1, ('--title', '--notes', '--due'), (), ()),
        ('tasks', 'done'): ('task_done', 'write', 'pim', 2, 2, (), (), ()),
        ('tasks', 'update'): ('task_update', 'write', 'pim', 2, 2, ('--title', '--notes', '--due'), (), ()),
        ('contacts', 'search'): ('contacts_search', 'read', 'pim', 1, 1, ('--max',), (), ()),
        ('drive', 'get'): ('drive_get', 'read', 'read docs', 1, 1, ('--fields',), (), ()),
        ('drive', 'search'): ('drive_search', 'read', 'read', 1, 1, ('--max',), ('--raw-query',), ()),
        ('drive', 'ls'): ('drive_ls', 'read', 'read', 0, 0, ('--parent', '--max'), (), ()),
        ('drive', 'download'): ('drive_download', 'read', 'read', 1, 1, ('--format', '--out'), ('--large',), ()),
        ('docs', 'cat'): ('docs_cat', 'read', 'read docs', 1, 1, ('--max-bytes',), ('--all-tabs',), ()),
        ('drive', 'mkdir'): ('drive_mkdir', 'write', 'docs', 1, 1, ('--parent',), (), ()),
        ('drive', 'upload'): ('drive_upload', 'write', 'docs', 1, 1, ('--name', '--parent', '--mime-type', '--convert-to'), (), ()),
        ('drive', 'move'): ('drive_move', 'write', 'docs', 1, 1, ('--parent',), (), ()),
        ('drive', 'copy'): ('drive_copy', 'write', 'docs', 2, 2, ('--parent',), (), ()),
        ('docs', 'find-replace'): ('docs_replace', 'write', 'docs', 2, 3, (), ('--match-case',), ()),
    }

    def run(self, words, door):
        if not isinstance(words, list) or not 2 <= len(words) <= 60 or not all(isinstance(w, str) and len(w) <= 1048576 for w in words):
            raise GoogleError('That Google command is not available on this server.')
        words, readonly = list(words), False
        while words and words[0] in GLOBAL_FLAGS:
            readonly = words.pop(0) == '--readonly' or readonly
        spec = self.COMMANDS.get(tuple(words[:2]))
        if not spec or door not in spec[2].split() or (readonly and spec[1] != 'read'):
            raise GoogleError('That Google command is not available on this server.')
        rest = words[2:]
        cut = rest.index('--') if '--' in rest else len(rest)
        a = Args([w for w in rest[:cut] if w not in GLOBAL_FLAGS] + rest[cut:], spec[5], spec[6], spec[7])
        if not spec[3] <= len(a.pos) <= spec[4]:
            raise GoogleError('That Google command is not available on this server.')
        if tuple(words[:2]) == ('calendar', 'events') and bool(a.pos) == ('--all' in a.on):
            raise GoogleError('That Google command is not available on this server.')
        return getattr(self, spec[0])(a)

    # -- reading a Gmail connected for reading (0.59.2). Reads only, one account at a time, for the mail service.
    def mail_box(self, alias):
        row = next((r for r in self.accounts() if r['alias'] == alias), None) if isinstance(alias, str) else None
        if not row:
            raise GoogleError('That mailbox is not connected any more. On the dashboard: Settings › Connections › Google.', 'reconnect')
        if not row['mail']:
            raise permission('mail')
        return row['alias']

    def mail(self, a):
        alias, op = self.mail_box(a.get('alias')), a.get('op')
        get = lambda path, params=(), **kw: self.ask('mail', 'GET', GMAIL + path, list(params), alias=alias, **kw)
        if op == 'labels':
            return {'labels': [{'id': str(x.get('id')), 'name': str(x.get('name') or '')[:120], 'type': str(x.get('type') or '')} for x in (get('/labels').get('labels') or [])[:500]]}
        if op == 'list':
            label, limit, words = a.get('label'), a.get('limit'), a.get('q')
            if type(limit) is not int or not 1 <= limit <= 60 or (label and not LABEL_ID.fullmatch(str(label))) or (words is not None and (not isinstance(words, str) or len(words) > 1200)):
                raise GoogleError('That mail listing is not available.')
            hidden = label in ('SPAM', 'TRASH')
            got = get('/messages', [('maxResults', limit)] + ([('labelIds', label)] if label else []) + ([('q', words)] if words else []) + ([('includeSpamTrash', 'true')] if hidden else []))
            ids = [m['id'] for m in got.get('messages') or [] if isinstance(m, dict) and MESSAGE_ID.fullmatch(str(m.get('id') or ''))][:limit]
            def head(i):
                try:
                    m = get('/messages/' + i, [('format', 'metadata')] + [('metadataHeaders', h) for h in ('From', 'To', 'Subject', 'Date', 'Message-ID')])
                except GoogleError as e:
                    if e.kind == 'not_found':
                        return None                  # removed meanwhile
                    raise
                heads = {}
                for h in (m.get('payload') or {}).get('headers') or []:
                    heads.setdefault(str(h.get('name') or '').lower(), str(h.get('value') or '')[:1000])
                return {'id': i, 'at': int(m.get('internalDate') or 0), 'unread': 'UNREAD' in (m.get('labelIds') or []), 'headers': heads}
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(6) as pool:
                rows = [r for r in pool.map(head, ids) if r]
            return {'messages': rows, 'more': bool(got.get('nextPageToken'))}
        if op == 'raw':
            i = a.get('id')
            if not isinstance(i, str) or not MESSAGE_ID.fullmatch(i):
                raise GoogleError('That message id is not one of this mailbox.')
            small = get('/messages/' + i, [('format', 'minimal')])
            if int(small.get('sizeEstimate') or 0) > MAX_MAIL:
                raise GoogleError('This email is %d MB; emails up to %d MB can be read here.' % (int(small['sizeEstimate']) // 1048576, MAX_MAIL // 1048576), 'limit')
            return {'raw': str(get('/messages/' + i, [('format', 'raw')], limit=2 * MAX_MAIL).get('raw') or ''), 'unread': 'UNREAD' in (small.get('labelIds') or [])}
        raise GoogleError('That mail command is not available.')

    # -- answers for the gateway's side: files travel through the shared inbox folder, never through the socket
    def give(self, data):
        self.inbox.mkdir(parents=True, exist_ok=True)
        name = secrets.token_hex(16) + '.bin'
        path = self.inbox / name
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o640)
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
        try:
            os.chown(path, 1000, 1000)               # the gateway reads it and removes it
        except (PermissionError, OSError):
            pass
        return name

    def workspace(self):
        """The assistant's own Drive folder: made once per connected account, found again by its id. New documents go there."""
        address = self.account('drive')['address']
        try:
            known = json.loads(self.state.read_text())
        except (OSError, ValueError):
            known = {}
        fid = known.get(address)
        if fid:
            try:
                if not self.drive_get(Args([fid]))['file'].get('trashed'):
                    return {'folder_id': fid, 'address': address}
            except GoogleError as e:
                if e.kind != 'not_found':
                    raise
        fid = self.drive_mkdir(Args([WORKSPACE_NAME]))['folder']['id']
        known[address] = fid
        tmp = self.state.with_suffix('.tmp')
        tmp.write_text(json.dumps(known))
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.state)
        return {'folder_id': fid, 'address': address}

    def test(self):
        """One small read per feature, for the Accounts page's "Test Google". Nothing is created, sent or changed."""
        st, out = self.status(), []
        if not st['connected']:
            raise GoogleError('Google is not connected yet: Settings › Connections › Google. Nothing was looked up or changed.', 'reconnect')
        checks = {'calendar': lambda: self.ask('calendar', 'GET', CAL + '/users/me/calendarList', [('maxResults', 1)]),
                  'tasks': lambda: self.ask('tasks', 'GET', TASKS + '/users/@me/lists', [('maxResults', 1)]),
                  'contacts': lambda: self.ask('contacts', 'GET', PEOPLE + '/people:searchContacts', [('query', ''), ('readMask', 'names')]),
                  'drive': lambda: self.ask('drive', 'GET', DRIVE + '/files', [('pageSize', 1), ('fields', 'files(id)')]),
                  'docs': self._docs_check}
        for f, (_, _, name) in FEATURES.items():
            row = {'feature': f, 'name': name, 'ok': False, 'why': ''}
            if not st['features'][f]:
                row['why'] = str(permission(f))
            elif f == 'send':
                # Sending cannot be tried without sending; "Send a test message" on the same page does that.
                row.update(ok=True, why='Allowed. Try it with "Send a test message" (to yourself).')
            else:
                try:
                    checks[f]()
                    row['ok'] = True
                except (GoogleError, ValueError) as e:
                    row['why'] = str(e)[:400]
            out.append(row)
        return {'address': st['address'], 'checks': out, 'ok': all(r['ok'] for r in out)}

    def _docs_check(self):
        """A document that cannot exist: "not found" means the Docs API answers; "switched off" is what we look for."""
        try:
            self.ask('docs', 'GET', DOCS + '/procurator-check-0000000000')
        except GoogleError as e:
            if e.kind not in ('not_found', 'refused'):
                raise

    def call(self, action, args, privileged=False):
        a = args if isinstance(args, dict) else {}
        if action == 'google_status':
            return self.status()
        if action == 'google_test':
            return self.test()
        if action == 'google_pim':                   # the mail service only: it holds the calendar's approval rules
            if not privileged:
                raise ValueError('Owner only.')
            return {'json': self.run(a.get('args'), 'pim')}
        if action == 'google_mail':                  # the mail service only, as above
            if not privileged:
                raise ValueError('Owner only.')
            return self.mail(a)
        if action == 'google_docs_info':
            return self.workspace()
        r = self.run(a.get('args'), {'google_read': 'read', 'google_docs': 'docs'}[action])
        if isinstance(r, bytes):
            return {'file': self.give(r)}
        if isinstance(r, str):
            return {'file': self.give(r.encode()), 'text': True}
        return {'json': r}
