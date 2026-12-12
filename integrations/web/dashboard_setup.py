"""Dashboard › Setup (0.57.4): the Install Manager's ordered guide (setup_guide.py).

One row per setup module, in order: done, or the one next step with its button, link, Telegram command or server command.
"Check everything" runs each module's live check (keys, HTTPS, Telegram, mail) and keeps the answers for ten minutes.
Nothing on this page grants or changes anything: every writing step lives on its own page (setup link, passkeys, vault,
accounts) with its own rules. No secret is read into the page.

Routes: /setup.   API: GET setup · POST setup/check.
"""
import time

import dashboard_assets as A

esc = A.esc
CHECK_KEEP_S = 600
TONE = {'done': 'ready', 'todo': 'needed', 'optional': 'optional', 'attention': 'attention', 'waiting': 'waiting', 'n/a': ''}
WORD = {'done': 'done', 'todo': 'to do', 'optional': 'optional', 'attention': 'needs attention', 'waiting': 'waiting', 'n/a': 'n/a'}


def D():
    import dashboard
    return dashboard


class SetupViews:
    def setup_live(self):
        """The answers only the running services have, asked the way the rest of the dashboard asks them."""
        def google():
            try:
                return next((p for p in self.broker.call('oauth_list', {}, True).get('providers', []) if p.get('id') == 'google'), {})
            except Exception:
                return {}

        def refused():
            try:
                return any(r.get('provider') == 'anthropic' for r in self.broker.providers.status().get('refused', []))
            except Exception:
                return False
        return {'mail_status': self.mail_status, 'google': google, 'key_refused': refused}

    def setup_rows(self, fresh_check=False):
        import setup_guide
        sg = setup_guide.SetupGuide(live=self.setup_live())
        if fresh_check:
            out = sg.call('setup_check', {}, True)
            self._setup_checked = (time.time(), out)
            return out
        kept = getattr(self, '_setup_checked', None)
        if kept and kept[0] > time.time() - CHECK_KEEP_S:
            return kept[1]
        return sg.call('setup_guide', {}, True)

    def setup_api(self, method, parts, body, sid):
        if parts == ['setup'] and method == 'GET':
            return self.setup_rows()
        if parts == ['setup', 'check'] and method == 'POST':
            out = self.setup_rows(fresh_check=True)
            bad = [r['title'] for r in out['rows'] if r.get('test') and not r['test']['ok']]
            return {'checked': sum(1 for r in out['rows'] if r.get('test')), 'failed': bad}
        return None

    def key_expiry_words(self):
        try:
            keys = self.broker.providers.status()
        except Exception:
            return ''
        soon = next((e for e in keys.get('expiry', []) if e.get('provider') == 'anthropic'), None)
        if not soon:
            return ' No expiry date kept: send /keyexpiry anthropic YYYY-MM-DD in Telegram to be warned before it lapses.'
        d = soon['days_left']
        return ' Expires %s (%s).' % (soon['expires'], 'today' if d == 0 else ('%d days ago' % -d if d < 0 else 'in %d days' % d))

    def setup_next_html(self, n):
        root = D().ROOT
        bits = []
        if n.get('text'):
            bits.append(esc(n['text']))
        if n.get('href'):
            bits.append('<a class="small btn" href="%s%s">Open</a>' % (root, esc(n['href'])))
        if n.get('telegram'):
            bits.append('Send <span class="tg">%s</span> to your bot.' % esc(n['telegram']))
        if n.get('command'):
            bits.append('On the server: <span class="tg">%s</span>' % esc(n['command']))
        return ' '.join(bits)

    def page_setup(self):
        out = self.setup_rows()
        rows, c = out['rows'], out['counts']
        items = []
        first = c.get('next')
        for r in rows:
            if r['status'] == 'n/a':
                continue
            summary = r['summary'] + (self.key_expiry_words() if r['id'] == 'model' and r['status'] == 'done' else '')
            body = '<div class="sub">%s</div>' % esc(summary)
            n = r.get('next') or {}
            if r['status'] in ('todo', 'attention', 'optional') and n:
                body += '<div class="sub">%s</div>' % self.setup_next_html(n)
            t = r.get('test')
            if t:
                body += '<div class="sub">%s %s%s</div>' % (A.chip('check ok' if t['ok'] else 'check failed', '' if t['ok'] else 'bad'), esc(t['text']),
                                                          (' <b>Fix:</b> ' + esc(t['repair'])) if t.get('repair') else '')
            kind = '' if r['kind'] in ('required', 'recommended') else ' <span class="sub">(%s)</span>' % esc(r['kind'])
            items.append('<li id="setup-%s"%s><b>%s</b>%s %s%s</li>' % (
                esc(r['id']), ' class="next"' if r['id'] == first else '', esc(r['title']), kind,
                A.chip(WORD[r['status']], TONE[r['status']]), body))
        head = '%d of %d required and %d of %d recommended parts done%s.' % (
            c['required_done'], c['required'], c['recommended_done'], c['recommended'], (' · %d need attention' % c['attention']) if c['attention'] else '')
        nxt = next((r for r in rows if r['id'] == first), None)
        lead = ('<p><b>Next:</b> %s — %s</p>' % (esc(nxt['title']), self.setup_next_html(nxt.get('next') or {}))) if nxt else '<p><b>Everything needed is set up.</b></p>'
        checked = getattr(self, '_setup_checked', None)
        when = ('Last checked %s.' % time.strftime('%H:%M', time.localtime(checked[0]))) if checked and checked[0] > time.time() - CHECK_KEEP_S else 'Not checked live yet.'
        return ('<div class="grid"><section class="card wide"><h2>Setup</h2><p class="small">%s Release %s.</p>%s'
                '<div class="actions"><button class="small" data-post="/setup/check" data-body="{}">Check everything</button> <span class="sub">%s '
                'The check calls each service (about 20 seconds). The same list: <span class="tg">/setup</span> in Telegram, '
                '<span class="tg">sudo procurator doctor</span> on the server.</span></div>'
                '<ol class="steps setup-guide">%s</ol></section></div>') % (esc(head), esc(out.get('release', '')), lead, esc(when), ''.join(items))

    # ---------------------------------------------------------------- 0.57.4: add a computer with a join code (machine_join.py)
    def join_api(self, method, parts, body, sid):
        if not parts or parts[0] != 'machines' or len(parts) < 2 or parts[1] not in ('join', 'joins'):
            return None
        if method == 'GET' and parts == ['machines', 'joins']:
            return {'pending': self.joins.pending()}
        if method != 'POST':
            return None
        self.need_passkey(sid)
        import machine_join
        try:
            if parts == ['machines', 'join']:
                return self.joins.mint()
            if len(parts) == 4 and parts[1] == 'joins' and parts[3] in ('begin', 'finish', 'decline'):
                oid = parts[2]
                return {'begin': lambda: self.joins.begin(oid), 'finish': lambda: self.joins.finish(oid, body), 'decline': lambda: self.joins.decline(oid)}[parts[3]]()
        except machine_join.JoinError as e:
            raise ValueError(str(e))
        raise ValueError('Not found.')

    def join_card(self, can):
        root = D().ROOT
        try:
            pend = self.joins.pending()
        except Exception:
            pend = []
        rows = ''.join(('<li><b>%s</b> (%s) wants to be added as <code>%s</code>. The computer shows a code; it must be exactly <code class="code-big">%s</code>.%s</li>') % (
            esc(p['label']), esc(p['platform'] or 'computer'), esc(p['machine']), esc(p['code']),
            (' <span class="actions"><button class="primary" data-join-approve="%s">Same code: add it</button> <button class="danger" data-post="/machines/joins/%s/decline" data-body="{}">Decline</button></span>' % (esc(p['id']), esc(p['id']))) if can else '')
            for p in pend)
        mint = ('<button class="primary" data-join-mint="1">Make a join code</button><p id="join-line" class="msg" hidden></p>' if can else
                '<p class="sub">Adding a computer needs a passkey sign-in. <a href="%s/signin?next=/machines">Sign in with a passkey</a>.</p>' % root)
        return ('<section class="card wide" id="add-computer"><h2>Add a computer</h2><p class="small">1. Make a join code here (valid 15 minutes, once). '
                '2. On the Mac or PC, download its installer from the PROCURATOR releases page and run it; paste the join line when it asks. '
                '3. Both screens show the same pairing code: tap <b>Same code: add it</b> (Face ID). That one approval adds the computer\'s browser and pairs its vault.</p>'
                '%s%s</section>') % (('<ul class="plain">%s</ul>' % rows) if rows else '', mint)


# 0.57.4: the join buttons; uses post/pubGet/asResp the vault page script exports (dashboard_vault.JS, which comes first).
JS = r"""
(()=>{const {post,pubGet,asResp}=window.procuratorVault||{};
document.addEventListener('click',async e=>{const b=e.target.closest('button[data-join-mint],button[data-join-approve]');if(!b||b.disabled)return;b.disabled=true;
 const line=document.querySelector('#join-line');
 try{if(b.dataset.joinMint){const j=await post('/machines/join',{});line.hidden=false;line.textContent='Join line (15 minutes, once): '+j.line;}
  else{const id=b.dataset.joinApprove;const o=await post('/machines/joins/'+id+'/begin',{});const c=await navigator.credentials.get(pubGet(o));
   const j=await post('/machines/joins/'+id+'/finish',{ceremony:o.ceremony,...asResp(c)});if(line){line.hidden=false;line.textContent=j.message;}setTimeout(()=>location.reload(),2500);}}
 catch(err){if(line){line.hidden=false;line.textContent=err.message;}else alert(err.message);}
 b.disabled=false;});})();
"""
