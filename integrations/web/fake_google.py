"""A stand-in for Google's Calendar, Tasks, People, Drive and Docs interfaces, for the tests of google_api.py. It keeps what it is
given, checks the token and the permission of every request as Google does, and records each one."""
import json
import re
import urllib.parse

CAL, TASKS, PEOPLE, CONTACTS = 'https://www.googleapis.com/auth/calendar', 'https://www.googleapis.com/auth/tasks', 'people', 'https://www.googleapis.com/auth/contacts.readonly'
DRIVE = 'https://www.googleapis.com/auth/drive'


class FakeGoogle:
    def __init__(self, scopes, token='tok-1'):
        self.scopes, self.token, self.calls, self.off, self.n = set(scopes), token, [], set(), 0
        self.calendars = [{'id': 'me@example.com', 'summary': 'Mine', 'primary': True, 'accessRole': 'owner', 'selected': True}, {'id': 'team@group.calendar.google.com', 'summary': 'Team', 'accessRole': 'reader', 'selected': True}]
        self.events = {'me@example.com': {}, 'team@group.calendar.google.com': {'t1': {'id': 't1', 'summary': 'Team lunch', 'start': {'dateTime': '2026-12-23T12:00:00-05:00'}, 'end': {'dateTime': '2026-12-23T13:00:00-05:00'}}}}
        self.tasks = {}
        self.people = [{'names': [{'displayName': 'Dr. Lee'}], 'emailAddresses': [{'value': 'lee@example.com'}], 'phoneNumbers': [{'value': '+1 614 555 0144'}]}]
        self.warm = False
        self.files = {'root': {'id': 'root', 'name': 'My Drive', 'mimeType': 'application/vnd.google-apps.folder', 'parents': []}}
        self.text = {}

    def new(self, prefix):
        self.n += 1
        return '%s%010d' % (prefix, self.n)

    def add_file(self, name, mime='application/pdf', parent='root', text='', fid=None):
        fid = fid or self.new('file')
        self.files[fid] = {'id': fid, 'name': name, 'mimeType': mime, 'parents': [parent], 'trashed': False, 'modifiedTime': '2026-12-20T10:00:00Z', 'size': str(len(text)), 'webViewLink': 'https://drive.google.com/file/d/%s/view' % fid}
        self.text[fid] = text
        return fid

    def __call__(self, method, url, headers, data=None, timeout=60):
        u = urllib.parse.urlsplit(url)
        qs = dict(urllib.parse.parse_qsl(u.query, keep_blank_values=True))
        self.calls.append((method, u.path, qs, data))
        no = lambda code, msg, **kw: (code, json.dumps({'error': {'code': code, 'message': msg, **kw}}).encode())
        if headers.get('Authorization') != 'Bearer ' + self.token:
            return no(401, 'Invalid Credentials')
        api = 'calendar' if '/calendar/' in u.path else 'tasks' if u.netloc.startswith('tasks') else 'contacts' if u.netloc.startswith('people') else 'docs' if u.netloc.startswith('docs') else 'drive'
        if {'calendar': CAL, 'tasks': TASKS, 'contacts': CONTACTS, 'docs': DRIVE, 'drive': DRIVE}[api] not in self.scopes:
            return no(403, 'Request had insufficient authentication scopes.', details=[{'reason': 'ACCESS_TOKEN_SCOPE_INSUFFICIENT'}])
        if api in self.off:
            return no(403, 'API has not been used in project 123 before or it is disabled.', details=[{'reason': 'SERVICE_DISABLED'}])
        got = getattr(self, 'do_' + api)(method, [urllib.parse.unquote(x) for x in u.path.split('/')[1:]], qs, data)
        if got is None:
            return no(404, 'Not Found')
        return 200, got if isinstance(got, bytes) else json.dumps(got).encode()

    def do_calendar(self, method, path, qs, data):
        body = json.loads(data) if data else {}
        if path[-1] == 'calendarList':
            return {'items': self.calendars}
        if path[-1] == 'freeBusy':
            return {'calendars': {i['id']: {'busy': [{'start': e['start'].get('dateTime'), 'end': e['end'].get('dateTime')} for e in self.events[i['id']].values()]} for i in body['items']}}
        cal = self.events.get('me@example.com' if path[3] == 'primary' else path[3])
        if cal is None:
            return None
        if len(path) == 5 and method == 'GET':
            assert qs['singleEvents'] == 'true' and qs['timeMin'] < qs['timeMax'] and re.search(r'(Z|[+-]\d\d:\d\d)$', qs['timeMin']), qs
            day = lambda e: (e['start'].get('dateTime') or e['start'].get('date'))[:10]
            return {'items': [e for e in cal.values() if qs['timeMin'][:10] <= day(e) <= qs['timeMax'][:10] and qs.get('q', '').lower() in e['summary'].lower()]}
        if method == 'POST':
            e = {'id': self.new('event'), 'status': 'confirmed', 'htmlLink': 'https://calendar.google.com/x', 'organizer': {'email': 'me@example.com'}, **body}
            cal[e['id']] = e
            return e
        e = cal.get(path[5])
        if e is None:
            return None
        if method == 'DELETE':
            del cal[path[5]]
            return b''
        if method == 'PATCH':
            for k, v in body.items():
                e[k] = {a: b for a, b in {**e.get(k, {}), **v}.items() if b is not None} if isinstance(v, dict) else v
        return e

    def do_tasks(self, method, path, qs, data):
        body = json.loads(data) if data else {}
        if path[-1] == 'lists' and path[1] == 'v1':
            return {'items': [{'id': 'list-main', 'title': 'My Tasks'}]}
        if len(path) == 5 and method == 'GET':
            rows = list(self.tasks.values())
            return {'items': [t for t in rows if qs['showCompleted'] == 'true' or t['status'] != 'completed'][:int(qs['maxResults'])]}
        if method == 'POST':
            t = {'id': self.new('task'), 'status': 'needsAction', **body}
            self.tasks[t['id']] = t
            return t
        t = self.tasks.get(path[5])
        if t:
            t.update(body)
        return t

    def do_contacts(self, method, path, qs, data):
        assert qs['readMask']
        if qs['query'] == '':
            self.warm = True
            return {}
        assert self.warm, 'Google needs an empty search first'
        return {'results': [{'person': p} for p in self.people if qs['query'].lower() in json.dumps(p).lower()]}

    def do_docs(self, method, path, qs, data):
        fid = path[2].split(':')[0]
        if fid not in self.files:
            return None
        if method == 'POST':
            r = json.loads(data)['requests'][0]['replaceAllText']
            n = self.text[fid].count(r['containsText']['text'])
            self.text[fid] = self.text[fid].replace(r['containsText']['text'], r['replaceText'])
            return {'replies': [{'replaceAllText': {'occurrencesChanged': n} if n else {}}]}
        para = [{'paragraph': {'elements': [{'textRun': {'content': line + '\n'}}]}} for line in self.text[fid].split('\n')]
        return {'documentId': fid, 'tabs': [{'tabProperties': {'title': 'Tab 1'}, 'documentTab': {'body': {'content': para}}}]}

    def do_drive(self, method, path, qs, data):
        if path[0] == 'upload':
            head, meta, page = re.split(rb'\r\n--procurator-[0-9a-f]+(?:--)?\r\n|^--procurator-[0-9a-f]+\r\n', data)[:3]
            meta = json.loads(meta.split(b'\r\n\r\n', 1)[1])
            html = page.split(b'\r\n\r\n', 1)[1].decode()
            text = re.sub(r'<style.*?</style>|<title>.*?</title>', '', html, flags=re.S)
            import html as H
            text = H.unescape(re.sub(r'<[^>]+>', '', re.sub(r'</(p|h\d|li|td|div)>|<br/?>', '\n', text)))
            return self.files[self.add_file(meta['name'], meta['mimeType'], meta['parents'][0], text)]
        if len(path) == 3 and method == 'GET' and 'q' not in qs:
            return {'files': [{'id': f} for f in self.files if f != 'root'][:int(qs['pageSize'])]}
        if len(path) == 3 and method == 'GET':
            q = qs['q'].replace("\\'", "\x00")
            m = re.match(r"(name contains|fullText contains) '([^']*)' and trashed = false$", q)
            inside = re.match(r"'([^']*)' in parents and trashed = false$", q)
            word = m.group(2).replace('\x00', "'") if m else None
            rows = [f for f in self.files.values() if not f.get('trashed') and f['id'] != 'root' and
                    ((m and word.lower() in (f['name'] if m.group(1).startswith('name') else self.text.get(f['id'], '')).lower()) or (inside and inside.group(1) in f['parents']))]
            return {'files': rows[:int(qs['pageSize'])]}
        if len(path) == 3:
            b = json.loads(data)
            return self.files[self.add_file(b['name'], b['mimeType'], (b.get('parents') or ['root'])[0])]
        f = self.files.get(path[3])
        if f is None:
            return None
        if path[-1] == 'export':
            return self.text[f['id']].encode()
        if path[-1] == 'copy':
            b = json.loads(data)
            return self.files[self.add_file(b['name'], f['mimeType'], b['parents'][0], self.text[f['id']])]
        if method == 'PATCH':
            f['parents'] = [p for p in f['parents'] if p not in (qs.get('removeParents') or '').split(',')] + [qs['addParents']]
        if qs.get('alt') == 'media':
            return self.text[f['id']].encode()
        keep = qs['fields'].split(',')
        return {k: v for k, v in f.items() if k in keep}
