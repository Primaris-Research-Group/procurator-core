"""Dashboard › Routines (0.57.0): the settings page for learned approvals (routines.py).

What the owner can do here: turn Routines on or off; set the defaults a new routine starts with; say which websites may have
routines; answer an offer; change, pause, renew or delete a routine; read each run's receipt and the record of every change.

The rule of this page: a change that lets MORE run without a card (turning Routines on, a higher level or limit, a longer
expiry, one more website or machine, saving an offer, turning a paused routine back on) needs a passkey session AND a fresh
passkey confirmation bound to that exact change. A change that only tightens needs a signed-in session, nothing more. Which
is which is decided by the broker (routines.loosens), not by this page.

What is not a setting, and is shown as such: the kinds of steps and websites that can never be a routine, and the passkey rule.

Routes: /routines · /routines/offer/ID · /routines/run/ID.   API: GET routines · POST routines/change/begin · POST routines/change.
"""
import json
import re
import time

import dashboard_assets as A

esc = A.esc
ID = re.compile(r'^[a-f0-9]{16}$')


def D():
    import dashboard
    return dashboard


def attr(value):
    """A JSON value for a data- attribute."""
    return esc(json.dumps(value, separators=(',', ':')))


def day(ts):
    if not ts:
        return 'never'
    t = time.localtime(ts)
    return '%s %d, %d' % (time.strftime('%b', t), t.tm_mday, t.tm_year)


def clock(ts):
    if not ts:
        return ''
    t = time.localtime(ts)
    return '%s %d, %s' % (time.strftime('%b', t), t.tm_mday, time.strftime('%I:%M %p', t).lstrip('0'))


def machines_text(m):
    return 'all' if m == 'all' else ', '.join(m)


def where(lane):
    return {'cloud': 'cloud browser', 'home': 'PC', 'mac': 'Mac'}.get(lane or 'cloud', lane or 'cloud browser')


class RoutineViews:
    # ---------------------------------------------------------------- API
    def routine_actor(self, sid, cred=None):
        o = self.owner_of(sid)
        return ('passkey …' + str(cred)[-6:]) if cred else {'passkey': 'dashboard (passkey session)', 'telegram_link': 'dashboard (Telegram link)'}.get(o['method'], 'dashboard')

    def routines_api(self, method, parts, body, sid):
        if not parts or parts[0] != 'routines':
            return None
        verb = '/'.join(parts[1:])
        if method == 'GET':
            return self.broker.call('routines_state', {}, True) if verb == '' else None
        body = body if isinstance(body, dict) else {}
        change = body.get('change')
        if verb not in ('change/begin', 'change') or not isinstance(change, dict):
            raise ValueError('Not found.')
        chk = self.broker.call('routines_check', {'change': change}, True)
        go = D().PUBLIC + D().ROOT + '/routines' if change.get('kind') in ('grant', 'offer_decline', 'delete') else None
        if verb == 'change/begin':
            if not chk['loosens']:
                self.broker.call('routines_change', {'change': change, 'passkey': False, 'by': self.routine_actor(sid)}, True)
                return {'ok': True, 'applied': True, 'message': 'Done. ' + chk['summary'] + '.', **({'go': go} if go else {})}
            self.need_passkey(sid)
            return {'ok': True, 'applied': False, 'summary': chk['summary'], **self.passkeys.begin_assert('routine', {'change': chk['digest']})}
        self.need_passkey(sid)
        proof = self.passkeys.finish_assert(body.get('ceremony'), 'routine', body.get('credential_id'), body.get('response'))
        if proof['binding'] != {'change': chk['digest']}:
            raise ValueError('That passkey confirmation was for a different change. Nothing was changed.')
        self.broker.call('routines_change', {'change': change, 'passkey': True, 'by': self.routine_actor(sid, proof['cred_id'])}, True)
        return {'ok': True, 'applied': True, 'message': 'Done. ' + chk['summary'] + '.', **({'go': go} if go else {})}

    # ---------------------------------------------------------------- pages
    def page_routines(self, rest, query, sid):
        if rest == '/routines':
            return self.page_routines_home(sid), 'routines'
        m = re.fullmatch(r'/routines/(offer|run)/([a-f0-9]{16})', rest)
        if m:
            return (self.page_routine_offer(m.group(2), sid) if m.group(1) == 'offer' else self.page_routine_run(m.group(2))), 'routines'
        return None

    def _passkey_note(self, sid):
        if self.owner_of(sid)['method'] == 'passkey':
            return ''
        return ('<p class="msg warn">You are signed in with a Telegram link. You can turn things off and tighten them here; anything that lets more run '
                'without a card needs a passkey: <a href="%s/signin?next=/routines">sign in with a passkey</a>.</p>' % D().ROOT)

    def page_routines_home(self, sid):
        root = D().ROOT
        s = self.broker.call('routines_state', {}, True)
        st, lim = s['settings'], s['limits']
        num = lambda name, label, value, lo, hi, was=True: (
            '<div><label for="rt-%s">%s</label><input id="rt-%s" name="%s" type="number" inputmode="numeric" min="%d" max="%d" value="%d" data-kind="int"%s style="width:110px"></div>' % (
                name, esc(label), name, name, lo, hi, value, (' data-was="%d"' % value) if was else ''))
        level = lambda name, value, was=True: (
            '<div><label for="rt-%s">Cards in a run</label><select id="rt-%s" name="%s" data-kind="int"%s>'
            '<option value="1"%s>One card starts each run</option><option value="2"%s>No card (a notice only)</option></select></div>' % (
                name, name, name, (' data-was="%d"' % value) if was else '', ' selected' if value == 1 else '', ' selected' if value == 2 else ''))
        switch = ('<section class="card" id="rt-switch"><h2>Routines %s</h2>'
                  '<p class="small">A routine is your standing permission for one step on one kind of page of one website, learned from cards you approved yourself. '
                  'With Routines on, such a step runs with fewer cards; you get one progress line and a receipt of every press. Off: every step that needs a card gets one, '
                  'and nothing is recorded to learn from.</p><div class="actions">%s</div>'
                  '<p class="sub">Turning it off stops every routine at its next step and keeps what you set up. In Telegram: <span class="tg">/routines</span> lists them, '
                  '<span class="tg">/routine NAME pause</span> stops one.</p></section>') % (
            '<span class="chip ok">on</span>' if st['enabled'] else '<span class="chip">off</span>',
            ('<button class="danger" data-routine="%s">Turn Routines off</button>' % attr({'kind': 'settings', 'set': {'enabled': False}})) if st['enabled'] else
            ('<button class="primary" data-routine="%s">Turn Routines on (passkey)</button>' % attr({'kind': 'settings', 'set': {'enabled': True}})))
        defaults = ('<section class="card" id="rt-defaults"><h2>Defaults for a new routine</h2><form class="inline" data-routine-form="%s">%s%s%s%s%s'
                    '<div><label for="rt-machines">Machines</label><input id="rt-machines" name="machines" type="text" value="%s" data-kind="machines" data-was="%s" style="width:150px" aria-describedby="rt-mh"></div>'
                    '<div><label><input type="checkbox" checked disabled> Only in a browser you are using</label></div>'
                    '<button class="primary">Save</button></form>'
                    '<p class="sub" id="rt-mh">Machines: <b>all</b>, or names separated by commas (mac, home for the PC, cloud). Raising a number, a longer expiry, a lower '
                    'offer threshold or more machines needs your passkey; lowering does not. Runs with nobody there (scheduled work) are not built in this version, so that box is fixed.</p></section>') % (
            attr({'kind': 'settings'}),
            num('offer_after', 'Offer after this many identical approvals', st['offer_after'], *lim['offer_after']),
            level('default_level', st['default_level']),
            num('expiry_days', 'Expires after (days)', st['expiry_days'], *lim['expiry_days']),
            num('presses_per_run', 'Presses in one run, at most', st['presses_per_run'], *lim['presses_per_run']),
            num('runs_per_day', 'Runs a day, at most', st['runs_per_day'], *lim['runs_per_day']),
            esc(machines_text(st['machines'])), esc(machines_text(st['machines'])))
        sites = ''.join('<li><b>%s</b>%s <span class="sub">added %s</span> <button class="small" data-routine="%s" data-confirm="Take %s off the list? Its routines are paused.">Remove</button></li>' % (
            esc(x['domain']), (' <span class="sub">pages under %s</span>' % esc(', '.join(x.get('paths') or []))) if x.get('paths') else '', esc(day(x.get('added'))),
            attr({'kind': 'site_remove', 'domain': x['domain']}), esc(x['domain'])) for x in st['sites']) or '<li class="empty">No website yet. A website gets a routine offer only when it is on this list.</li>'
        allow = ('<section class="card" id="rt-sites"><h2>Websites that may have routines</h2><ul class="plain rows">%s</ul>'
                 '<form class="inline" data-routine-form="%s"><div><label for="rt-domain">Website</label><input id="rt-domain" name="domain" type="text" placeholder="quiz.example.org" data-top style="width:220px" required></div>'
                 '<div><label for="rt-paths">Only pages under (optional)</label><input id="rt-paths" name="paths" type="text" placeholder="/app/question-bank/" data-kind="paths" data-top style="width:220px"></div>'
                 '<button class="primary">Add (passkey)</button></form>'
                 '<p class="sub">Never on this list, whatever you type: %s.</p></section>') % (sites, attr({'kind': 'site_add'}), esc('; '.join(s['never_sites'])))
        offers = ''.join('<li><b>%s</b> <span class="sub">%d approvals · %s · %s</span> <a class="button" href="%s/routines/offer/%s">Review</a> '
                         '<button class="small" data-routine="%s">Not now</button></li>' % (
                             esc(o['what']), o['count'], esc(where(o.get('lane'))), esc(clock(o['created'])), root, esc(o['id']), attr({'kind': 'offer_decline', 'offer': o['id']})) for o in s['offers'])
        offers_card = ('<section class="card wide" id="rt-offers"><h2>Offers waiting (%d)</h2><ul class="plain rows">%s</ul></section>' % (len(s['offers']), offers)) if offers else ''
        rows = []
        for r in s['routines']:
            state = 'expired' if r['expired'] and r['status'] == 'active' else r['status']
            tone = 'ok' if state == 'active' else 'warn'
            buttons = []
            if r['status'] == 'active':
                buttons.append('<button class="small" data-routine="%s">Pause</button>' % attr({'kind': 'pause', 'id': r['id']}))
            else:
                buttons.append('<button class="small primary" data-routine="%s">Turn back on (passkey)</button>' % attr({'kind': 'resume', 'id': r['id']}))
            buttons.append('<button class="small danger" data-routine="%s" data-confirm="Delete the routine %s? Its runs stay in the record.">Delete</button>' % (attr({'kind': 'delete', 'id': r['id']}), esc(r['name'])))
            rows.append(
                '<li id="rt-%s"><b>%s</b> <span class="chip %s">%s</span> <span class="sub">version %d</span><div>%s</div>'
                '<div class="sub">Fields it was learned with: %s · runs today: %d of %d · expires %s%s%s</div>'
                '<form class="inline" data-routine-form="%s">%s%s%s'
                '<div><label>Machines</label><input name="machines" type="text" value="%s" data-kind="machines" data-was="%s" style="width:130px"></div>'
                '<div><label>Renew for (days)</label><input name="expiry_days" type="number" inputmode="numeric" min="%d" max="%d" value="" placeholder="keep" data-kind="int" style="width:90px"></div>'
                '<button>Save</button> %s</form></li>' % (
                    esc(r['id']), esc(r['name']), tone, esc(state), r['version'], esc(r['what'][:1].upper() + r['what'][1:]),
                    esc(', '.join(r['fields']) or 'none'), r['runs_today'], r['runs_per_day'], esc(day(r['expires'])),
                    (' · ' + esc(r['paused_reason'])) if r.get('paused_reason') and r['status'] != 'active' else '',
                    (' · learned route: ' + esc(' → '.join(r['hints']))) if r.get('hints') else '',
                    attr({'kind': 'routine', 'id': r['id']}), level('level', r['level']),
                    num('presses_per_run', 'Presses in one run', r['presses_per_run'], *lim['presses_per_run']),
                    num('runs_per_day', 'Runs a day', r['runs_per_day'], *lim['runs_per_day']),
                    esc(machines_text(r['machines'])), esc(machines_text(r['machines'])), lim['expiry_days'][0], lim['expiry_days'][1], ' '.join(buttons)))
        routines = ('<section class="card wide" id="rt-list"><h2>Your routines (%d)</h2><ul class="plain rows">%s</ul>'
                    '<p class="sub">A higher level or limit, more machines, a renewal and turning one back on need your passkey. Each change makes a new version; a receipt names the version that allowed each press.</p></section>') % (
            len(s['routines']), ''.join(rows) or '<li class="empty">None yet. After a clean run of the same approved step on a listed website, you are offered one here and in Telegram.</li>')
        runs = ''.join('<tr><td>%s</td><td>%s <span class="sub">v%d</span></td><td>%s</td><td class="num">%d</td><td>%s</td><td><a href="%s/routines/run/%s">receipt</a></td></tr>' % (
            esc(clock(x['started'])), esc(x['name']), x['version'], esc(where(x.get('lane'))), x['presses'],
            esc('running' if x['status'] == 'active' else 'back to cards: ' + (x.get('end_reason') or '') if x['status'] == 'braked' else (x.get('end_reason') or 'ended')), root, esc(x['id'])) for x in s['runs'])
        runs_card = ('<section class="card wide" id="rt-runs"><h2>Recent runs</h2>%s</section>' % (
            ('<div class="scroll"><table><tr><th>Started</th><th>Routine</th><th>Where</th><th class="num">Presses without a card</th><th>How it ended</th><th></th></tr>%s</table></div>' % runs)
            if runs else '<p class="empty">No run yet.</p>'))
        locked = ('<section class="card wide" id="rt-locked"><h2>Not settings</h2>'
                  '<p class="small"><b>Never a routine</b>, on any website: steps about %s. These are read from the button\'s own words, the page title and the form\'s field names when a routine is offered and again at every press.</p>'
                  '<p class="small"><b>Every press is checked in code</b>, never by the assistant\'s judgment: %s. One check failing means the ordinary card. Two misses, a site error, a sign-in page or a human check send the rest of the run back to cards. '
                  'Declining a routine\'s card pauses the routine.</p>'
                  '<p class="small"><b>The passkey rule.</b> Anything that lets more run without a card needs a fresh passkey confirmation for that exact change. Tightening never does. The assistant can suggest nothing here: offers come from the record of your own approvals.</p>'
                  '<p class="small"><b>In this version</b> a routine covers steps in your own chat: a press on a button or link, picking an option, a tick, a choice in a list. Typing is never part of one. '
                  'Inside a browser task the final step keeps its card, and a browser a background task holds gets cards.</p></section>') % (
            esc('; '.join(s['never'])), esc('; '.join(s['checks'])))
        audit = ''.join('<li>%s · <b>%s</b> · %s <span class="sub">%s</span></li>' % (
            esc(clock(a['at'])), esc(a['what'].replace('_', ' ')), esc(a['by']),
            esc(', '.join('%s: %s' % (k, v if not isinstance(v, (dict, list)) else json.dumps(v)) for k, v in sorted(a['detail'].items()))[:200])) for a in s['audit'])
        audit_card = '<section class="card wide" id="rt-audit"><h2>Changes and events (last 40)</h2><ul class="plain">%s</ul></section>' % (audit or '<li class="empty">Nothing yet.</li>')
        return ('<p id="rt-msg" class="msg" role="status" aria-live="polite" hidden></p>' + self._passkey_note(sid) +
                '<div class="grid" data-routine-page>%s%s%s%s%s%s%s%s</div>' % (switch, defaults, allow, offers_card, routines, runs_card, locked, audit_card))

    def page_routine_offer(self, oid, sid):
        root = D().ROOT
        o = self.broker.call('routines_offer', {'id': oid}, True)
        s = self.broker.call('routines_state', {}, True)
        st, lim = s['settings'], s['limits']
        if o['status'] != 'offered':
            return '<section class="card"><h2>Offer</h2><p>This offer was already %s. <a href="%s/routines">Routines</a></p></section>' % (esc(o['status']), root)
        num = lambda name, label, value, lo, hi: (
            '<div><label for="of-%s">%s</label><input id="of-%s" name="%s" type="number" inputmode="numeric" min="%d" max="%d" value="%d" data-kind="int" data-top style="width:110px"></div>' % (name, esc(label), name, name, lo, hi, value))
        sig = o['sig']
        return ('<p id="rt-msg" class="msg" role="status" aria-live="polite" hidden></p>' + self._passkey_note(sid) +
                '<section class="card wide" data-routine-page><h2>Save this as a routine?</h2>'
                '<p><b>%s.</b></p>'
                '<div class="kv"><b>Learned from</b><span>%d cards you approved, unchanged, in one run on the %s (%s)</span>'
                '<b>The control</b><span>%s · the broker classes it %s</span>'
                '<b>Pages</b><span>%s%s</span>'
                '<b>Fields on those pages</b><span>%s (a page with any other kind of field gets a card)</span>'
                '%s</div>'
                '<p class="small">What it will not do: anything else on this website; a button with other words; a page with a password, upload or account-number field; a page that shows an error; '
                'a step the assistant marks as unsure. Each of those gets the ordinary card. Nothing about the questions, the answers or what was typed was kept to learn this.</p>'
                '<form class="inline" data-routine-form="%s">'
                '<div><label for="of-level">Cards in a run</label><select id="of-level" name="level" data-kind="int" data-top><option value="1"%s>One card starts each run</option><option value="2"%s>No card (a notice only)</option></select></div>'
                '%s%s%s'
                '<div><label for="of-machines">Machines</label><input id="of-machines" name="machines" type="text" value="%s" data-kind="machines" data-top style="width:150px"></div>'
                '<button class="primary">Save the routine (passkey)</button></form>'
                '<div class="actions"><button data-routine="%s">Not now</button> <a href="%s/routines">Back to Routines</a></div></section>') % (
            esc(o['what'][:1].upper() + o['what'][1:]), o['count'], esc(where(o.get('lane'))), esc(clock(o['created'])),
            esc(('"%s"' % sig['label']) if sig.get('label') else {'radio': 'a radio button (any option)', 'checkbox': 'a tick box', 'select': 'a list'}.get(sig.get('field'), 'a control')), esc(sig['class'].upper()),
            esc(sig['origin'] + sig['path']), (' · its form sends to ' + esc(sig['form'])) if sig.get('form') else '',
            esc(', '.join(o['fields']) or 'none'),
            ('<b>Route it saw</b><span>%s</span>' % esc(' → '.join(o['hints']))) if o.get('hints') else '',
            attr({'kind': 'grant', 'offer': o['id']}), ' selected' if st['default_level'] == 1 else '', ' selected' if st['default_level'] == 2 else '',
            num('presses_per_run', 'Presses in one run, at most', st['presses_per_run'], *lim['presses_per_run']),
            num('runs_per_day', 'Runs a day, at most', st['runs_per_day'], *lim['runs_per_day']),
            num('expiry_days', 'Expires after (days)', st['expiry_days'], *lim['expiry_days']),
            esc(machines_text(st['machines'])), attr({'kind': 'offer_decline', 'offer': o['id']}), root)

    def page_routine_run(self, rid):
        root = D().ROOT
        run = self.broker.call('routines_run', {'id': rid}, True)
        r = run.get('routine')
        rows = ''.join('<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
            i, esc(clock(a['at'])), esc(a['title'] or ''), esc(('"%s"' % a['label']) if a['label'] else 'a choice'), esc('; '.join(a['shown'])), esc(a['result']),
            ('<span class="chip ok">all %d passed</span>' % len(a['checks'])) if all(c.get('ok') for c in a['checks']) else esc(', '.join(c['name'] for c in a['checks'] if not c.get('ok'))))
            for i, a in enumerate(run['actions'], 1))
        return ('<section class="card wide"><h2>Run of "%s" <span class="sub">version %d</span></h2>'
                '<div class="kv"><b>Started</b><span>%s (%s)</span><b>Where</b><span>%s</span><b>Presses without a card</b><span>%d</span><b>State</b><span>%s</span></div>'
                '%s<p class="sub">Each row ran because every check passed at that moment; the assistant\'s note and the choices listed are what the card would have shown. '
                'The exact step and the page read it was prepared on are kept under its action id in Activity. <a href="%s/routines">Back to Routines</a></p></section>') % (
            esc(r['name'] if r else '(deleted routine)'), run['version'], esc(clock(run['started'])), esc(run.get('started_by') or ''), esc(where(run.get('lane'))), len(run['actions']),
            esc('running' if run['status'] == 'active' else ('back to cards: ' if run['status'] == 'braked' else 'ended: ') + (run.get('end_reason') or '')),
            ('<div class="scroll"><table><tr><th>#</th><th>When</th><th>Page</th><th>Pressed</th><th>Chosen on the page</th><th>Result</th><th>Checks</th></tr>%s</table></div>' % rows)
            if rows else '<p class="empty">No press ran without a card in this run.</p>', root)

    def routines_settings_card(self):
        """The line on Settings that leads here."""
        try:
            s = self.broker.call('routines_state', {}, True)
        except Exception:
            return ''
        return ('<section class="card" id="routines-card"><h2>Routines %s</h2><p class="small">Steps you approved card by card can run with fewer cards once you grant a routine for them. '
                '%d routine%s · %d website%s on the list%s.</p><a class="button" href="%s/routines">Open Routines</a></section>') % (
            '<span class="chip ok">on</span>' if s['settings']['enabled'] else '<span class="chip">off</span>', len(s['routines']), '' if len(s['routines']) == 1 else 's',
            len(s['settings']['sites']), '' if len(s['settings']['sites']) == 1 else 's', (' · %d offer%s waiting' % (len(s['offers']), '' if len(s['offers']) == 1 else 's')) if s['offers'] else '', D().ROOT)


JS = r'''
(function(){
// 0.57.0: Routines. Every change goes to the server first: one that only tightens is applied at once; one that loosens comes
// back with a passkey challenge bound to that exact change, and is applied only with the signed answer.
const PK=window.__procuratorPK;if(!PK||!document.querySelector('[data-routine-page]'))return;
const {$,say,must,pubGet,asResp,passkeyError}=PK;
const out=()=>$('#rt-msg')||$('#msg');
let busy=false;
async function apply(change,ctl){
 if(busy)return;busy=true;if(ctl)ctl.disabled=true;
 try{
  const a=await must('/routines/change/begin',{change});
  let j=a;
  if(!a.applied){
   say(out(),'Confirm with your passkey: '+a.summary+'.','');
   const c=await navigator.credentials.get(pubGet(a));
   j=await must('/routines/change',{change,ceremony:a.ceremony,...asResp(c)});
  }
  say(out(),j.message||'Done.','ok');
  if(j.go){location.href=j.go;return;}
  setTimeout(()=>location.reload(),700);
 }catch(e){say(out(),passkeyError(e),'bad');out()?.scrollIntoView({block:'nearest'});if(ctl)ctl.disabled=false;}
 finally{busy=false;}
}
document.addEventListener('click',e=>{
 const b=e.target.closest('button[data-routine]');if(!b)return;e.preventDefault();
 if(b.dataset.confirm&&!confirm(b.dataset.confirm))return;
 apply(JSON.parse(b.dataset.routine),b);
});
document.addEventListener('submit',e=>{
 const f=e.target.closest('form[data-routine-form]');if(!f)return;e.preventDefault();
 const change=JSON.parse(f.dataset.routineForm),set={};
 for(const el of f.elements){
  if(!el.name||el.disabled)continue;
  const raw=String(el.value).trim();
  if(el.dataset.was!==undefined&&raw===String(el.dataset.was))continue;      // only what changed is sent
  let v=raw;
  if(el.dataset.kind==='int'){if(raw==='')continue;v=parseInt(raw,10);}
  else if(el.dataset.kind==='machines'){v=(raw===''||raw.toLowerCase()==='all')?'all':raw.toLowerCase().split(/[\s,]+/).filter(Boolean);}
  else if(el.dataset.kind==='paths'){v=raw?raw.split(/[\s,]+/).filter(Boolean):[];}
  if(el.dataset.top!==undefined)change[el.name]=v;else set[el.name]=v;
 }
 if(change.kind==='settings'||change.kind==='routine'){
  if(!Object.keys(set).length){say(out(),'Nothing was changed.','');return;}
  change.set=set;
 }
 apply(change,f.querySelector('button:not([data-routine])'));
});
})();
'''
