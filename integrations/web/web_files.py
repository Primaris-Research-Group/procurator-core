"""Files from the web into the owner's library (web 0.59.15, Dec 27 2026).

A document that was open on a website was wanted in the library, to be sent into the chat. The browser had
downloaded it and the assistant had read it, but only its text had travelled to this server: the file stayed in the PC's Downloads
folder, the library had nothing, and the assistant offered a copy it had no way to make.

Three ways a file gets here, all in one place:
    a step downloads it      every browser step names places in the inbox for up to three files (slots); the driver puts them there and
                             after_step files them in the library
    it is open in a tab      web_save_file, from=page: the PDF in the tab, in the page, or in a tab the page opened
    it is on the computer    web_save_file, from=downloads: the PC's or Mac's own Downloads folder, by name; nothing else on it

Every file ends as a library item, so the Library tab, library_read and chat_send_file (into the owner's Telegram chat) work on it as
on any other. Nothing goes anywhere else from here. What a browser of a health portal downloads is not filed by itself (such browsers
keep nothing); the owner can ask for it. Standard library only."""
import json
import os
import re
import secrets
import time
import urllib.parse

import chat_file

SLOTS = 3
MAX = 25 * 1024 * 1024             # the library's limit for one file
NEED = '1.9.8'                     # the browser program that sends files
OLD = ('The browser program on the owner\'s %s is too old to send files: it needs version ' + NEED + '. The file stayed on that computer. Tell him to run the new installer there once '
       '(dashboard, Machines), or to attach the file here himself. Do not offer to copy or save it in another way.')
SAVED = ('"%s" is in the owner\'s library now, item %s. To put the file itself into his chat, call chat_send_file with item=%s. Tell him in one line that it is saved.')
WHY = {'too_large': 'it is larger than the 25 MB the library takes', 'failed': 'it could not be sent from that computer', 'not_finished': 'it had not finished downloading when the step ended',
       'download_failed': 'the download failed', 'fetch_failed': 'the browser would not hand it over', 'timeout': 'it took too long', 'not_a_pdf': 'it is not a PDF', 'empty': 'it is empty'}


def version(text):
    v = re.match(r'(\d+)\.(\d+)\.(\d+)', str(text or ''))
    return tuple(int(x) for x in v.groups()) if v else None


def pretty(name, title=''):
    """A file name for the library: the file's own; for a document without one, the page's title."""
    n = str(name or '').strip() or re.sub(r'\s*[|·–-]\s*(?:google chrome|chromium)$', '', str(title or ''), flags=re.I).strip()
    return chat_file.file_name(n or 'Document from the web', '' if str(name or '').strip() else 'application/pdf')


class WebFiles:
    def __init__(self, b, run):
        self.b, self.inbox = b, run / 'inbox'

    # ---------- places in the inbox
    def slots(self, s, n=SLOTS):
        """Places for the files a step may download. None for practice pages, and for a browser on a health portal."""
        if s.get('practice') or s.get('project_source') or self.b.health_session(s) or not self.inbox.is_dir():
            return []
        return [str(self.inbox / ('web-' + secrets.token_hex(16) + '.bin')) for _ in range(n)]

    def take(self, path):
        """The bytes at one of our own places, which is emptied. None: nothing arrived."""
        p = self.inbox / os.path.basename(str(path))
        if not re.fullmatch(r'web-[a-f0-9]{32}\.bin', p.name):
            return None
        try:
            if p.is_symlink() or not p.is_file() or not 0 < p.stat().st_size <= MAX:
                return None
            return p.read_bytes()
        except OSError:
            return None
        finally:
            try:
                p.unlink()
            except OSError:
                pass

    def sweep(self, paths=(), older=3600):
        """Our own places that were not used, and any left behind by a run that was cut short."""
        for x in paths:
            try:
                os.unlink(x)
            except OSError:
                pass
        try:
            for p in self.inbox.glob('web-*.bin'):
                if time.time() - p.lstat().st_mtime > older:
                    p.unlink()
        except OSError:
            pass

    # ---------- into the library
    def file(self, raw, name, where, title=''):
        """One file as a library item, or the reason it could not be filed (never an exception: the step it came from stands)."""
        shown = pretty(name, title)
        try:
            it = self.b.library_parts().capture(raw, shown, source='web', origin_ref=('web:' + re.sub(r'[^A-Za-z0-9.-]', '', str(where or '')))[:80])
        except Exception as e:
            return {'saved': False, 'name': shown, 'reason': str(e)[:200] if isinstance(e, ValueError) else 'the library could not keep it'}
        try:
            self.b.log({'key': 'webfile-%s' % it['id'], 'kind': 'other', 'title': 'File from the web saved in the library: ' + it['title'][:140], 'status': 'completed',
                        'details': '%s, from %s.' % (chat_file.size_text(len(raw)), str(where or 'the browser')[:120])}, 'web')
        except Exception:
            pass
        return {'saved': True, 'item': it['id'], 'name': it['title'], 'size': chat_file.size_text(len(raw)), **({'already': True} if it.get('duplicate') else {})}

    def after_step(self, s, result, places):
        """What a step downloaded, filed. Each entry of snapshot.downloads says what became of its file, and the page text says it first."""
        snap = result.get('snapshot') if isinstance(result, dict) and isinstance(result.get('snapshot'), dict) else None
        rows = [d for d in (snap or {}).get('downloads') or [] if isinstance(d, dict)] if snap else []
        lines = []
        try:
            host = (urllib.parse.urlsplit(str((snap or {}).get('url') or '')).hostname or '')[:120]
            for d in rows:
                slot = d.pop('slot', None)
                raw = self.take(places[slot]) if isinstance(slot, int) and 0 <= slot < len(places) else None
                name = str(d.get('name') or 'file')[:120]
                if raw:
                    out = self.file(raw, name, host)
                    d['library'] = out.get('item') or False
                    lines.append(SAVED % (out['name'][:120], out['item'], out['item']) if out['saved'] else '"%s" was not saved in the library: %s.' % (name, out['reason'].rstrip('.')))
                elif not places:
                    d['library'] = False
                    if self.b.health_session(s):
                        lines.append('"%s" comes from a health portal, so it was not saved by itself. If the owner asks for it, call web_save_file with from=downloads.' % name)
                elif d.get('error') in ('download_failed', 'not_finished') or d.get('not_sent'):
                    d['library'] = False
                    lines.append('"%s" was not saved in the library: %s.%s' % (name, WHY.get(d.get('not_sent') or d.get('error'), 'it did not arrive'),
                                 ' It is in that computer\'s Downloads folder.' if d.get('saved_as') else ''))
                else:
                    d['library'] = False
                    lines.append('"%s" was not saved in the library. ' % name + OLD % self.noun(s))
        except Exception as e:
            lines.append('What this step downloaded could not be saved in the library (%s).' % type(e).__name__)
        finally:
            self.sweep(places)
        if lines and isinstance(snap.get('text'), str):
            snap['text'] = '[' + ' '.join(lines) + ']\n' + snap['text']
        if lines:
            result['note'] = ((result.get('note') or '') + ' ' + ' '.join(lines)).strip()
        return result

    def noun(self, s):
        pid = str((s or {}).get('provider_id') or '')
        return self.b.lanes.noun(pid.split(':')[1]) if pid.startswith('home:') and pid.count(':') > 1 else 'computer'

    # ---------- the tool
    def call(self, a):
        """web_save_file. from=page: {id}. from=downloads: {name: words or the exact name, machine: pc|mac}."""
        if set(a) - {'id', 'from', 'name', 'machine'}:
            raise ValueError('web_save_file takes from, id, name and machine.')
        way = a.get('from') or ('page' if a.get('id') else 'downloads')
        if way == 'page':
            return self.from_page(a)
        if way == 'downloads':
            return self.from_downloads(a)
        raise ValueError('from is "page" (a PDF that is open in the browser) or "downloads" (a file in the computer\'s Downloads folder).')

    def done(self, out):
        if not out['saved']:
            return {**out, 'note': 'It was not saved: %s. Tell the owner in one line.' % out['reason'].rstrip('.')}
        return {**out, 'note': SAVED % (out['name'][:120], out['item'], out['item'])}

    def from_page(self, a):
        s = self.b.session(a.get('id'))
        if s.get('practice') or s.get('project_source'):
            raise ValueError('That browser has no files to save.')
        place = str(self.inbox / ('web-' + secrets.token_hex(16) + '.bin'))
        try:
            r = self.b.provider.run(s, 'save_file', save_to=place)
            r = r if isinstance(r, dict) else {}
            if r.get('ok'):
                raw = self.take(place)
                f = r.get('file') or {}
                if not raw:
                    return {'saved': False, 'note': 'The document did not reach the server. Try once more; if it fails again tell the owner in one line.'}
                return self.done(self.file(raw, f.get('name'), urllib.parse.urlsplit(str(r.get('url') or '')).hostname or '', title=f.get('title')))
        finally:
            self.sweep([place])
        kind = r.get('kind')
        if kind == 'no_document':
            return {'saved': False, 'note': 'No PDF is open in this browser. If the page has a Download button, press it (web_browser_prepare, then web_browser_review): what it downloads is saved in the library by itself.'}
        if kind == 'save_failed':
            return {'saved': False, 'note': 'The document was not saved: %s. If the page has a Download button, press that instead: what it downloads is saved by itself.' % WHY.get(r.get('reason'), 'the browser would not hand it over')}
        if kind in ('unsupported_on_home_browser', 'unconfirmed') and str(s.get('provider_id') or '').startswith('home:') and self.old(s['provider_id'].split(':')[1]):
            return {'saved': False, 'note': OLD % self.noun(s)}
        return {'saved': False, 'kind': kind, 'note': 'The document was not saved (%s). Read the page and try once more.' % (kind or 'no answer')}

    def old(self, machine):
        m = next((x for x in self.b.lanes.machines() if x['name'] == machine), None)
        have = version((m or {}).get('version'))
        return bool(have) and have < version(NEED)

    def from_downloads(self, a):
        want = self.b.lanes.named(a['machine']) if a.get('machine') else None
        if not want and a.get('id'):
            pid = str(self.b.session(a['id']).get('provider_id') or '')
            want = pid.split(':')[1] if pid.startswith('home:') else None
        m = self.b.lanes.pick_machine(None, want)
        if not m:
            raise ValueError(self.b.lanes.offline_text_for(want))
        noun = self.b.lanes.noun(m)
        if self.old(m['name']):
            return {'saved': False, 'note': OLD % noun}
        name = re.sub(r'\s+', ' ', str(a.get('name') or '')).strip()[:200]
        rows = self.ask(m, {'find': ''})
        if rows is None:
            return {'saved': False, 'note': self.b.lanes.no_answer_text(m)}
        files = rows.get('files') or []
        hit = next((f for f in files if f['name'] == name), None)
        if name and not hit:
            rows = self.ask(m, {'find': name}) or {}
            found = rows.get('files') or []
            hit = next((f for f in found if chat_file.plain(f['name']) == chat_file.plain(name)), None) or (found[0] if len(found) == 1 else None)
            files = found or files
            if not hit:
                return {'saved': False, 'machine': noun, 'files': self.listed(files), 'note': ('Several files in the %s\'s Downloads folder have these words. Call again with name set to the exact name of the one the owner means (the newest is first), or ask which.' % noun)
                        if found else ('No file in the %s\'s Downloads folder has these words in its name. These are the newest ones there; call again with the exact name if one of them is meant, else ask the owner.' % noun)}
        if not name:
            return {'saved': False, 'machine': noun, 'files': self.listed(files), 'note': 'The newest files in the %s\'s Downloads folder. Call again with name set to the exact name of the one the owner means.' % noun if files else 'The %s\'s Downloads folder has no file that can be saved.' % noun}
        place = str(self.inbox / ('web-' + secrets.token_hex(16) + '.bin'))
        try:
            r = self.ask(m, {'name': hit['name'], 'to': place}, timeout=120)
            raw = self.take(place) if r and r.get('ok') else None
        finally:
            self.sweep([place])
        if not raw:
            why = WHY.get((r or {}).get('kind'))
            return {'saved': False, 'name': hit['name'], 'note': 'It was not saved: %s. Tell the owner in one line.' % (why or 'the file did not arrive from the %s' % noun)}
        return self.done(self.file(raw, hit['name'], 'Downloads on the ' + noun))

    @staticmethod
    def listed(files):
        return [{'name': str(f.get('name'))[:200], 'size': chat_file.size_text(int(f.get('bytes') or 0)), 'date': time.strftime('%Y-%m-%d', time.gmtime(int(f.get('at') or 0)))} for f in files[:12]]

    def ask(self, m, payload, timeout=30):
        out, state = self.b.lanes.submit(m['name'], 'downloads', payload, timeout=timeout)
        if state != 'ok':
            return None
        try:
            r = json.loads(out)
        except (TypeError, ValueError):
            return None
        return r if isinstance(r, dict) else None
