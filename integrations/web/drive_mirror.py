"""Library mirror to the owner's Google Drive (web 0.33.2). Optional, off by default.

The server stays the source of truth: search, text and labels never depend on Drive. When the owner switches the mirror on, a copy of each
original goes to "PROCURATOR Library/<collection>/" in their own Drive. Access is the existing Google sign-in (oauth_store, scope
drive.file): PROCURATOR can only see and manage the files and folders it created itself, which is also why files dragged into the folder by
hand are not visible to it. Stdlib only, direct REST calls with the OAuth token.

Reliability follows the other outward actions:
  * jobs live in library.sqlite3 (mirror_jobs) and a worker handles a few at a time;
  * an upload that may have reached Google but got no answer is "uncertain": before any retry the file is looked up by its sha256
    (appProperties) and a second copy is never uploaded;
  * backoff 1 min, 5, 30, 2 h; after 6 tries the job is failed and the owner gets one Telegram line a day at most;
  * a Google sign-in that needs renewing pauses the whole mirror without dropping jobs;
  * deleting a library item trashes the Drive copy (never a permanent delete); changing its collection moves it.
Health-labeled items are skipped unless the owner allows them (/library drive health on); camera and presence labeled items never leave.
A private import (library.PRIVATE_SOURCES, iCloud) never leaves either: not when it arrives, not in "copy existing files", not from a queued job.
"""
import json
import secrets
import socket
import time
import urllib.error
import urllib.parse
import urllib.request

API = 'https://www.googleapis.com/drive/v3'
UPLOAD = 'https://www.googleapis.com/upload/drive/v3'
ROOT_NAME = 'PROCURATOR Library'
FOLDER_MIME = 'application/vnd.google-apps.folder'
BACKOFF = (60, 300, 1800, 7200)
MAX_ATTEMPTS = 6
SIMPLE_LIMIT = 5 * 1024 * 1024
NEVER = ('camera', 'presence')


class DriveError(Exception):
    def __init__(self, message, status=0, uncertain=False):
        super().__init__(message)
        self.status, self.uncertain = status, uncertain


def urllib_http(method, url, headers=None, body=None, timeout=60):
    """(status, lower-cased headers, body bytes). Network failures raise DriveError(uncertain=True) so the caller can check before retrying."""
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()
    except (socket.timeout, TimeoutError, ConnectionError) as e:
        raise DriveError('Google did not answer (%s).' % type(e).__name__, 0, True)
    except urllib.error.URLError as e:
        raise DriveError('Could not reach Google (%s).' % str(e.reason)[:60], 0, isinstance(e.reason, (socket.timeout, TimeoutError, ConnectionError)))


class Mirror:
    def __init__(self, library, oauth_getter, http=urllib_http, now=None, notify=None, log=None):
        """oauth_getter: () -> OAuthStore. notify(text): one Telegram line. log(title, item_id): activity entry."""
        self.lib, self.oauth_getter, self.http = library, oauth_getter, http
        self.now = now or library.now
        self.notify, self.log = notify, log

    # ---------- owner controls ----------
    def cfg(self):
        return self.lib.drive_config()

    def accounts(self):
        return [a for a in self.oauth_getter().accounts('google') if a['status'] in ('active', 'connected')]

    def enable(self, alias=None):
        accts = self.accounts()
        names = [a['alias'] for a in accts]
        if alias is None:
            if len(names) != 1:
                raise ValueError(('Say which Google account: /library drive on ' + ' | '.join(names)) if names else 'Connect Google first (Settings > Connections), then /library drive on.')
            alias = names[0]
        if alias not in names:
            raise ValueError('No connected Google account named "%s". Connected: %s.' % (alias, ', '.join(names) or 'none'))
        self.lib.set_drive_config({'enabled': True, 'alias': alias, 'paused': None})
        return self.status()

    def disable(self):
        self.lib.set_drive_config({'enabled': False})
        return {**self.status(), 'note': 'Mirror off. New files are no longer copied. Copies already in your Drive are left as they are.'}

    def set_health(self, on):
        self.lib.set_drive_config({'health': bool(on)})
        return self.status()

    def pause(self, reason='paused by the owner'):
        self.lib.set_drive_config({'paused': reason})
        return self.status()

    def resume(self):
        self.lib.set_drive_config({'paused': None})
        return self.status()

    def status(self):
        c, counts = self.cfg(), self.lib.drive_counts()
        return {'enabled': c['enabled'], 'alias': c['alias'], 'paused': c['paused'], 'health': c['health'], 'items': counts['items'],
                'queued_jobs': counts['queued_jobs'], 'failed_jobs': counts['failed_jobs'],
                'folder_link': ('https://drive.google.com/drive/folders/' + c['root_id']) if c.get('root_id') else None}

    def sync(self, limit=50):
        """Queue copies of items that have none yet, in pages of `limit`."""
        c = self.cfg()
        if not c['enabled']:
            raise ValueError('The Drive mirror is off. Turn it on with /library drive on.')
        queued = 0
        for iid in self.lib.drive_candidates(c['health'], limit):
            queued += 1 if self._enqueue_upload(self.lib.item(iid)) else 0
        return {'queued': queued, 'more': len(self.lib.drive_candidates(c['health'], 1)) > 0}

    # ---------- library hook ----------
    def _allowed(self, item):
        if self.lib.private(item):
            return False, 'private source'
        labels = set(item.get('labels') or [])
        if labels & set(NEVER):
            return False, 'camera or presence label'
        if 'health' in labels and not self.cfg()['health']:
            return False, 'health'
        return True, ''

    def _enqueue_upload(self, item):
        ok, why = self._allowed(item)
        if not ok:
            self.lib.drive_set(item['id'], 'skipped', why)
            return False
        self.lib.drive_set(item['id'], 'queued', '')
        self.lib.job_add(item['id'], 'upload')
        return True

    def on_change(self, op, item):
        if not self.cfg()['enabled']:
            return
        if op == 'upload':
            self._enqueue_upload(item)
        elif op == 'move' and item.get('drive_id'):
            self.lib.job_add(item['id'], 'move', item['drive_id'])
        elif op == 'trash' and item.get('drive_id'):
            self.lib.job_add(item['id'], 'trash', item['drive_id'])

    # ---------- REST ----------
    def _token(self):
        return self.oauth_getter().access_token('google', self.cfg()['alias'])

    def _call(self, method, url, token, body=None, headers=None, raw=None, ok=(200,)):
        h = {'Authorization': 'Bearer ' + token, **(headers or {})}
        data = raw
        if body is not None:
            data = json.dumps(body).encode()
            h['Content-Type'] = 'application/json; charset=UTF-8'
        status, rh, rb = self.http(method, url, h, data)
        if status == 401:
            raise DriveError('Google refused the sign-in.', 401)
        if status not in ok:
            raise DriveError('Google answered %d.' % status, status)
        try:
            return json.loads(rb.decode() or '{}'), rh
        except ValueError:
            return {}, rh

    def _find(self, token, q):
        out, _ = self._call('GET', API + '/files?' + urllib.parse.urlencode({'q': q, 'fields': 'files(id,name,parents,trashed)', 'spaces': 'drive', 'pageSize': 10}), token)
        return [f for f in out.get('files', []) if not f.get('trashed')]

    def _make_folder(self, token, name, parent=None):
        meta = {'name': name, 'mimeType': FOLDER_MIME}
        if parent:
            meta['parents'] = [parent]
        out, _ = self._call('POST', API + '/files?fields=id', token, meta)
        return out['id']

    def ensure_folder(self, collection, token):
        c = self.cfg()
        root = c.get('root_id')
        if not root:
            found = self._find(token, "name='%s' and mimeType='%s' and trashed=false" % (ROOT_NAME, FOLDER_MIME))
            root = found[0]['id'] if found else self._make_folder(token, ROOT_NAME)
            c = self.lib.set_drive_config({'root_id': root})
        fid = (c.get('folders') or {}).get(collection)
        if not fid:
            found = self._find(token, "name='%s' and mimeType='%s' and '%s' in parents and trashed=false" % (collection.replace("'", ''), FOLDER_MIME, root))
            fid = found[0]['id'] if found else self._make_folder(token, collection, root)
            self.lib.set_drive_config({'folders': {**(c.get('folders') or {}), collection: fid}})
        return fid

    def _forget_folders(self, collection=None):
        c = self.cfg()
        if collection is None:
            self.lib.set_drive_config({'root_id': None, 'folders': {}})
        else:
            self.lib.set_drive_config({'folders': {k: v for k, v in (c.get('folders') or {}).items() if k != collection}})

    def find_by_sha(self, sha, token):
        found = self._find(token, "appProperties has { key='procurator_sha' and value='%s' } and trashed=false" % sha)
        return found[0]['id'] if found else None

    def upload(self, item, token):
        data, held = self.lib.original_bytes(item['id'])
        if self.lib.private(held):
            raise DriveError('This file is never copied to Drive.')
        mime = item.get('mime') or 'application/octet-stream'
        for attempt in (0, 1):
            parent = self.ensure_folder(item['collection'], token)
            meta = {'name': item['title'], 'parents': [parent], 'mimeType': mime,
                    'appProperties': {'procurator_sha': item['sha256'], 'procurator_item': item['id']}}
            try:
                if len(data) <= SIMPLE_LIMIT:
                    b = 'procurator' + secrets.token_hex(8)
                    body = (('--%s\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n' % b).encode() + json.dumps(meta).encode() +
                            ('\r\n--%s\r\nContent-Type: %s\r\n\r\n' % (b, mime)).encode() + data + ('\r\n--%s--' % b).encode())
                    out, _ = self._call('POST', UPLOAD + '/files?uploadType=multipart&fields=id', token, raw=body, headers={'Content-Type': 'multipart/related; boundary=' + b})
                else:
                    _, rh = self._call('POST', UPLOAD + '/files?uploadType=resumable&fields=id', token, meta, headers={'X-Upload-Content-Type': mime})
                    if not rh.get('location'):
                        raise DriveError('Google gave no upload address.', 0)
                    out, _ = self._call('PUT', rh['location'], token, raw=data, headers={'Content-Type': mime}, ok=(200, 201))
                return out['id']
            except DriveError as e:
                if e.status == 404 and attempt == 0:      # a folder was deleted in Drive: forget the ids, find or recreate them, try once more
                    self._forget_folders()
                    continue
                raise
        raise DriveError('Folder could not be recreated.', 404)

    # ---------- worker ----------
    def _pause(self, why):
        self.lib.set_drive_config({'paused': why})
        self._tell('Drive mirror paused: %s' % why)

    def _tell(self, text):
        c = self.cfg()
        day = time.strftime('%Y-%m-%d', time.gmtime(self.now()))
        if c.get('notified_day') == day or not self.notify:
            return
        self.lib.set_drive_config({'notified_day': day})
        try:
            self.notify(text)
        except Exception:
            pass

    def run_once(self, limit=3):
        c = self.cfg()
        if not c['enabled'] or c['paused']:
            return 0
        done = 0
        for job in self.lib.jobs_due(limit):
            try:
                self._do(job)
                done += 1
            except Exception as e:
                if e.__class__.__name__ == 'OAuthError' or (isinstance(e, DriveError) and e.status == 401):
                    self._pause('Google sign-in needs renewing (Settings > Connections).')
                    break
                self._failed(job, e if isinstance(e, DriveError) else DriveError(str(e)[:100]))
        return done

    def _failed(self, job, e):
        tries = job['attempts'] + 1
        uncertain = 'uncertain' if getattr(e, 'uncertain', False) or job['error'] == 'uncertain' else ''
        if tries >= MAX_ATTEMPTS:
            self.lib.job_set(job['id'], status='failed', attempts=tries, error=str(e)[:150])
            if job['op'] == 'upload':
                try:
                    self.lib.drive_set(job['item'], 'failed', str(e)[:150])
                except Exception:
                    pass
            self._tell('Drive mirror could not copy a file after several tries (%s). Check Settings > Connections.' % str(e)[:80])
            return
        self.lib.job_set(job['id'], attempts=tries, next_at=self.now() + BACKOFF[min(tries - 1, len(BACKOFF) - 1)], error=uncertain or str(e)[:150])

    def _do(self, job):
        token = self._token()
        op = job['op']
        if op == 'upload':
            try:
                item = self.lib.item(job['item'])
            except ValueError:
                return self.lib.job_set(job['id'], status='done')
            if item.get('drive_id') and item.get('drive_status') == 'mirrored':
                return self.lib.job_set(job['id'], status='done')
            ok, why = self._allowed(item)       # labels can arrive after the save (a picture's description)
            if not ok:
                self.lib.drive_set(item['id'], 'skipped', why)
                return self.lib.job_set(job['id'], status='done')
            did = self.find_by_sha(item['sha256'], token) if job['error'] == 'uncertain' else None
            if not did:
                try:
                    did = self.upload(item, token)
                except DriveError as e:
                    if e.uncertain:
                        self.lib.drive_set(item['id'], 'uncertain', 'waiting to confirm with Google')
                    raise
            self.lib.drive_set(item['id'], 'mirrored', '', did)
            self.lib.job_set(job['id'], status='done')
            if self.log:
                self.log('Copied to Drive: ' + item['title'][:120], item['id'])
        elif op == 'trash':
            try:
                self._call('PATCH', API + '/files/' + urllib.parse.quote(job['drive_id']) + '?fields=id', token, {'trashed': True})
            except DriveError as e:
                if e.status != 404:
                    raise
            self.lib.job_set(job['id'], status='done')
        elif op == 'move':
            try:
                item = self.lib.item(job['item'])
            except ValueError:
                return self.lib.job_set(job['id'], status='done')
            parent = self.ensure_folder(item['collection'], token)
            cur, _ = self._call('GET', API + '/files/' + urllib.parse.quote(job['drive_id']) + '?fields=parents', token)
            old = ','.join(p for p in cur.get('parents', []) if p != parent)
            if old or parent not in cur.get('parents', []):
                q = urllib.parse.urlencode({'addParents': parent, 'removeParents': old, 'fields': 'id'})
                self._call('PATCH', API + '/files/' + urllib.parse.quote(job['drive_id']) + '?' + q, token, {})
            self.lib.job_set(job['id'], status='done')
