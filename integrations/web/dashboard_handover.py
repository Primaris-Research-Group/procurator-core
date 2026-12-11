"""Dashboard: Handover and research (web 0.57.2).

Pages:  /handover (switch, what apps see, handoffs, hand-off form), /handover/ID (a pack: note, findings, searches, sources, outside work;
        Hand off, End, Download), /handover/ID/download (the zip for Codex, Claude Code or any agent; signed-in session),
        /searches/trail (every search and page read, kept 400 days; the cards stay 30), /searches/ledger?matter=NAME (the research
        ledger: settled, open, dead ends, with Reopen, Recheck, Forget).
API:    POST /api/handover/set (switching on, "all my research" and Drive text need a passkey; switching off and tightening do not),
        POST /api/handover/handoff {id}, POST /api/handover/end {id}, POST /api/handover/perms {grant, perms} (passkey to widen),
        POST /api/research/set {verb, id} (passkey for forget).
A running task handed off here keeps running until the owner pauses it in Telegram (/handover T-N): the dashboard cannot reach the task
engine, which lives in the gateway plugin; the page says so.
"""
import json
import re
import urllib.parse

import dashboard_assets as A

esc = A.esc
PACK = re.compile(r'(T-\d{1,6}|matter:[a-z0-9][a-z0-9-]{1,39}|chat:\d{4}-\d{2}-\d{2})')
WIDEN = ('on', 'share', 'drive_text')


def D():
    import dashboard
    return dashboard


def qget(query, name, default=None):
    """One query parameter, whether the dashboard passes a parsed dict (values or lists) or the raw string."""
    q = query if isinstance(query, dict) else urllib.parse.parse_qs(query or '')
    v = q.get(name, default)
    if isinstance(v, list):
        v = v[0] if v else default
    return v


class HandoverViews:
    # ---------------------------------------------------------------- API
    def handover_api(self, method, parts, body, sid):
        if method != 'POST' or not parts or parts[0] not in ('handover', 'research'):
            return None
        b = body if isinstance(body, dict) else {}
        verb = '/'.join(parts[1:])
        cw = self.broker.handover
        if parts[0] == 'research' and verb == 'set':
            if b.get('verb') == 'forget':
                self.need_passkey(sid)
            r = self.broker.call('research_set', {'verb': b.get('verb'), 'id': b.get('id')}, True)
            return {'ok': True, 'message': '%s: %s.' % (list(r.values())[0], list(r.keys())[0])}
        if verb == 'set':
            widen = (b.get('on') is True) or b.get('share') == 'all' or b.get('drive_text') is True
            if widen:
                self.need_passkey(sid)
            r = self.broker.call('handover_set', {k: v for k, v in b.items() if k in ('on', 'share', 'drive_text', 'docs_text', 'pause_running', 'offer', 'days')}, True)
            return {'ok': True, 'message': 'Saved: %s.' % ', '.join(r['changed'])}
        if verb == 'handoff':
            r = self.broker.call('handover_handoff', {'id': str(b.get('id') or ''), 'apps': [], 'state': 'open'}, True)
            # 0.57.3: a running task is paused for the handoff at its next work session, as /handover T-N does in Telegram. The plugin takes
            # the request from the agents' override queue (it is read at every session boundary).
            paused = ''
            tid = str(r.get('id') or '')
            if re.fullmatch(r'T-\d{1,6}', tid):
                try:
                    self.broker.call('agent_override', {'task': tid, 'field': 'handoff', 'value': 'pause', 'by': 'dashboard'}, True)
                    paused = ' If it is running, it pauses at its next work session.'
                except Exception:
                    paused = ''
            return {'ok': True, 'message': '%s handed off.%s Paste this in Claude, ChatGPT or Codex: %s' % (tid, paused, r['prompt'])}
        if verb == 'end':
            self.broker.call('handover_end', {'id': str(b.get('id') or '')}, True)
            return {'ok': True, 'message': 'Handoff ended.'}
        if verb == 'perms':
            perms = b.get('perms') if isinstance(b.get('perms'), dict) else {}
            if any(v for v in perms.values()):
                self.need_passkey(sid)
            conn = getattr(self.broker, 'connector', None)
            created = None
            if conn:
                g = next((c for c in conn.store.status()['connections'] if c['id'] == b.get('grant')), None)
                created = g['created'] if g else None
            cw.set_perms(str(b.get('grant') or ''), perms, created)
            return {'ok': True, 'message': 'Saved.'}
        return None

    def handover_download(self, rest):
        """(status, bytes, name) for /handover/ID/download, or None when the path is not one."""
        m = re.fullmatch(r'/handover/([^/]+)/download', rest)
        if not m:
            return None
        pid = urllib.parse.unquote(m.group(1))
        if not PACK.fullmatch(pid):
            return 404, b'', ''
        try:
            data = self.broker.handover.export(pid)
        except ValueError:
            return 404, b'', ''
        return 200, data, 'procurator-handover-%s.zip' % re.sub(r'[^A-Za-z0-9-]+', '-', pid)

    # ---------------------------------------------------------------- pages
    def page_handover(self, rest, query, sid):
        if rest == '/handover':
            return self.page_handover_home(), 'handover'
        m = re.fullmatch(r'/handover/([^/]+)', rest)
        if m and PACK.fullmatch(urllib.parse.unquote(m.group(1))):
            return self.page_handover_pack(urllib.parse.unquote(m.group(1))), 'handover'
        return None

    def page_research(self, rest, query, sid):
        if rest == '/searches/trail':
            return self.page_trail(query), 'searches'
        if rest == '/searches/ledger':
            return self.page_ledger(query), 'searches'
        return None

    def handover_settings_card(self):
        try:
            st = self.broker.handover.status()
        except Exception as e:
            return '<section class="card wide"><h2>Handover</h2><p class="msg bad">%s</p></section>' % esc(type(e).__name__)
        s = st['settings']
        btn = lambda body, label, cls='small', confirm='': '<button class="%s" data-post="/handover/set" data-body=\'%s\'%s>%s</button>' % (
            cls, esc(json.dumps(body)), (' data-confirm="%s"' % esc(confirm)) if confirm else '', esc(label))
        rows = [('Handover', 'on' if s['on'] else 'off', btn({'on': not s['on']}, 'Switch off' if s['on'] else 'Switch on (passkey)', 'danger small' if s['on'] else 'primary small',
                                                           'Switch Handover off? Open handoffs close and apps lose the Handover tools.' if s['on'] else '')),
                ('Apps see', 'all my research (open matters)' if s['share'] == 'all' else 'only what I hand off',
                 btn({'share': 'handoff' if s['share'] == 'all' else 'all'}, 'Only what I hand off' if s['share'] == 'all' else 'All my research (passkey)')),
                ('Drive files in packs', 'full text' if s['drive_text'] else 'title, link and quote', btn({'drive_text': not s['drive_text']}, 'Quote only' if s['drive_text'] else 'Full text (passkey)')),
                ('A running task when handed off', 'pauses' if s['pause_running'] else 'keeps running', btn({'pause_running': not s['pause_running']}, 'Keep running' if s['pause_running'] else 'Pause it')),
                ('Offer under finished research', 'on' if s['offer'] else 'off', btn({'offer': not s['offer']}, 'Off' if s['offer'] else 'On')),
                ('Handoffs stay open', '%d days' % s['days'], ' '.join(btn({'days': d}, '%d days' % d) for d in (7, 30, 90) if d != s['days']))]
        kv = ''.join('<b>%s</b><span>%s %s</span>' % (esc(a), esc(b), c) for a, b, c in rows)
        apps = ''
        conn = getattr(self.broker, 'connector', None)
        if conn:
            for c in conn.store.status()['connections']:
                p = self.broker.handover.perms(c['id'], c.get('created'))
                sw = ' '.join('<button class="small%s" data-post="/handover/perms" data-body=\'%s\'>%s %s</button>' % (
                    ' primary' if not v else '', esc(json.dumps({'grant': c['id'], 'perms': {k: not v}})), esc(k), 'on' if v else 'off') for k, v in p.items())
                apps += '<li><b>%s</b> <span class="sub">%s</span> %s</li>' % (esc(c['app']), esc(c['id']), sw)
        return ('<section class="card wide"><h2>Handover (Claude, ChatGPT, Codex)</h2><div class="kv">%s</div>'
                '<h3>Per connected app</h3><ul class="plain">%s</ul>'
                '<p class="sub">Hand off from Telegram (<span class="tg">/handover T-12</span>, <span class="tg">/handover matter NAME</span>) or on '
                '<a href="%s/handover">Handover</a>. Health work never leaves PROCURATOR; Google\'s answers stay on their cards.</p></section>') % (
            kv, apps or '<li class="empty">No app connected (Remote connector card).</li>', D().ROOT)

    def page_handover_home(self):
        root = D().ROOT
        st = self.broker.handover.status()
        hs = ''.join('<li><a href="%s/handover/%s"><b>%s</b></a> · %s · open until %s%s</li>' % (
            root, urllib.parse.quote(h['id']), esc(h['id']), esc(h['state'] or 'open'), esc(str(h['expires'])[:10]),
            (' · opened by ' + esc(', '.join(o['app'] for o in h['opened']))) if h['opened'] else ' · not opened yet') for h in st['handoffs']) \
            or '<li class="empty">Nothing handed off.</li>'
        calls = ''.join('<li>%s · %s · %s · %s</li>' % (esc(c['when']), esc(c['app']), esc(c['tool']), esc(c['pack'])) for c in st['calls']) or '<li class="empty">none yet</li>'
        tasks = ''
        try:
            for d in sorted(self.broker.handover.tasks_window(30), key=lambda d: -(d.get('n') or 0))[:25]:
                tasks += '<li><a href="%s/handover/%s">%s</a> %s <span class="sub">%s%s</span></li>' % (
                    root, d['id'], esc(d['id']), esc(str(d.get('title') or '')[:90]), esc(d.get('status') or ''), (' · ' + esc(d['matter'])) if d.get('matter') else '')
        except Exception:
            tasks = ''
        return ('<div class="grid">%s<section class="card wide"><h2>Handed off</h2><ul class="plain">%s</ul></section>'
                '<section class="card wide"><h2>Recent tasks</h2><ul class="plain">%s</ul><p class="sub">Open one to see its pack and hand it off. '
                'A matter\'s dossier: <span class="tg">/handover matter NAME</span>.</p></section>'
                '<section class="card wide"><h2>Last calls from apps</h2><ul class="plain">%s</ul></section></div>') % (
            self.handover_settings_card(), hs, tasks or '<li class="empty">none</li>', calls)

    def page_handover_pack(self, pid):
        root = D().ROOT
        cw = self.broker.handover
        p = cw.build(pid)
        h = p['head']
        q = urllib.parse.quote(pid)
        live = cw.handed_off(pid)
        acts = ('<button class="small danger" data-post="/handover/end" data-body=\'{"id": "%s"}\'>End handoff</button>' % esc(pid)) if live else \
            ('<button class="primary small" data-post="/handover/handoff" data-body=\'{"id": "%s"}\'>Hand off</button>' % esc(pid))
        running = any(t['status'] in ('queued', 'running') for t in h['tasks'])
        finds = ''.join('<li><b>%s</b> [%s] %s%s%s</li>' % (esc(f['id']), esc(f['status']), esc(f['question']), (' → ' + esc(f['answer'][:400])) if f['answer'] else '',
                                                          ''.join('<div class="sub">conflict (%s): %s</div>' % (esc(', '.join(c['tasks'])), esc(c['answer'][:300])) for c in f.get('conflicts') or []))
                        for f in p['findings']) or '<li class="empty">No findings saved.</li>'
        groups = ''.join('<li>%s: %d searches (%s)</li>' % (esc(g['key']), g['searches'], esc(', '.join(g['tasks']))) for g in p['groups'][:30]) or '<li class="empty">none</li>'
        trail = ''.join('<li>%s · %s · %s%s</li>' % (esc(r['when']), esc(r['tool']), esc(r['query'][:160]),
                                                   (' · <a href="%s">%s</a>' % (esc(r['card_link']), esc(r['card']))) if r.get('card_link') else '') for r in p['trail'][-80:]) \
            or '<li class="empty">none</li>'
        srcs = ''.join('<li><b>%s</b> %s %s%s</li>' % (esc(s['id']), esc(s['kind']), esc(s['title'] or s['ref'][:120]), ' · text kept' if s.get('kept_text') else '')
                       for s in p['sources'][:80]) or '<li class="empty">none</li>'
        outs = ''.join('<li><b>%s</b> from %s (%s): %s%s</li>' % (esc(c['id']), esc(c['app']), esc(c['when']), esc(c['summary']), ' <span class="chip bad">flagged</span>' if c['flagged'] else '')
                       for c in p['outside']) or '<li class="empty">nothing brought back yet</li>'
        return ('<div class="grid"><section class="card wide"><h2>%s</h2><p class="sub">%s · %s · %d findings · %d searches and pages · %d sources%s</p>'
                '<div class="actions">%s <a class="button small" href="%s/handover/%s/download">Download (zip)</a></div>%s'
                '<h3>Prompt for Claude, ChatGPT or Codex</h3><div class="tg" style="white-space:pre-wrap">%s</div>'
                '<h3>Handoff note</h3><div style="white-space:pre-wrap">%s</div></section>'
                '<section class="card wide"><h2>Findings</h2><ul class="plain">%s</ul></section>'
                '<section class="card"><h2>Searches by question</h2><ul class="plain">%s</ul></section>'
                '<section class="card wide"><h2>Trail</h2><ul class="plain">%s</ul><p class="sub">Google\'s answers stay on their cards (30 days).</p></section>'
                '<section class="card wide"><h2>Sources</h2><ul class="plain">%s</ul></section>'
                '<section class="card wide"><h2>Outside work</h2><ul class="plain">%s</ul><p class="sub">Continue here with it: <span class="tg">/handover back %s</span>.</p></section></div>') % (
            esc(h['title']), esc(pid), 'handed off' if live else 'not handed off', h['counts']['findings'], h['counts']['trail'], h['counts']['sources'],
            (' · matter ' + esc(h['matter'])) if h['matter'] else '', acts, root, q,
            ('<p class="sub">This task is still running. Hand off pauses it at its next work session (as <span class="tg">/handover %s</span> '
             'does in Telegram); <span class="tg">/handover back %s</span> resumes it.</p>' % (esc(pid), esc(pid))) if running else '',
            esc(cw.prompt(pid)), esc(p['note']), finds, groups, trail, srcs, outs, esc(pid))

    def page_trail(self, query):
        root = D().ROOT
        matter = qget(query, 'matter')
        rows = self.broker.call('research_trail', {'matter': matter, 'limit': 400}, True)['rows']
        st = self.broker.call('research_status', {'days': 30}, True)
        import time as _t
        items = ''.join('<li>%s · %s · <b>%s</b>%s%s · %s</li>' % (
            esc(_t.strftime('%Y-%m-%d %H:%M', _t.gmtime(r['ts']))), esc(r['tool']), esc(r['query'][:180]), (' · ' + esc(r['task'])) if r['task'] else ' · chat',
            (' · <a href="%s/searches/%s">%s</a>' % (root, esc(r['card'][2:]), esc(r['card']))) if r.get('card') else '',
            esc({'ran': 'ran', 'blocked': 'not run: already answered', 'refused_limit': 'not run: repeat in task', 'bypass': 'recheck'}.get(r['outcome'], r['outcome'])))
            for r in rows) or '<li class="empty">No searches recorded yet.</li>'
        led = ''.join('<li><a href="%s/searches/ledger?matter=%s">%s</a>: %d settled, %d open, %d dead ends</li>' % (
            root, urllib.parse.quote(m), esc(m), c.get('resolved', 0), c.get('open', 0), c.get('dead_end', 0)) for m, c in st['ledger'].items()) or '<li class="empty">none yet</li>'
        return ('<div class="grid"><section class="card"><h2>Research, last 30 days</h2><table>'
                '<tr><td>Searches run</td><td class="num">%d</td></tr><tr><td>Not run (already answered, dead end, repeat)</td><td class="num">%d</td></tr>'
                '<tr><td>Rechecks</td><td class="num">%d</td></tr><tr><td>Repeated questions</td><td class="num">%d%%</td></tr></table>'
                '<h3>Ledgers</h3><ul class="plain">%s</ul></section><section class="card wide"><h2>Trail%s</h2><ul class="plain">%s</ul>'
                '<p class="sub">Every search and page read, kept 400 days. Google\'s answers stay on their cards, which are deleted after 30 days. '
                '<a href="%s/searches">Search cards</a></p></section></div>') % (
            st['searches_run'], st['searches_avoided'], st['bypasses'], round(st['repeat_share'] * 100), led, (' · ' + esc(matter)) if matter else '', items, root)

    def page_ledger(self, query):
        root = D().ROOT
        matter = qget(query, 'matter', '') or ''
        r = self.broker.call('research_ledger', {'matter': matter}, True)
        btn = lambda verb, lid, label, cls='small': '<button class="%s" data-post="/research/set" data-body=\'{"verb": "%s", "id": "%s"}\'>%s</button>' % (cls, verb, esc(lid), label)
        rows = ''.join('<li><b>%s</b> [%s] %s%s%s <div class="actions">%s %s %s</div></li>' % (
            esc(e['id']), esc(e['status']), esc(e['question']), (' → ' + esc(e['answer'][:500])) if e['answer'] else '',
            ('<div class="sub">tried: %s</div>' % esc(' | '.join(e.get('tried') or []))) if e.get('tried') else '',
            btn('reopen', e['id'], 'Reopen'), btn('recheck', e['id'], 'Recheck'), btn('forget', e['id'], 'Forget', 'small danger')) for e in r['entries']) \
            or '<li class="empty">No entries. Tasks add them as they settle questions; /research %s seed drafts them from finished tasks.</li>' % esc(matter)
        return ('<div class="grid"><section class="card wide"><h2>Research ledger: %s</h2><ul class="plain">%s</ul>'
                '<p class="sub">A settled question is not searched again until its recheck date or until you reopen it. '
                '<a href="%s/searches/trail?matter=%s">Trail for this matter</a></p></section></div>') % (esc(matter), rows, root, urllib.parse.quote(matter))
