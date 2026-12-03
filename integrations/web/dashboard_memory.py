"""Dashboard: Memory (web 0.50.0). Search everything PROCURATOR has seen, by source, matter and date; one matter's brief and items;
pin; forget an item, a source, a matter or a phrase; Drive folders indexed ahead of time; open items; retention; the recall test.

Pages:   /memory (search, status, matters, folders, open items, recall test), /memory/item/N, /memory/matter/NAME
API:     POST /api/memory/pin {item, on}                POST /api/memory/forget {item|source|matter|phrase, confirm}  (passkey)
         POST /api/memory/folders {folder, name}         POST /api/memory/folders/remove {folder}
         POST /api/memory/notes/close {id}               POST /api/memory/bench/draft · /bench/save {questions} · /bench/run
Forgetting needs a passkey sign-in and shows the count first. Memory is data; nothing here approves anything.
"""
import json
import re

import dashboard_assets as A
import memory_index as MI

esc = A.esc


def D():
    import dashboard
    return dashboard


class MemoryViews:
    # ---------------------------------------------------------------- API
    def memory_api(self, method, parts, body, sid):
        if not parts or parts[0] != 'memory' or method != 'POST':
            return None
        b = body or {}
        verb = '/'.join(parts[1:])
        if verb == 'pin':
            r = self.broker.call('memory_pin', {'item': b.get('item'), 'on': b.get('on') is not False and b.get('on') != 'false'}, True)
            return {'ok': True, 'message': 'Pinned: kept until you unpin it.' if r['pinned'] else 'Unpinned: kept 400 days from its date.', **r}
        if verb == 'forget':
            what = {k: str(b[k]).strip() for k in ('item', 'source', 'matter', 'phrase') if b.get(k)}
            if not what:
                raise ValueError('Say what to forget.')
            args = {'item': what.get('item'), 'source': what.get('source'), 'matter': what.get('matter')}
            if what.get('phrase'):
                args = {'what': what['phrase']}
            pre = self.broker.call('memory_forget', {**args, 'preview': True}, True)
            n = pre.get('items', 0) + pre.get('recall_turns', 0)
            if str(b.get('confirm') or '') not in ('1', 'on', 'true', 'yes'):
                return {'ok': True, 'message': 'This forgets %d item(s). Tick "Yes, forget them" and press Forget again.' % n, 'preview': pre}
            self.need_passkey(sid)
            r = self.broker.call('memory_forget', args, True)
            return {'ok': True, 'message': 'Forgotten: %d item(s). They will not come back in a search, a memory pack or a folder scan.%s' % (
                r.get('forgotten', 0), (' ' + r['note']) if r.get('note') else ''), **{k: v for k, v in r.items() if k != 'refs'}}
        if verb == 'folders':
            r = self.broker.call('memory_folder_add', {'folder': b.get('folder'), 'name': b.get('name')}, True)
            return {'ok': True, 'message': 'Folder added. ' + r['note']}
        if verb == 'folders/remove':
            r = self.broker.call('memory_folder_remove', {'folder': b.get('folder')}, True)
            return {'ok': True, 'message': 'Folder removed. ' + r['note']}
        if verb == 'notes/close':
            r = self.broker.call('recall_note', {'done_id': int(b.get('id'))}, True)
            return {'ok': True, 'message': 'Open item closed.', **(r if isinstance(r, dict) else {})}
        if verb == 'bench/draft':
            cur = self.broker.call('memory_bench_get', {}, True)
            if cur.get('questions') and str(b.get('replace') or '') not in ('1', 'true'):
                raise ValueError('There are questions already. Edit them below, or tick "replace" to draft new ones.')
            d = self.broker.call('memory_bench_draft', {}, True)
            if not d['questions']:
                raise ValueError('Memory holds too little to draft from yet; try again after a few tasks.')
            self.broker.call('memory_bench_set', {'questions': d['questions']}, True)
            return {'ok': True, 'message': '%d questions drafted. Rewrite each the way you would ask it, then Save.' % len(d['questions'])}
        if verb == 'bench/save':
            r = self.broker.call('memory_bench_set', {'questions': b.get('questions')}, True)
            return {'ok': True, 'message': 'Saved %d questions.' % r['questions']}
        if verb == 'bench/run':
            r = self.broker.call('memory_bench_run', {}, True)
            return {'ok': True, 'message': 'Recall test: %d of %d found in the top 5 (pass mark %d). %s' % (r['found'], r['total'], r['pass_mark'], r['decision'])}
        return None

    # ---------------------------------------------------------------- pages
    def page_memory(self, rest, query, sid):
        if rest == '/memory':
            return self.page_memory_home(query or {}), 'memory'
        m = re.fullmatch(r'/memory/item/(\d{1,9})', rest)
        if m:
            return self.page_memory_item('m#' + m.group(1)), 'memory'
        m = re.fullmatch(r'/memory/matter/([a-z0-9][a-z0-9-]{1,39})', rest)
        if m:
            return self.page_memory_matter(m.group(1)), 'memory'
        return None

    @staticmethod
    def q1(query, k):
        v = (query or {}).get(k)
        if isinstance(v, list):
            v = v[0] if v else ''
        return str(v or '').strip()

    def hit_rows(self, hits):
        root = D().ROOT
        out = []
        for h in hits:
            if h['source'] == 'library':
                where = '<a href="%s/library">library</a>' % root
            else:
                where = '<a href="%s/memory/item/%s">%s</a>' % (root, esc(h['id'][2:]), esc(h['id']))
            # 0.50.1: a source label as a plain chip (A.chip uses the label as a CSS class, and "chat" is the Composer's chat window), and a
            # chat hit titled by its first words instead of "Chat".
            title = h.get('title') or ''
            if h['source'] in ('chat', 'digest', 'note') and title in ('', 'Chat', 'Nightly summary') or not title:
                title = re.sub(r'[«»]', '', h.get('text') or '').strip()[:90] or h.get('label') or ''
            out.append('<li><b>%s</b> <span class="chip">%s</span> · %s%s%s%s<div class="sub">%s</div></li>' % (
                esc(title), esc(h.get('label') or h['source']), esc(h.get('when') or h.get('date') or ''),
                (' · <a href="%s/memory/matter/%s">%s</a>' % (root, esc(h['matter']), esc(h['matter']))) if h.get('matter') else '',
                ' · ' + where, ' <span class="chip bad">flagged</span>' if h.get('flagged') else (' <span class="chip">pinned</span>' if h.get('pinned') else ''),
                esc(h.get('text') or '')))
        return ''.join(out) or '<li class="empty">Nothing matches.</li>'

    def page_memory_home(self, query):
        root = D().ROOT
        q, src, mat, aft, bef = (self.q1(query, k) for k in ('q', 'source', 'matter', 'after', 'before'))
        results = ''
        if q or src or mat or aft or bef:
            try:
                r = self.broker.call('memory_search', {'query': q, 'source': src or None, 'matter': mat or None, 'after': aft or None, 'before': bef or None, 'limit': 25}, False)
                results = '<section class="card wide"><h2>Results</h2><ul class="plain">%s</ul></section>' % self.hit_rows(r['hits'])
            except ValueError as e:
                results = '<section class="card wide"><h2>Results</h2><p class="bad">%s</p></section>' % esc(str(e))
        st = self.broker.call('memory_status', {}, True)
        opts = '<option value="">any</option>' + ''.join('<option value="%s"%s>%s</option>' % (s, ' selected' if s == src else '', esc(MI.LABELS.get(s, s))) for s in MI.SEARCH_SOURCES)
        form = ('<form method="get" action="%s/memory" class="kv"><label>Words <input type="search" name="q" value="%s" style="width:20em"></label>'
                '<label>Source <select name="source">%s</select></label><label>Matter <input name="matter" value="%s" style="width:10em" placeholder="lease-dispute"></label>'
                '<label>From <input type="date" name="after" value="%s"></label><label>To <input type="date" name="before" value="%s"></label>'
                '<button class="primary">Search</button></form>') % (root, esc(q), opts, esc(mat), esc(aft), esc(bef))
        srows = ''.join('<tr><td>%s</td><td>%d</td><td>%s</td><td>%s</td></tr>' % (esc(MI.LABELS.get(k, k)), v['items'], esc(v['oldest']), esc(v['newest']))
                        for k, v in sorted(st['by_source'].items())) or '<tr><td colspan="4" class="empty">Nothing indexed yet%s.</td></tr>' % (
                            '' if st.get('backfilled') else ': the first indexing runs a minute after the broker starts')
        status = ('<section class="card"><h2>What is kept</h2><p class="sub">Chats, tasks and everything else are kept %d days (pinned items until you unpin them); '
                  'web pages a task read but did not cite, %d days. Health content is never indexed.</p>'
                  '<table><thead><tr><th>Source</th><th>Items</th><th>Oldest</th><th>Newest</th></tr></thead><tbody>%s</tbody></table>'
                  '<p class="sub">%d Drive documents saved (%d versions, %s) · %d pinned · %d flagged · %d forgotten · %d matter briefs · index %s</p></section>') % (
            st['keep_days'], st['web_days'], srows, st['snapshots']['files'], st['snapshots']['versions'], A.fmt_bytes(st['snapshots']['bytes']),
            st['pinned'], st['flagged'], st['forgotten'], st['briefs'], A.fmt_bytes(st['bytes'] or 0))
        ms = self.broker.call('memory_matters', {}, True)['matters']
        mrows = ''.join('<li><a href="%s/memory/matter/%s"><b>%s</b></a> · %d items</li>' % (root, esc(m['matter']), esc(m['matter']), m['items']) for m in ms) \
            or '<li class="empty">No items tied to a matter yet (a task on a matter, or a chat naming one, ties them).</li>'
        folders = self.broker.call('memory_folders', {}, True)['folders']
        frows = ''.join('<li><b>%s</b> · %s files seen · %s read%s%s <button class="small" data-post="/memory/folders/remove" data-body=\'%s\' data-confirm="Stop indexing this folder? Documents already read stay in memory.">Remove</button></li>' % (
            esc(f.get('name') or f['folder_id']), f.get('files') or 0, f.get('read') or 0,
            (' · last scan ' + esc(MI.when(f['last_scan']))) if f.get('last_scan') else ' · not scanned yet',
            (' · <span class="bad">%s</span>' % esc(f['error'])) if f.get('error') else '', esc(json.dumps({'folder': f['folder_id']}))) for f in folders) \
            or '<li class="empty">None yet.</li>'
        fcard = ('<section class="card"><h2>Drive folders indexed ahead of time</h2><p class="sub">Read every night between 1 and 4 AM: new or changed files, %d a night, '
                 'two levels deep. Their text is kept as dated snapshots.</p><ul class="plain">%s</ul>'
                 '<form data-post="/memory/folders" data-msg="#msg" class="kv"><label>Folder link <input name="folder" required style="width:22em" placeholder="https://drive.google.com/drive/folders/…"></label>'
                 '<label>Name <input name="name" style="width:10em"></label><button class="small">Add</button></form></section>') % (MI.FOLDER_FILES_PER_NIGHT, frows)
        try:
            with self.broker.recall.db() as db:
                opens = db.execute("SELECT id, text, created FROM notes WHERE kind='open_item' AND status='active' ORDER BY created DESC LIMIT 100").fetchall()
        except Exception:
            opens = []
        orows = ''.join('<li>%s <span class="sub">(%s)</span> <button class="small" data-post="/memory/notes/close" data-body=\'%s\'>Done</button></li>' % (
            esc(o['text']), esc(MI.when(o['created'])), esc(json.dumps({'id': o['id']}))) for o in opens) or '<li class="empty">No open items.</li>'
        ocard = '<section class="card"><h2>Open items (%d)</h2><ul class="plain">%s</ul></section>' % (len(opens), orows)
        bench = self.broker.call('memory_bench_get', {}, True)
        last = bench['runs'][-1] if bench.get('runs') else None
        btext = json.dumps(bench.get('questions') or [], indent=1, ensure_ascii=False)
        lastline = ('Last run %s: <b>%d of %d</b> found (pass mark %d) · not stored %d · filtered out %d · other words %d. %s' % (
            esc(MI.when(last['at'])), last['found'], last['total'], last['pass_mark'], last['misses']['not stored'], last['misses']['filtered out'],
            last['misses']['other words'], esc(last['decision']))) if last else 'Not run yet.'
        bcard = ('<section class="card wide"><h2>Recall test</h2><p class="sub">Questions with the item that should answer each (kept on the server only). '
                 'The run is code only: is that item in the top 5? It decides whether search by meaning is added in 0.50.1.</p><p>%s</p>'
                 '<div class="actions"><button data-post="/memory/bench/draft">Draft questions from memory</button> '
                 '<button class="primary" data-post="/memory/bench/run">Run the test</button></div>'
                 '<form data-post="/memory/bench/save" data-msg="#msg"><textarea class="full" name="questions" rows="10" aria-label="Recall questions (JSON)">%s</textarea>'
                 '<button class="small">Save questions</button></form></section>') % (lastline, esc(btext))
        forget = ('<section class="card"><h2>Forget</h2><p class="sub">Everything containing a phrase, in every source (chats, notes, tasks, documents, pages). '
                  'Needs a passkey sign-in. The count is shown first.</p><form data-post="/memory/forget" data-msg="#msg" data-reload="no" class="kv">'
                  '<label>Phrase <input name="phrase" required minlength="3" style="width:16em"></label><label><input type="checkbox" name="confirm" value="1"> Yes, forget them</label>'
                  '<button class="small">Forget</button></form></section>')
        return ('<div class="grid"><section class="card wide"><h2>Memory</h2><p class="sub">One search over what PROCURATOR has seen: chats, nightly summaries, notes, background tasks, '
                'Drive documents it read, web pages, emails and other sources tasks cited, calls, and your library. Each item has a source and a date. '
                'In Telegram: <span class="tg">/memory find WORDS in:task matter:NAME</span>.</p>%s</section>%s%s%s<section class="card"><h2>Matters</h2><ul class="plain">%s</ul></section>%s%s%s</div>') % (
            form, results, status, forget, mrows, fcard + self.sync_card(), ocard, bcard)

    def sync_card(self):
        """0.51.1: the nightly ChatGPT and Claude mirror on the PC (ai_mirror.py). Read-only here; changes are /sync in Telegram."""
        try:
            s = self.broker.call('sync_status', {}, True)
            rows = ''
            for k, v in s['services'].items():
                name = {'chatgpt': 'ChatGPT', 'claude': 'Claude'}.get(k, k)
                state = 'off' if not v['on'] else 'sign-in needed' if not v['ready'] else ('paused: ' + v['paused']) if v['paused'] else 'on'
                r = v.get('last_run')
                c = (r or {}).get('counts') or {}
                last = ('last run %s: %d new, %d updated, %d unchanged%s' % (esc(D().when(r['started'])), c.get('new', 0), c.get('updated', 0), c.get('unchanged', 0),
                                                                           (' · ' + esc(r['note'])) if r.get('note') else '')) if r else 'no run yet'
                rows += '<li><b>%s</b> %s <span class="sub">%d mirrored · %s</span></li>' % (esc(name), A.chip(state.split(':')[0], '' if state in ('on', 'off') else 'warn') + ((' <span class="sub">%s</span>' % esc(v['paused'])) if v['paused'] else ''), v.get('mirrored', 0), last)
            return ('<section class="card"><h2>Chat mirror (ChatGPT, Claude)</h2><p class="sub">Every night 1-4 AM Eastern on the %s (%s): new and changed '
                    'conversations, at most %d chats and %d minutes per service, read-only in their own Chrome profiles. Change it in Telegram: '
                    '<span class="tg">/sync</span>.</p><ul class="plain">%s</ul></section>') % (
                        'Mac' if s['machine'] == 'mac' else 'PC', 'online' if s['machine_online'] else 'offline', s['limits']['chats'], s['limits']['minutes'], rows)
        except Exception as e:
            return '<section class="card"><h2>Chat mirror</h2><p class="sub">%s</p></section>' % esc(type(e).__name__)

    def page_memory_item(self, item):
        root = D().ROOT
        try:
            r = self.broker.call('memory_read', {'item': item, 'max_chars': 20000}, False)
        except ValueError as e:
            return '<div class="grid"><section class="card wide"><h2>Memory item</h2><p class="bad">%s</p></section></div>' % esc(str(e))
        n = item[2:]
        pre = self.broker.call('memory_forget', {'item': item, 'preview': True}, True)
        task_link = ''
        if r['source'] == 'task':
            task_link = ' · Telegram: <span class="tg">/job %s</span>' % esc(r['ref'])
        link = (' · <a href="%s" rel="noopener noreferrer" target="_blank">open</a>' % esc(r['link'])) if str(r.get('link', '')).startswith('https://') else ''
        return ('<div class="grid"><section class="card wide"><h2>%s</h2><p class="sub">%s · %s%s%s%s · <a href="%s/memory">back to Memory</a></p>%s%s'
                '<pre class="wrap">%s</pre>%s<div class="actions"><button data-post="/memory/pin" data-body=\'{"item":"%s","on":true}\'>Pin</button> '
                '<button data-post="/memory/pin" data-body=\'{"item":"%s","on":false}\'>Unpin</button> '
                '<button class="danger" data-post="/memory/forget" data-body=\'{"item":"%s","confirm":"1"}\' data-confirm="Forget this %s (%d index entries) everywhere? This needs a passkey and cannot be undone.">Forget</button></div></section></div>') % (
            esc(r['title'] if r.get('title') not in (None, '', 'Chat') else r['label'].capitalize()), '<span class="chip">%s</span>' % esc(r['label']), esc(r['when']),
            (' · <a href="%s/memory/matter/%s">%s</a>' % (root, esc(r['matter']), esc(r['matter']))) if r.get('matter') else '', task_link, link, root,
            ('<p class="bad">%s</p>' % esc(r['flagged'])) if r.get('flagged') else '', ('<p class="sub">%s</p>' % esc(r['dated'])) if r.get('dated') else '',
            esc(r['text']), ('<p class="sub">Showing the first %d of %d characters.</p>' % (len(r['text']), r['chars'])) if r.get('next_offset') else '',
            esc(item), esc(item), esc(item), esc(r['label']), pre.get('items', 0))

    def page_memory_matter(self, matter):
        root = D().ROOT
        brief = self.broker.call('memory_brief_get', {'matter': matter}, True)['brief']
        items = self.broker.call('memory_items', {'matter': matter, 'limit': 100}, True)['items']
        groups = {}
        for h in items:
            groups.setdefault(h['label'], []).append(h)
        sections = ''.join('<section class="card"><h2>%s (%d)</h2><ul class="plain">%s</ul></section>' % (esc(k.capitalize()), len(v), self.hit_rows(v[:25]))
                           for k, v in sorted(groups.items())) or '<section class="card"><p class="empty">Nothing in memory for this matter yet.</p></section>'
        pre = self.broker.call('memory_forget', {'matter': matter, 'preview': True}, True)
        btxt = ('<p class="sub">Written %s (it is rewritten the night after something changes).</p><pre class="wrap">%s</pre>' % (esc(MI.when(brief['at'])), esc(brief['text']))) \
            if brief else '<p class="empty">No brief yet: one is written the night after this matter gets a new item.</p>'
        return ('<div class="grid"><section class="card wide"><h2>%s</h2><p class="sub">Fact sheet and deadlines: <span class="tg">/matter %s</span> · '
                '<a href="%s/memory?matter=%s">search this matter</a> · <a href="%s/memory">back to Memory</a></p><h3>Brief</h3>%s'
                '<div class="actions"><button class="danger" data-post="/memory/forget" data-body=\'%s\' data-confirm="Forget all %d memory entries of %s? The fact sheet stays (/matter %s remove deletes it). Needs a passkey.">Forget this matter in memory</button></div></section>%s</div>') % (
            esc(matter), esc(matter), root, esc(matter), root, btxt, esc(json.dumps({'matter': matter, 'confirm': '1'})), pre.get('items', 0), esc(matter), esc(matter), sections)
