"""Dashboard › Phone (0.57.4, plan Track E): connect Twilio, choose or buy a number, turn calls on (0.59.1), set up
voicemail forwarding with the carrier's own code. The Twilio token goes to the root applier once and is never shown again;
every Twilio call runs there (phone_setup.py). Connecting, buying and wiring need a passkey sign-in; buying also needs a
passkey approval bound to the exact number and monthly price."""
import html
import json

import page_i18n
import phone_setup as PS


def esc(s):
    return html.escape(str(s), quote=True)


TRIAL_NOTE = ('This is a Twilio trial account. During the trial Twilio connects calls only to and from numbers you verified with '
              'Twilio, runs its own sample call instructions instead of PROCURATOR\'s, and stops at 75 minutes. Upgrade the account '
              '(Twilio Console › Upgrade, add a payment method) before using it here.')


class PhoneViews:
    """Mixin for dashboard.Dashboard (uses need_passkey, passkeys, vault_can_act and setup_applier from the vault views)."""

    def phone_applier(self):
        return self.setup_applier

    def phone_status(self):
        try:
            return PS.status()
        except Exception:
            return {'connected': False}

    def calls_status(self):
        """0.59.1: is the phone service on, being set up, or what stopped it last time (voice_setup.py; no secrets)."""
        import voice_setup
        try:
            return voice_setup.status()
        except Exception:
            return {'state': 'off'}

    @staticmethod
    def own_cell():
        """The owner's cell as saved by the last "Turn on calls", to fill the box in again."""
        import os
        from pathlib import Path
        try:
            d = json.loads((Path(os.environ.get('PROCURATOR_VOICE_HTTP_STATE', '/var/lib/procurator-voice-http')) / 'settings.json').read_text())
            return str(d.get('testNumber') or '')
        except (OSError, ValueError):
            return ''

    def phone_api(self, method, parts, body, sid):
        if not parts or parts[0] != 'phone':
            return None
        if method == 'GET' and parts == ['phone']:
            c = self.calls_status()
            return {**self.phone_status(), 'calls': c['state'], 'message': c.get('text') or ''}
        if method != 'POST':
            return None
        self.need_passkey(sid)
        rest = parts[1:]
        run = self.phone_applier()
        import setup_core
        try:
            if rest == ['connect']:
                r = run('phone_connect', {'sid': str(body.get('sid') or '').strip(), 'token': str(body.get('token') or '').strip()}, timeout_s=60)
                msg = 'Connected %s.' % (r.get('name') or 'your Twilio account')
                if r.get('trial'):
                    msg += ' ' + TRIAL_NOTE
                return {'message': msg, 'trial': r.get('trial'), 'numbers': r.get('numbers', []), 'line': r.get('line')}
            if rest == ['numbers']:
                ac = str(body.get('area_code') or '').strip()
                return run('phone_numbers', {'area_code': ac or None}, timeout_s=60)
            if rest == ['buy', 'begin']:
                number, price = str(body.get('number') or ''), body.get('monthly_usd')
                if not PS.US_NUMBER.fullmatch(number) or not isinstance(price, (int, float)):
                    raise ValueError('Choose a number from the search.')
                return self.passkeys.begin_assert('phone-buy', {'number': number, 'monthly_usd': round(float(price), 2)})
            if rest == ['buy', 'finish']:
                proof = self.passkeys.finish_assert(body.get('ceremony'), 'phone-buy', body.get('credential_id'), body.get('response'))
                number, price = str(body.get('number') or ''), body.get('monthly_usd')
                if proof['binding'] != {'number': number, 'monthly_usd': round(float(price or 0), 2)}:
                    raise ValueError('The number or price changed while you were approving. Nothing was bought.')
                r = run('phone_buy', {'number': number, 'monthly_usd': proof['binding']['monthly_usd']}, timeout_s=60)
                return {'message': 'Bought %s on your Twilio account ($%.2f a month). Now press "Use this number".' % (PS.pretty(r['number']), proof['binding']['monthly_usd']),
                        'number': r['number']}
            if rest == ['sms']:                    # 0.57.5: text messages on/off
                on = body.get('on') in (True, 'true', '1', 'on')
                r = run('phone_sms', {'on': on, 'registration': str(body.get('registration') or '')}, timeout_s=30)
                return {'message': ('Text messages are on, from %s. Every text still needs your /smssend approval in Telegram.' % PS.pretty(r['from']))
                        if r.get('enabled') else 'Text messages are off. Drafts can still be written; nothing is sent.'}
            if rest == ['choose']:                 # 0.59.1: remember the number; "Turn on calls" points it here
                r = run('phone_choose', {'number': str(body.get('number') or '')}, timeout_s=60)
                return {'message': '%s is chosen. Next: turn on calls (step 3).' % PS.pretty(r['number']), 'number': r['number']}
            if rest == ['calls']:                  # 0.59.1: turn the phone service on or off; the page follows it
                on = body.get('on') in (True, 'true', '1', 'on')
                if on:
                    run('phone_on', {'cell': str(body.get('cell') or '').strip(), 'number': str(body.get('number') or '') or None,
                                     'move': body.get('move') in (True, 'true', '1', 'on')}, timeout_s=120)
                    return {'message': 'Checked. Calls are being turned on; this page shows each step.'}
                run('phone_off', {}, timeout_s=60)
                return {'message': 'Calls are being turned off.'}
            if rest == ['options']:                # 0.59.1: orders by phone, greeting in both languages (at once, no restart)
                yes = lambda v: v in (True, 'true', '1', 'on')
                r = run('phone_options', {k: yes(body[k]) for k in ('orders', 'both') if k in body}, timeout_s=60)
                if 'both' in body and 'orders' not in body:
                    return {'message': 'Saved. The voicemail greeting now offers both languages.' if r['both'] else 'Saved. The voicemail greeting is in your language only.'}
                return {'message': 'Orders by phone are on. Call your assistant\'s number from your cell.' if r['orders'] else 'Orders by phone are off. Calls from your cell are answered as voicemail.'}
            if rest == ['wire']:
                r = run('phone_wire', {'number': str(body.get('number') or '')}, timeout_s=90)
                return {'message': '%s now rings this server. Calls to it reach your assistant.' % PS.pretty(r['number']), 'number': r['number']}
        except setup_core.SetupError as e:
            raise ValueError(str(e))
        return None

    def page_phone(self, sid):
        st = self.phone_status()
        can = self.vault_can_act(sid)
        gate = '' if can else '<p class="msg bad">Sign in with your passkey to change phone settings (this page only shows them now).</p>'
        acct = ('<p>Connected: Twilio account <span class="tg">%s</span> %s</p>' % (esc(st.get('account') or ''), '<span class="chip attention">trial</span>' if st.get('trial') else '')
                if st.get('connected') else '<p class="sub">Not connected.</p>')
        trial = '<p class="msg bad">%s</p>' % esc(TRIAL_NOTE) if st.get('trial') else ''
        connect = ('<section class="card wide"><h2>1. Your Twilio account</h2>%s%s%s'
                   '<ol class="steps"><li>Sign up or sign in at twilio.com (your own account; Twilio bills you directly).</li>'
                   '<li>Twilio Console › Account info: copy the <b>Account SID</b> (starts with AC) and the <b>Auth Token</b> (press Show).</li>'
                   '<li>Paste both here. They are checked with Twilio and kept only on this server, readable by root; this page never shows the token again.</li></ol>'
                   '<form class="inline" data-post="/phone/connect" data-msg="#phone-msg" autocomplete="off">'
                   '<div><label>Account SID</label><input name="sid" required pattern="AC[0-9a-fA-F]{32}" spellcheck="false" autocomplete="off" placeholder="AC…"></div>'
                   '<div><label>Auth Token</label><input name="token" type="password" required spellcheck="false" autocomplete="new-password"></div>'
                   '<button class="primary"%s>Connect and check</button></form></section>') % (acct, trial, gate, '' if can else ' disabled')
        line = st.get('line')
        number = ('<section class="card wide"><h2>2. The assistant\'s number</h2>%s'
                  '<div class="actions"><button class="small" data-phone-numbers="1"%s>Show my Twilio numbers</button></div>'
                  '<form class="inline" data-phone-search="1"><div><label>Or buy one: area code</label><input name="area_code" inputmode="numeric" pattern="[2-9][0-9]{2}" maxlength="3" placeholder="614"></div>'
                  '<button%s>Search</button></form><div id="phone-numbers"></div>'
                  '<p class="sub">A new number is charged to your own Twilio account every month; the price comes from Twilio when you search and you approve it with your passkey. '
                  'Choosing a number changes nothing at Twilio until you turn on calls.</p></section>') % (
                      ('<p>Current line: <b>%s</b></p>' % esc(PS.pretty(line))) if line else '<p class="sub">No number chosen yet.</p>',
                      '' if can and st.get('connected') else ' disabled', '' if can and st.get('connected') else ' disabled')
        vm = self.voice_key_card() + self.calls_card(st, can) + self.voicemail_card(line) + self.sms_card(st, can)
        cost = ('<section class="card wide"><h2>Cost and what callers hear</h2><ul class="plain">'
                '<li>Twilio bills you: the number every month, and each call by the minute (twilio.com/voice/pricing/us). Your AI model account pays for the voice and for a short summary of each message.</li>'
                '<li>Voicemail takes at most %d messages a day, and %d from the same caller; after that callers hear a short notice instead.</li>'
                '<li>The greeting says it is an AI assistant and that it will write the message down. No audio is recorded; you get the words.</li>'
                '<li>Some US states require every party\'s consent to record a call. PROCURATOR does not record audio; this is not legal advice.</li></ul></section>') % (
                    PS.VOICEMAIL_DAILY, PS.VOICEMAIL_PER_CALLER)
        intro = ('<section class="card wide"><h2>Phone calls and voicemail</h2><p class="small">Your assistant gets its own phone number on your Twilio account. '
                 'It places the calls you approve, takes your orders when you call it, and answers the calls you miss when your carrier forwards them (voicemail). It speaks English and Spanish.</p>'
                 '<div id="phone-msg" class="msg" role="status" aria-live="polite" tabindex="-1" hidden></div></section>')
        return '<div class="grid">' + intro + connect + number + vm + cost + '</div>'

    def calls_card(self, st, can):
        """0.59.1, step 3: the phone service itself. One button; the checks and the undo are in voice_setup.py."""
        c = self.calls_status()
        head = '<section class="card wide" id="calls" data-calls="%s"><h2>3. Turn on calls</h2>' % esc(c['state'])
        if c['state'] == 'working':
            return head + ('<p><span class="chip attention">working</span> <span id="calls-step">%s</span></p><p class="sub">About 5 minutes in all. You can close this page; '
                           'it goes on by itself.</p></section>') % esc(c.get('text') or 'Working…')
        try:
            key = self.api_keys.saved('openai')
        except Exception:
            key = False
        # What failed and how it ended are two sentences of ours: translated one by one, from the messages' list as well as the pages'.
        failed = '<p class="msg bad">%s</p>' % ' '.join(esc(page_i18n.say(x)) for x in c.get('error_parts') or [c['error']]) if c.get('error') else ''
        opt = lambda key, on, title, text: (
            '<p><span class="chip %s">%s</span> <b>%s</b> <button class="small" data-post="/phone/options" data-msg="#phone-msg" data-body=\'{"%s":%s}\' aria-label="%s: %s"%s>%s</button></p><p class="sub">%s</p>' % (
                'ok' if on else '', 'on' if on else 'off', title, key, 'false' if on else 'true', title, 'turn off' if on else 'turn on', '' if can else ' disabled', 'Turn off' if on else 'Turn on', text))
        orders = opt('orders', c.get('orders', True), 'Take my orders by phone',
                     'Call your assistant\'s number from your own cell and ask for anything, as in Telegram, in English or Spanish. Or send <code>/callme</code> and it calls you. '
                     'The answer is said on the call and also goes to Telegram; anything that needs your approval still waits for you there. '
                     'If your phone company does not confirm that it is your number, the assistant hangs up and calls you back.')
        both = opt('both', c.get('both', True), 'Greet callers in both languages', 'People who reach the voicemail are told, in one short sentence, that they can also speak the other language. It answers in English or Spanish either way.')
        cell = PS.pretty(self.own_cell()) if self.own_cell() else ''
        box = ('<div><label for="calls-cell">Your own cell phone (US)</label><input id="calls-cell" name="cell" type="tel" inputmode="tel" autocomplete="tel" required value="%s" placeholder="(___) ___-____"></div>' % esc(cell))
        if c['state'] == 'on':
            note = '<p class="sub">%s</p>' % esc(c['note']) if c.get('note') else ''
            dis = '' if can else ' disabled'
            return head + ('<p><span class="chip ok">on</span> %s</p>%s%s<ol class="steps"><li>Try it: send <code>/calltest</code> to your assistant in Telegram and approve it. Your cell rings.</li>'
                           '<li>Every call it places to someone else still waits for your <code>/callapprove</code> line.</li></ol>'
                           '<form class="inline" data-post="/phone/calls" data-msg="#phone-msg"><input type="hidden" name="on" value="true">%s<button%s>Save and restart calls</button></form>%s%s'
                           '<div class="actions"><button class="small danger" data-post="/phone/calls" data-body=\'{"on":false}\' data-confirm="Turn calls and voicemail off? Your number stops ringing this server."%s>Turn calls off</button></div></section>') % (
                               esc(PS.pretty(st.get('line'))), failed, note, box, dis, orders, both, dis)
        ready = [(st.get('connected') and not st.get('trial'), 'Twilio connected, not a trial account'), (st.get('line'), 'The assistant\'s number chosen'), (key, 'OpenAI key saved')]
        todo = ''.join('<li><span class="chip %s">%s</span> %s</li>' % (('ok', 'ready') + (esc(t),) if ok else ('attention', 'missing') + (esc(t),)) for ok, t in ready)
        go = can and all(ok for ok, _ in ready)
        return head + ('%s<ul class="plain">%s</ul><p class="sub">The server checks everything first, installs the phone service, restarts the assistant and only then points your number here. '
                       'It takes about 5 minutes, and Telegram does not answer for about 3 of them. If a step fails, everything goes back as it was. No call is placed.</p>'
                       '<form class="inline" data-post="/phone/calls" data-msg="#phone-msg"><input type="hidden" name="on" value="true">%s'
                       '<div><label><input type="checkbox" name="move" value="true"> Move it here if another PROCURATOR server uses this number</label></div>'
                       '<button class="primary"%s>Turn on calls</button></form></section>') % (failed, todo, box, '' if go else ' disabled')

    def voice_key_card(self):
        """0.57.5: the realtime voice needs an OpenAI key; it is saved on Settings › API keys (no terminal)."""
        try:
            ok = self.api_keys.saved('openai')
        except Exception:
            ok = False
        return ('<section class="card wide"><h2>Voice for calls</h2><p>%s</p><p class="sub">Calls speak with OpenAI\'s realtime voice, billed to your OpenAI account. '
                'The key is entered once on <a href="%s/settings#keys">Settings › API keys › OpenAI</a> (checked there, then the assistant restarts to use it).</p></section>') % (
            '<span class="chip ok">OpenAI key saved</span>' if ok else '<span class="chip attention">No OpenAI key yet</span> Calls cannot speak until it is saved.', esc(self.dash_root()))

    def dash_root(self):
        try:
            import dashboard
            return dashboard.ROOT
        except Exception:
            return ''

    def sms_card(self, st, can):
        s = PS.sms_status()
        if s['enabled']:
            body = ('<p><span class="chip ok">on</span> from %s (%s)</p><div class="actions"><button class="small danger" data-post="/phone/sms" data-body=\'{"on":false}\'%s>Turn text messages off</button></div>' % (
                esc(PS.pretty(s['from'] or '')), esc({'10dlc': 'A2P 10DLC', 'tollfree': 'toll-free verified'}.get(s['registration'], s['registration'] or '')), '' if can else ' disabled'))
        else:
            body = ('<p class="sub">Off. US carriers block business texts from numbers that are not registered: first register the number in the Twilio Console '
                    '(Messaging › Regulatory: an A2P 10DLC brand and campaign, or toll-free verification). That takes Twilio a few days.</p>'
                    '<form class="inline" data-post="/phone/sms" data-msg="#phone-msg"><input type="hidden" name="on" value="true"><div><label>The number is registered as</label>'
                    '<select name="registration"><option value="">choose…</option><option value="10dlc">A2P 10DLC (campaign approved)</option><option value="tollfree">toll-free (verified)</option></select></div>'
                    '<button class="primary"%s>Turn text messages on</button></form>' % ('' if can and st.get('line') else ' disabled'))
        return '<section class="card wide"><h2>Text messages</h2>%s<p class="sub">Every text still needs your /smssend approval in Telegram.</p></section>' % body

    @staticmethod
    def reception_on():
        import os
        from pathlib import Path
        try:
            d = json.loads((Path(os.environ.get('PROCURATOR_VOICE_HTTP_STATE', '/var/lib/procurator-voice-http')) / 'settings.json').read_text())
            return bool(d.get('receptionEnabled'))
        except (OSError, ValueError):
            return False

    def voicemail_card(self, line):
        if not line:
            return ('<section class="card wide"><h2>4. Voicemail</h2><p class="sub">Choose the assistant\'s number first. Then your carrier forwards the calls you do not answer to it.</p></section>')
        blocks = []
        for cid in ('verizon', 'tmobile', 'other'):
            f = PS.forwarding(cid, line)
            codes = ''.join('<li><code class="big">%s</code> <button class="small" data-copy="%s">Copy</button></li>' % (esc(c), esc(c)) for c in f['on'])
            off = ''.join('<code>%s</code> ' % esc(c) for c in f['off'])
            blocks.append('<details><summary><b>%s</b></summary>%s<p class="sub">%s</p>%s<p class="sub">From %s, checked %s.</p></details>' % (
                esc(f['title']), ('<p>On your cell phone, open the keypad, type %s and press Call. Wait for the confirmation.</p><ol class="plain">%s</ol>' % (
                    'each code' if len(f['on']) > 1 else 'the code', codes)) if f['on'] else '',
                esc(f['note']), ('<p class="sub">To turn it off: %s</p>' % off) if off else '', esc(f['source']), esc(f['checked'])))
        return ('<section class="card wide"><h2>4. Voicemail</h2><p class="sub">Calls you do not answer go to the assistant (%s), which takes the message and sends it to you as a VOICEMAIL message. '
                'iPhone does not dial codes with * or # from a link, so type them on the keypad.</p>%s%s'
                '<ol class="steps"><li>From another phone, call your cell and let it ring out. The message reaches you as VOICEMAIL within a minute; Setup › Voicemail turns green.</li>'
                '<li><b>iPhone:</b> turn off Live Voicemail (Settings › Apps › Phone › Live Voicemail), or the iPhone keeps the call and your carrier never forwards it. If the switch is not there, your iPhone does not have it (it depends on the phone\'s language and region) and there is nothing to turn off.</li>'
                '<li>The assistant never answers its own forwarded calls: when it calls your cell and you do not pick up, its call simply ends.</li></ol></section>') % (
                    esc(PS.pretty(line)), '' if self.reception_on() else
                    '<p class="msg bad">Voicemail answering is off on this server, so forwarded calls are not answered yet. Turn on calls first (step 3), then set up forwarding.</p>',
                    ''.join(blocks))


JS = r"""
(()=>{const V=window.procuratorVault||{};const $=s=>document.querySelector(s);const msg=$('#phone-msg');
const say=(t,k)=>{if(!msg)return;msg.hidden=false;msg.className='msg '+(k||'');msg.textContent=t;msg.focus();};
const post=V.post||(async(p,b)=>{throw new Error('Reload the page.');});
const pretty=n=>{const d=String(n).replace(/\D/g,'').slice(-10);return d.length===10?'('+d.slice(0,3)+') '+d.slice(3,6)+'-'+d.slice(6):n;};
function render(r){const box=$('#phone-numbers');if(!box)return;box.textContent='';
 const list=(title,items,act)=>{if(!items.length)return;const h=document.createElement('h3');h.textContent=title;box.append(h);const ul=document.createElement('ul');ul.className='plain';
  for(const it of items){const li=document.createElement('li');const b=document.createElement('b');b.textContent=pretty(it.number);li.append(b);
   if(it.place){li.append(' · '+it.place);} if(it.number===r.line){li.append(' (current line)');}
   const btn=document.createElement('button');btn.className='small';btn.textContent=act;btn.dataset.number=it.number;btn.dataset.act=act;
   if(act.startsWith('Buy'))btn.dataset.price=String(r.monthly_usd);if(it.voice===false||it.routed_elsewhere){btn.disabled=true;li.append(it.routed_elsewhere?' (routed to a Twilio app)':' (no voice)');}
   li.append(' ',btn);ul.append(li);}box.append(ul);};
 list('Your numbers',r.owned||[],'Use this number');
 if(r.available)list('Available'+(r.monthly_usd!=null?' at $'+Number(r.monthly_usd).toFixed(2)+' a month':''),r.available,'Buy for $'+Number(r.monthly_usd||0).toFixed(2)+'/month');
 if(r.trial)say('Trial account: Twilio allows one number and connects only verified callers. Upgrade the Twilio account before using it here.','bad');}
document.addEventListener('click',async e=>{const n=e.target.closest('button[data-phone-numbers]');if(n){n.disabled=true;say('Asking Twilio…','');
  try{render(await post('/phone/numbers',{}));say('Your Twilio numbers are below.','ok');}catch(err){say(err.message,'bad');}n.disabled=false;return;}
 const b=e.target.closest('#phone-numbers button[data-number]');if(b){b.disabled=true;
  try{if(b.dataset.act.startsWith('Buy')){const p={number:b.dataset.number,monthly_usd:Number(b.dataset.price)};
     if(!confirm('Buy '+pretty(p.number)+' for $'+p.monthly_usd.toFixed(2)+' a month on your Twilio account?')){b.disabled=false;return;}
     const o=await post('/phone/buy/begin',p);const c=await navigator.credentials.get(V.pubGet(o));const j=await post('/phone/buy/finish',{...p,ceremony:o.ceremony,...V.asResp(c)});say(j.message,'ok');}
   else{const j=await post('/phone/choose',{number:b.dataset.number});say(j.message,'ok');setTimeout(()=>location.reload(),2500);}}
  catch(err){say(err.message,'bad');b.disabled=false;}return;}
 const cp=e.target.closest('button[data-copy]');if(cp){try{await navigator.clipboard.writeText(cp.dataset.copy);cp.textContent='Copied';}catch{cp.textContent='Select and copy';}}});
// 0.59.1: while calls are being turned on or off, show each step, and load the page again when it is over.
const card=$('#calls');if(card&&card.dataset.calls==='working'){const step=$('#calls-step');const tick=async()=>{let again=true;
  try{const r=await fetch(location.pathname.replace(/\/phone\/?$/,'/api/phone'),{credentials:'same-origin'});if(r.ok){const j=await r.json();
   if(j.calls&&j.calls!=='working'){again=false;location.reload();return;}if(j.message&&step)step.textContent=j.message;}}catch(err){}
  if(again)setTimeout(tick,4000);};setTimeout(tick,3000);}
document.addEventListener('submit',async e=>{const f=e.target.closest('form[data-phone-search]');if(!f)return;e.preventDefault();const ac=f.area_code.value.trim();
 say('Searching Twilio…','');try{render(await post('/phone/numbers',{area_code:ac}));say('Numbers in '+ac+' are below.','ok');}catch(err){say(err.message,'bad');}});
})();
"""
