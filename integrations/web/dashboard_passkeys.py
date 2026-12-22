"""Passkey sign-in on the dashboard (0.46.1, from dashboard_builds.py): enroll, sign in, recovery codes, revoke.

Core, so a box without PROCURATOR-X keeps it: the vault (dashboard_vault.py) and every add-on that acts as the owner
rely on need_passkey(). Mixed into dashboard.Dashboard. A recovery-code session can only add a passkey and revoke old ones.
"""
import re

import addons as ADD
import dashboard_assets as A
import passkeys as PK
from passkeys import Passkeys

esc = A.esc
NEXT = re.compile(r'^/(?:[a-z0-9-]{1,30}(?:/[A-Za-z0-9_-]{1,64}){0,2})?$')


def safe_next(p):
    """A dashboard path to return to after sign-in: same site, a known shape, nothing else (0.44.1, audit FE-09)."""
    p = str(p or '')
    return p if NEXT.match(p) and '//' not in p and not p.startswith(('/api', '/passkey', '/login', '/logout', '/signin')) else '/'


def D():
    import dashboard
    return dashboard


class PasskeyViews:
    def passkeys_init(self):
        self.passkeys = Passkeys(self.sessions, D().ORIGIN)

    # ---------------------------------------------------------------- who is asking
    def owner_of(self, sid):
        info = self.sessions.info(sid) or {}
        return {'principal': 'owner', 'method': info.get('method') or 'telegram_link', 'cred_id': info.get('cred_id')}

    def need_passkey(self, sid):
        o = self.owner_of(sid)
        if o['method'] != 'passkey' or not self.passkeys.credential_active(o['cred_id']):
            raise PermissionError('This needs a passkey sign-in. Use "Sign in with a passkey" (Settings › Passkeys to enroll one).')
        return o

    def passkey_api(self, method, parts, body, sid):
        """None when the path is not a passkey route."""
        if method == 'GET':
            if parts == ['passkeys']:
                return {'passkeys': [{'id': p['cred_id'], 'label': p['label'], 'created': p['created'], 'last_used': p['last_used']} for p in self.passkeys.active()],
                        'recovery_codes_left': self.passkeys.recovery_left(), 'this_session': self.owner_of(sid)['method']}
            return None
        if parts == ['passkeys', 'revoke']:
            info = self.owner_of(sid)
            if info['method'] not in ('passkey', 'recovery'):
                raise PermissionError('Revoking a passkey needs a passkey or recovery-code sign-in.')
            if not self.passkeys.revoke(str(body.get('id') or '')):
                raise ValueError('No such passkey.')
            self.signin_vault.publish_owner()
            return {'message': 'Passkey revoked; its signed-in devices were signed out.'}
        if parts == ['passkeys', 'codes']:
            self.need_passkey(sid)
            return {'codes': self.passkeys.new_recovery_codes(), 'message': 'New recovery codes. The old ones no longer work. Save these now; they are not shown again.'}
        return None

    # ---------------------------------------------------------------- passkey ceremonies without a session (sign-in, first enrollment, recovery)
    def passkey_public(self, verb, body, current_sid):
        """(status, json, cookie-or-None). current_sid: a valid session cookie, if any."""
        cur = self.sessions.info(current_sid) if current_sid else None
        if verb == 'signin/begin':
            return 200, {'ok': True, **self.passkeys.begin_assert('signin')}, None
        if verb == 'signin/finish':
            proof = self.passkeys.finish_assert(body.get('ceremony'), 'signin', body.get('credential_id'), body.get('response'))
            value = self.sessions.issue('passkey', self.device_label(body) + ' · passkey', 7 * 86400, cred_id=proof['cred_id'])
            return 200, {'ok': True, 'go': D().ROOT + safe_next(body.get('next'))}, (value, 7 * 86400)
        if verb == 'enroll/begin':
            token = body.get('token') or None
            return 200, {'ok': True, **self.passkeys.begin_enroll(token, cur)}, None
        if verb == 'enroll/finish':
            token = body.get('token') or None
            if not token and not (cur and cur.get('method') in ('passkey', 'recovery')):
                raise PermissionError('Adding a passkey needs the enrollment link, a passkey sign-in, or a recovery code.')
            out = self.passkeys.finish_enroll(body.get('ceremony'), body.get('response'), body.get('label'))
            self.signin_vault.publish_owner()        # 0.45.0: machines that pair next learn the new passkey
            value = self.sessions.issue('passkey', self.device_label(body) + ' · passkey', 7 * 86400, cred_id=out['credential_id'])
            return 200, {'ok': True, 'recovery_codes': out['recovery_codes'], 'go': D().ROOT + '/settings'}, (value, 7 * 86400)
        if verb == 'recover':
            self.passkeys.use_recovery(body.get('code'))
            value = self.sessions.issue('recovery', 'Recovery code', 900)
            return 200, {'ok': True, 'go': D().ROOT + '/passkey/add'}, (value, 900)
        raise ValueError('Not found.')

    @staticmethod
    def device_label(body):
        ua = str(body.get('_ua') or '')
        return 'iPhone' if 'iPhone' in ua else 'iPad' if 'iPad' in ua else 'Mac' if 'Macintosh' in ua else 'Windows' if 'Windows' in ua else 'Android' if 'Android' in ua else 'device'

    # ---------------------------------------------------------------- the attention inbox (0.56.0: structured, for core and add-ons)
    # blocks: the work an item holds up (ids or short names); choices: what the owner can decide and what each leads to (X plan §14).
    ATTENTION_KEYS = ('id', 'kind', 'title', 'detail', 'since', 'href', 'command', 'blocking', 'source', 'blocks', 'choices', 'close')   # 0.57.6: close

    def attention_items(self):
        """Everything waiting for the owner, one list, newest first within each kind: Telegram approvals, background tasks that
        need an answer, browser machines that need their installer, and what add-ons file (PROCURATOR-X: plan, merge and release
        reviews). Each item: {id, kind, title, detail, since (epoch s or None), href (a dashboard path) or command (a Telegram
        line), blocking, source}. Served as GET /api/v1/attention. Items are computed from the stores, so they survive restarts
        and reconnects; an item leaves when the thing it names is resolved. Never carries content (no mail, page text or health)."""
        items = []
        try:
            for a in self.approvals():
                when_ = a.get('when') if isinstance(a.get('when'), (int, float)) else None
                items.append({'id': 'approval:' + str(a.get('id') or a.get('what'))[:60], 'kind': 'telegram', 'title': str(a.get('what') or 'An approval')[:160],
                              'detail': str(a.get('how') or 'Approve or cancel in Telegram.')[:200], 'command': None,
                              'since': (when_ / 1000.0 if when_ and when_ > 1e11 else when_), 'blocking': True, 'source': 'core'})
        except Exception:
            pass
        try:
            for t in self.task_lists()[0]:   # 0.56.1 (D3): the same rule as Agents › Tasks now
                if t.get('status') == 'needs_owner':
                    since = t.get('finished') or t.get('updated') or t.get('created')   # 0.57.6: since it ended waiting (epoch s)
                    since = since / 1000.0 if since and since > 1e11 else since
                    try:
                        doc = self.broker.work.get(t['id']) or {}
                    except Exception:
                        doc = {}
                    # 0.57.6: why it waits, and a Close that works ("stop it with /jobcancel" was refused for these tasks)
                    import dashboard_agents as DA
                    items.append({'id': 'task:' + str(t['id']), 'kind': 'task', 'title': '%s needs you: %s' % (t['id'], str(t.get('title') or '')[:120]),
                                  'detail': 'It %s. Answer it in Telegram, or close it here once it is handled.' % DA.waiting_why(doc), 'command': '/job %s' % t['id'],
                                  'close': '/tasks/%s/close' % t['id'], 'since': since, 'blocking': True, 'source': 'core'})
        except Exception:
            pass
        try:
            for m in self.browser_machines():
                if m['worker'] == 'update':
                    items.append({'id': 'machine:' + m['name'], 'kind': 'machine', 'title': 'Update the browser worker on the %s' % m['noun'],
                                  'detail': 'It runs %s; this server ships %s. Run the installer on that machine.' % (m['version'] or '?', (self.expected_worker() or {}).get('version', '?')),
                                  'href': '/machines', 'since': None, 'blocking': False, 'source': 'core'})
        except Exception:
            pass
        try:
            # 0.56.1: a model key the provider refuses, or one within 14 days of the date the owner gave (provider_health.py)
            items.extend(self.broker.providers.attention())
        except Exception:
            pass
        for name in ADD.dashboard_hooks('attention_items'):
            try:
                for it in getattr(self, name)() or []:
                    if isinstance(it, dict) and it.get('id') and it.get('title'):
                        items.append({**{k: it.get(k) for k in self.ATTENTION_KEYS}, 'source': str(it.get('source') or name)[:30]})
            except Exception:
                pass
        rank = {'telegram': 0, 'task': 1}
        items.sort(key=lambda x: (not x.get('blocking'), rank.get(x['kind'], 2), -(x.get('since') or 0)))
        return items

    def attention_li(self, it):
        age = ''
        if it.get('since'):
            d = (self.now() - float(it['since'])) / 86400
            age = ' · today' if d < 1 else ' · %d day%s' % (d, '' if int(d) == 1 else 's')
        act = ('<a href="%s%s">Open</a>' % (D().ROOT, A.esc(it['href']))) if it.get('href') else ('<span class="tg">%s</span>' % A.esc(it['command'])) if it.get('command') else ''
        if it.get('kind') == 'task' and re.fullmatch(r'/tasks/T-\d{1,6}/close', str(it.get('close') or '')):   # 0.57.6: Close (core tasks only)
            act = (act + ' ' if act else '') + self.close_button(it['close'].split('/')[2])
        extra = ''
        if it.get('blocks'):
            extra += '<div class="sub">Holds up: %s</div>' % A.esc(', '.join(str(x)[:60] for x in list(it['blocks'])[:6]))
        if it.get('choices'):
            extra += '<div class="sub">Choices: %s</div>' % A.esc(' · '.join(str(x)[:120] for x in list(it['choices'])[:4]))
        return '<li data-attention="%s"><b>%s</b>%s<div class="sub">%s%s</div>%s%s</li>' % (A.esc(it['id']), A.esc(it['title']), ' ' + A.chip('waiting') if it.get('blocking') else '',
                                                                                        A.esc(it.get('detail') or ''), A.esc(age), extra, (' ' + act) if act else '')

    def attention_html(self):
        """Overview's inbox. Always rendered (hidden when empty) so the page can refresh it in place (0.44.1, audit FE-10)."""
        li = ''.join(getattr(self, name)() for name in ADD.dashboard_hooks('attention'))   # 0.46.1: add-on items (builds on X)
        li = (self.vault_attention_li() if hasattr(self, 'vault_attention_li') else '') + li     # 0.45.0: sign-ins waiting for approval come first
        try:
            items = self.attention_items()
        except Exception:
            items = []
        li += ''.join(self.attention_li(it) for it in items)
        n = li.count('<li')
        note = self.archived_note() if hasattr(self, 'archived_note') else ''   # 0.56.1 (D3): tasks archived unanswered, named once
        return '<section id="attention" class="card wide attention" aria-labelledby="att-h"%s><h2 id="att-h">Needs your attention%s</h2><ul>%s</ul>%s</section>' % (
            '' if li else ' hidden', (' (%d)' % n) if n else '', li, ('<p class="sub" id="att-archived">%s</p>' % A.esc(note)) if note else '')

    def passkeys_html(self, sid):
        o = self.owner_of(sid)
        pk = self.passkeys.active()
        rows = ''.join('<li><b>%s</b><div class="sub">added %s · last used %s</div>%s</li>' % (
            esc(p['label']), esc(D().when(p['created'])), esc(D().when(p['last_used'])) if p['last_used'] else 'never',
            ('<button class="small danger" data-post="/passkeys/revoke" data-body=\'{"id":"%s"}\' data-confirm="Revoke this passkey? Devices it signed in are signed out.">Revoke</button>' % esc(p['cred_id']))
            if o['method'] in ('passkey', 'recovery') else '') for p in pk)
        add = ('<a class="button" href="%s/passkey/add">Add a passkey</a> <button data-post="/passkeys/codes" data-reload="no" data-show-codes="1" data-confirm="Make new recovery codes? The old ones stop working.">New recovery codes</button>' % D().ROOT) if o['method'] == 'passkey' else (
            '<p class="sub">To add a passkey, run <code>sudo procurator passkey-link</code> on the server and open the link it prints (or scan its code) on the phone you sign in with. '
            'Already enrolled? <a href="%s/signin">Sign in with a passkey</a>.</p>' % D().ROOT)
        # 0.57.0: a passkey lives on one device or in one password manager, and each paired computer pins the passkeys it knew
        # when it was paired. Both facts cost a member a morning (Dec 9), so the card says them.
        return ('<section class="card wide" id="passkeys"><h2>Sign-in and passkeys</h2><p class="sub">Approving sign-ins from the vault%s needs a passkey. This device signed in with: <b>%s</b>. Recovery codes left: %d.</p>'
                '%s%s<p class="sub">A passkey is offered only on the device, or in the password manager, where it was created. To use another phone, add a passkey from that phone. '
                'After you add or replace a passkey, pair each home computer again (<code>browser_worker.py vault-pair</code>) so it accepts the new one for vault sign-ins.</p>'
                '<pre id="codes" hidden></pre></section>') % (' and other owner actions on this page' if ADD.INSTALLED else '', esc(o['method'].replace('_', ' ')), self.passkeys.recovery_left(),
                                                               ('<ul class="plain rows">%s</ul>' % rows) if rows else '<p class="empty">No passkey enrolled.</p>', add)


def on_file_line(on_file):
    """0.57.0: the sign-in page names the passkeys on file (name and date, never an id), so a phone that shows a different one,
    or none, is seen at once instead of guessed at."""
    if not on_file:
        return ('<p class="msg warn" id="pk-onfile">No passkey is enrolled on this dashboard yet. Make a one-time link on the server '
                '(<code>sudo procurator passkey-link</code>) and open it on the phone you sign in with.</p>')
    items = ['<b>%s</b>, added %s' % (esc(p['label']), esc(PK.day(p['created']))) for p in on_file]
    return '<p class="sub" id="pk-onfile">%s on file: %s.</p>' % ('Passkey' if len(items) == 1 else 'Passkeys', '; '.join(items))


SIGNIN_HELP = (
    '<details id="pk-help" style="margin-top:14px"><summary>The prompt shows a QR code, or says no passkey is available?</summary>'
    '<p class="sub">Then this device does not hold the passkey named above, or this browser cannot reach it. A passkey is offered only on the device, or in the password manager, where it was created.</p>'
    '<ul class="sub">'
    '<li><b>iPhone or iPad, passkey saved in Chrome (Google Password Manager):</b> open Settings › General › AutoFill &amp; Passwords and turn on <b>Chrome</b> (iOS 17 or later), then try again here. Google may ask once for your Google Password Manager PIN.</li>'
    '<li><b>Saved on another device</b> (a Mac, a PC, another phone): sign in there, open Settings › Sign-in and passkeys › Add a passkey, choose “a different phone or tablet” in the browser’s prompt, and scan its code with this device.</li>'
    '<li><b>Opened from Telegram or another app:</b> open this page in Chrome or Safari instead.</li>'
    '<li><b>None of these:</b> use a recovery code below, or have the server’s administrator run <code>sudo procurator passkey-link</code> and open that link on this device.</li>'
    '</ul></details>')


def passkey_page(kind, token='', nxt='/', on_file=None, link=''):
    """Stand-alone pages (no session needed): sign in, enroll from a server link, add after a recovery-code sign-in.
    on_file: Passkeys.on_file() for the sign-in page. link: the enroll page's own full address, drawn as a QR code so a page
    opened on a computer can be sent to the phone that should hold the passkey."""
    title = {'signin': 'Sign in', 'enroll': 'Create your passkey', 'add': 'Add a passkey'}[kind]
    code = ''
    if kind == 'enroll' and link:
        try:
            import qr
            code = ('<details id="pk-qr" style="margin-top:18px"><summary>On a computer? Create it on your phone instead</summary>'
                    '<p class="sub">Scan this with the phone’s camera and create the passkey there. The link still works only once, on whichever device uses it first.</p>%s</details>'
                    ) % qr.svg(link, 232, 'QR code of this one-time passkey link')
        except Exception:
            code = ''
    body = {
        'signin': ('<p>Sign in with the passkey on this device (Face ID, Touch ID, Windows Hello or a security key).</p><button class="primary" id="pk-signin" data-next="%s">Sign in with a passkey</button>%s%s'
                   '<details style="margin-top:16px"><summary>Lost your passkey?</summary><form id="pk-recover"><label for="pk-code">Recovery code</label><input id="pk-code" name="code" autocomplete="off" placeholder="1a2b-3c4d-5e6f-7a8b">'
                   '<button type="submit">Use recovery code</button></form><p class="sub">A recovery code signs you in for 15 minutes to add a new passkey.</p></details>'
                   '<p class="sub">Telegram sign-in links still work for reading the dashboard.</p>') % (esc(safe_next(nxt)), on_file_line(on_file) if on_file is not None else '', SIGNIN_HELP),
        'enroll': ('<p>This one-time link adds a passkey for this dashboard. It works once and expires 10 minutes after it was made.</p>'
                   '<p class="msg warn" id="pk-where"><b>Create it on the phone you will sign in with.</b> The passkey is saved on the device, and in the password manager, that opens this page. One made on a computer is not offered on your phone.</p>'
                   '<label for="pk-label">Name for this passkey</label><input id="pk-label" value="My phone" maxlength="40"><button class="primary" id="pk-enroll" data-token="%s">Create passkey on this device</button>%s' % (esc(token), code)),
        'add': ('<p class="sub">For a passkey on another device (your phone, say), choose “a different phone or tablet” in the browser’s prompt and scan its code with that device.</p>'
                '<label for="pk-label">Name for this passkey</label><input id="pk-label" value="Backup" maxlength="40"><button class="primary" id="pk-enroll" data-token="">Create passkey</button>'),
    }[kind]
    kicker = {'signin': 'Your dashboard', 'enroll': 'Passkey', 'add': 'Passkey'}[kind]
    return title, '<section class="card"><p class="kicker">%s</p><h1>%s</h1><p id="pk-msg" class="msg" role="status" aria-live="polite" hidden></p>%s<pre id="codes" hidden></pre></section>' % (esc(kicker), esc(title), body)


JS = r'''
(function(){
// 0.44.1 (dashboard frontend audit FE-01..FE-05, FE-09): passkeys. 0.46.1: the helpers are shared with add-on pages
// through window.__procuratorPK (frozen); the build page script lives with PROCURATOR-X. One request per intent, the owner's
// text is never dropped, conflicts and lost sessions are shown in place.
const csrf=document.querySelector('meta[name=csrf]')?.content||'';
const base='/assistant/dashboard';
const $=(s,r)=>(r||document).querySelector(s),$$=(s,r)=>[...(r||document).querySelectorAll(s)];
const b2u=b=>btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
const u2b=s=>Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')+'==='.slice((s.length+3)%4)),c=>c.charCodeAt(0));
const newId=()=>{const a=new Uint8Array(12);crypto.getRandomValues(a);return b2u(a);};
const hhmm=()=>new Date().toLocaleTimeString([],{hour:'numeric',minute:'2-digit'});
function say(el,t,k){if(!el)return;el.textContent=t;el.className='msg '+(k||'');el.hidden=!t;}
// A POST that tells apart: ok, refused (a definite answer), conflict, signed out, and "no answer" (offline or cut off).
async function post(path,body){
 let r;try{r=await fetch(base+'/api'+path,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-Procurator-CSRF':csrf},body:JSON.stringify(body)});}
 catch{return {kind:'unreached',error:'No answer from the server (connection lost). Nothing is lost: send again when you are back online; it is not sent twice.'};}
 let j={};try{j=await r.json();}catch{}
 const en=j.error_en||j.error||'';   // 0.58.8: the English of a translated answer; decisions read it, people read j.error
 if(r.status===401)return {kind:'signed_out',error:j.error||'You are signed out.'};
 if(r.status===403)return {kind:'forbidden',error:j.error||'This sign-in cannot do that.'};
 if(r.ok&&j.ok!==false)return {kind:'ok',j};
 if(r.status>=500||!r.status)return {kind:'unreached',error:j.error||'The server could not finish that. Check the page before sending again.'};
 return {kind:/reload with the current state|newer question|changed since|is now /i.test(en)?'conflict':'refused',error:j.error||('Request failed ('+r.status+')'),en};
}
async function must(path,body){const o=await post(path,body);if(o.kind!=='ok'){const e=new Error(o.error);e.en=o.en||o.error;throw e;}return o.j;}
function pubGet(o){const p=o.publicKey;return{publicKey:{...p,challenge:u2b(p.challenge),allowCredentials:(p.allowCredentials||[]).map(c=>({...c,id:u2b(c.id)}))}};}
function pubCreate(o){const p=o.publicKey;return{publicKey:{...p,challenge:u2b(p.challenge),user:{...p.user,id:u2b(p.user.id)},excludeCredentials:(p.excludeCredentials||[]).map(c=>({...c,id:u2b(c.id)}))}};}
function asResp(c){const r=c.response;return{credential_id:b2u(c.rawId),response:{clientDataJSON:b2u(r.clientDataJSON),authenticatorData:r.authenticatorData?b2u(r.authenticatorData):undefined,
 signature:r.signature?b2u(r.signature):undefined,userHandle:r.userHandle?b2u(r.userHandle):undefined,attestationObject:r.attestationObject?b2u(r.attestationObject):undefined}};}
const pmsg=()=>$('#pk-msg')||$('#b-msg')||$('#msg');
// 0.45.1 (live test, Nov 21): a link tapped in Telegram opens in Telegram's own browser. Like other apps' built-in browsers on
// iOS it cannot use passkeys (the prompt fails with NotAllowedError) and has its own cookies (so the owner looks signed out).
// Detect it and say how to get to a real browser before anything is tried. 0.46.0: Chrome or Safari (the owner uses Chrome).
const ua=navigator.userAgent;
const embedded=(/iPhone|iPad|iPod/.test(ua)&&!/Safari\//.test(ua))||/Telegram|FBAN|FBAV|Instagram|\bLine\//.test(ua)||!window.PublicKeyCredential;
if(embedded&&$('#pk-signin,#pk-enroll,#b-approve,#vault-approve-btn,button[data-vault-pair],button[data-vault-passkey]')){
 const box=document.createElement('div');box.className='msg warn';box.id='open-in-safari';box.setAttribute('role','alert');
 box.innerHTML='<b>Open this page in Chrome or Safari.</b> It is open inside an app’s built-in browser (Telegram’s, for example), which cannot use passkeys and does not share your sign-in. Tap <b>⋯</b> at the top right and open it in your browser. To skip this next time, in Telegram: Settings › Data and Storage › Web Browser › Open Links In: Chrome. ';
 const c=document.createElement('button');c.type='button';c.className='small';c.textContent='Copy link';
 c.addEventListener('click',async()=>{try{await navigator.clipboard.writeText(location.href);c.textContent='Copied: paste it in Chrome or Safari';}catch{c.textContent='Copy failed: use ⋯ and open it in your browser';}});
 box.appendChild(c);(document.querySelector('main')||document.body).prepend(box);}
// 0.57.0 (a member's iPhone, Dec 9): on iOS every passkey request goes through the system, which looks only in the password managers
// turned on under AutoFill & Passwords. A passkey saved in Chrome (Google Password Manager) is invisible until Chrome is on there,
// and iOS then shows its "another device" sheet, which reads as "a passkey that does not exist". Say so where it happens.
const ios=/iPhone|iPad|iPod/.test(ua);
const passkeyError=e=>(e&&e.name==='NotAllowedError')?(embedded?'This browser cannot use passkeys. Open the page in Chrome or Safari: tap ⋯ at the top right and open it in your browser.'
 :ios?'Nothing was done: the passkey prompt was closed, or this iPhone did not find the passkey. If the passkey is saved in Chrome (Google Password Manager), open Settings › General › AutoFill & Passwords, turn on Chrome, and try again. Otherwise see the help below.'
 :'The passkey prompt was closed or timed out, so nothing was done. Try again; if the prompt offers only a QR code, this device does not hold the passkey: see the help below.'):((e&&e.message)||String(e));
window.__procuratorPasskeyError=passkeyError;
const openHelp=()=>{const h=$('#pk-help');if(h)h.open=true;};
// Tell the device's password manager that a passkey it just offered or created is not known here, so it can remove it (WebAuthn
// signal API; a browser without it does nothing). Best effort, never awaited for the page's own flow.
const forget=id=>{try{if(id&&window.PublicKeyCredential&&PublicKeyCredential.signalUnknownCredential)PublicKeyCredential.signalUnknownCredential({rpId:location.hostname,credentialId:id}).catch(()=>{});}catch{}};
function codes(list){const el=$('#codes');if(!(el&&list))return;el.hidden=false;const text='PROCURATOR recovery codes for '+location.hostname+'\nEach works once. A code signs you in for 15 minutes to add a new passkey.\n\n'+list.join('\n')+'\n';
 el.textContent='Recovery codes (each works once; save them somewhere safe, they are not shown again):\n'+list.join('\n');
 if($('#codes-save'))$('#codes-save').remove();
 const box=document.createElement('p');box.id='codes-save';box.className='sub';
 const a=document.createElement('a');a.className='button';a.textContent='Download as a file';a.download='procurator-recovery-codes.txt';a.href=URL.createObjectURL(new Blob([text],{type:'text/plain'}));
 box.append(a,document.createTextNode(' Keep the file somewhere only you can open (your password manager’s notes, or printed). Do not screenshot these codes or paste them into a chat.'));el.after(box);}
// sign in / enroll / recover
const si=$('#pk-signin');if(si)si.addEventListener('click',async()=>{if(si.disabled)return;si.disabled=true;try{const o=await must('/passkey/signin/begin',{});const c=await navigator.credentials.get(pubGet(o));
 let j;try{j=await must('/passkey/signin/finish',{ceremony:o.ceremony,...asResp(c),next:si.dataset.next||''});}catch(e){if(/not enrolled here/i.test(e.en||e.message||''))forget(b2u(c.rawId));throw e;}
 location.href=j.go;}catch(e){say(pmsg(),passkeyError(e),'bad');if(e&&e.name==='NotAllowedError')openHelp();si.disabled=false;}});
// 0.57.0: the device saves a passkey as soon as it is created, before this dashboard has accepted it. When the last step then
// fails (the link ran out meanwhile, the connection dropped), the device keeps a passkey that will never sign in here. Say so,
// ask the password manager to drop it, and say how to start again; before, the page only repeated the server's error.
const qrBox=$('#pk-qr');if(qrBox&&!/iPhone|iPad|iPod|Android/.test(ua))qrBox.open=true;
const en=$('#pk-enroll');if(en)en.addEventListener('click',async()=>{if(en.disabled)return;en.disabled=true;let made=null;try{const token=en.dataset.token||'';const o=await must('/passkey/enroll/begin',{token});
 const c=await navigator.credentials.create(pubCreate(o));made=b2u(c.rawId);const j=await must('/passkey/enroll/finish',{token,ceremony:o.ceremony,label:($('#pk-label')||{}).value,...asResp(c)});made=null;
 say(pmsg(),'Passkey saved. You are signed in on this device.','ok');if(j.recovery_codes){codes(j.recovery_codes);const go=document.createElement('a');go.href=j.go;go.textContent='I saved them — continue';go.className='button';$('#codes').after(go);}else setTimeout(()=>location.href=j.go,900);}
 catch(e){if(made){forget(made);say(pmsg(),'This device saved a passkey, but the dashboard did not accept it ('+((e&&e.message)||'no answer')+'). That passkey will not sign in here. If your password manager still lists a passkey named "owner" for '+location.hostname+' made just now, delete it. Then get a new link: sudo procurator passkey-link on the server (or Add a passkey, if you are signed in), and create the passkey again.','bad');}
  else say(pmsg(),passkeyError(e),'bad');en.disabled=false;}});
const rc=$('#pk-recover');if(rc)rc.addEventListener('submit',async e=>{e.preventDefault();if(rc.dataset.busy)return;rc.dataset.busy='1';try{const j=await must('/passkey/recover',{code:$('#pk-code').value});location.href=j.go;}catch(err){say(pmsg(),err.message,'bad');}finally{delete rc.dataset.busy;}});
document.addEventListener('click',async e=>{const b=e.target.closest('button[data-show-codes]');if(!b)return;e.stopImmediatePropagation();if(b.disabled)return;if(b.dataset.confirm&&!confirm(b.dataset.confirm))return;
 b.disabled=true;try{const j=await must(b.dataset.post,{});codes(j.codes);}catch(err){say(pmsg(),err.message,'bad');}finally{b.disabled=false;}},true);
// 0.46.1: what add-on page scripts may use. Frozen, so a page script cannot swap a helper for another.
window.__procuratorPK=Object.freeze({base,$,$$,say,post,must,newId,hhmm,pubGet,pubCreate,asResp,passkeyError});
})();
'''
