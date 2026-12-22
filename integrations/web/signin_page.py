"""Phone sign-in page for saved site logins.

0.34.4 (Nov 11, ChatGPT sign-in): the page is now a sign-in card. It says in words what the site is asking for (user ID,
password, code, an approval on the phone, a choice of sign-in buttons), the owner fills native boxes (their password manager
works), and the server fills the site's own boxes and reports the next step. The picture of the page is a fallback under
"Show the page", drawn at phone width. Google/Apple/passkey steps the cloud browser cannot finish are named, with what to do.

Browserbase's live view has no mobile keyboard, so on a phone the owner could tap a login
field but not type into it (Nov 4, Leaveco). Worse, while that live view is embedded, iPhone shows no
keyboard for this page's own boxes either (Nov 5). So phones get a picture of the cloud browser that
refreshes every few seconds; a tap on the picture is a click there, and the boxes below type into it
(or their password manager fills them). Computers still get the live view. Text is held only in memory for that one
keyboard call: never stored, logged, shown to the bot, or sent to Telegram.

Served on 127.0.0.1 only; nginx forwards /assistant/signin/<token>[/keys|/done].
"""
import base64
import html
import http.server
import json
import re
import urllib.parse
import secrets
import socketserver

PATH = re.compile(r'^/assistant/signin/([A-Za-z0-9_-]{40,64})(/keys|/done|/login|/code|/shot|/tap|/scroll)?$')
import os
import owner_config
import brand as B
ORIGIN = owner_config.public_base()   # 0.46.2: from the box's settings
B_ROOT = '/assistant/dashboard'   # 0.56.2: the brand's fonts and mark are served by the dashboard (brand.py)

PAGE = '''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="referrer" content="no-referrer"><title>Private sign-in</title>
<style nonce="{nonce}">
{brand}
:root{{--warn:var(--warn-fg);--warnbg:var(--warn-bg);--bad:var(--bad-fg)}}
*{{box-sizing:border-box}}body{{margin:0;font:16px/1.45 var(--sans);background:var(--bg);color:var(--fg);-webkit-font-smoothing:antialiased}}
header{{padding:14px 16px;font-weight:600;background:var(--bar);color:var(--bar-fg);border-bottom:1px solid var(--bar-line);display:flex;gap:12px;align-items:center}}
header .mark{{flex:none}}header small{{display:block;font-weight:400;color:var(--bar-muted);font-size:13px}}
main{{padding:4px 16px calc(140px + env(safe-area-inset-bottom));max-width:640px;margin:0 auto}}
section,details{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px;margin-top:12px}}
h2{{font-size:15px;margin:0 0 6px}}p.hint{{margin:6px 0 0;color:var(--muted);font-size:14px}}
#now{{border-color:var(--accent)}}#headline{{font-size:18px;font-weight:600;line-height:1.3}}
#host{{color:var(--muted);font-size:13px;margin-top:4px;word-break:break-all}}
#siteerror{{margin-top:8px;color:var(--bad);font-weight:600}}
.notice{{margin-top:8px;padding:8px 10px;border-radius:10px;background:var(--warnbg);color:var(--warn);font-size:14px}}
#cmd{{display:flex;gap:8px;align-items:center;margin-top:8px}}#cmd code{{flex:1;font:15px var(--mono);padding:10px;border:1px solid var(--line);border-radius:10px;background:var(--bg);overflow-wrap:anywhere}}
input{{width:100%;font:17px var(--sans);padding:12px;border:1px solid var(--line2);border-radius:8px;background:var(--field);color:var(--fg);margin-top:8px}}
button{{font-size:16px;padding:12px 14px;border-radius:10px;border:1px solid var(--line2);background:transparent;color:var(--fg)}}
button{{font-family:var(--sans)}}button.primary{{background:var(--btn-bg);border-color:var(--btn-bg);color:var(--btn-fg);font-weight:600}}.wide{{width:100%;margin-top:10px}}
button:disabled{{opacity:.55}}button.link{{border:0;background:none;color:var(--accent);padding:8px 0 0;font-size:14px}}
.opts{{display:flex;flex-direction:column;gap:8px;margin-top:4px}}.opts button{{text-align:left}}
.row{{display:flex;gap:8px;align-items:flex-end}}.row input{{flex:1}}
.keys{{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}}.keys button{{flex:1 1 22%}}
summary{{font-weight:600;font-size:15px;cursor:pointer}}
#view{{border:1px solid var(--line);border-radius:10px;overflow:hidden;background:var(--card);margin-top:10px}}
#view iframe{{display:block;width:100%;height:60vh;border:0;background:#fff}}
#screen{{display:block;width:100%;height:auto;min-height:120px;background:#fff;touch-action:manipulation;cursor:pointer}}
.bar{{display:flex;gap:8px;padding:8px;align-items:center}}.bar button{{padding:8px 12px;font-size:15px}}.bar span{{flex:1;color:var(--muted);font-size:13px;text-align:right}}
#status{{min-height:1.4em;margin-top:10px;color:var(--muted)}}[hidden]{{display:none!important}}
</style></head><body>
<header>{mark}<div>{heading}: {site}<small>A cloud browser only you control. The assistant never sees what you enter here.</small></div></header>
<main>
<section id="now" aria-live="polite">
<div id="headline">Checking what the site is asking for…</div>
<div id="host"></div>
<div id="siteerror" hidden></div>
<div id="notices"></div>
<div id="cmd" hidden><code id="cmdtext"></code><button type="button" id="copy">Copy</button></div>
<button type="button" class="link" id="recheck">Check again</button>
</section>
<section id="choices" hidden><h2 id="choicehead">Buttons on the page</h2><div class="opts" id="options"></div></section>
<section id="signin"><h2>Sign in</h2>
<form id="login" autocomplete="on">
<input id="username" name="username" autocomplete="username" autocapitalize="off" autocorrect="off" spellcheck="false" placeholder="User ID or email">
<input id="password" name="password" type="password" autocomplete="current-password" placeholder="Password">
<button class="primary wide" type="submit">Continue</button></form>
<p class="hint">Tap a box and your iPhone offers saved passwords (Face ID fills both lines). Not suggested? Tap the key icon and search “{site}”. If the site asks for the email first, the email alone is enough.</p>
<button type="button" class="link" id="havecode">I have a code to enter</button></section>
<section id="codecard" hidden><h2>Verification code</h2>
<form id="code" class="row" autocomplete="on"><input id="otp" name="otp" autocomplete="one-time-code" inputmode="numeric" placeholder="Code"><button class="primary" type="submit">Send</button></form>
<p class="hint">A texted code appears above the keyboard; tap it.</p></section>
<button id="done" class="wide">{done}</button>
<div id="status" role="status"></div>
<details id="pagebox"><summary>Show the page</summary>
<div id="view" data-live="{live}">
<img id="screen" alt="The private browser (tap to press)">
<div class="bar"><button type="button" data-scroll="up" aria-label="Scroll up">▲</button><button type="button" data-scroll="down" aria-label="Scroll down">▼</button><button type="button" id="refresh" aria-label="Refresh">↻</button><button type="button" id="mode">Live view</button><span id="stamp"></span></div>
</div>
<p class="hint" id="viewhint">A picture of the website, updated every few seconds. Tap it to press a button or link, or to choose a box before typing below.</p>
<h2>Type into the box you tapped</h2>
<form id="free" class="row"><input id="text" autocapitalize="off" autocorrect="off" spellcheck="false" placeholder="Text"><button type="submit">Send</button></form>
<div class="keys"><button type="button" data-key="Tab">Next field</button><button type="button" data-key="Enter">Enter</button><button type="button" data-key="Backspace">⌫</button><button type="button" data-clear="1">Clear field</button></div>
</details>
<p class="hint">One-tap tip: in the Passwords app, open your {site} password → Edit → Add Website → {public_host}. It is then suggested here first.</p>
</main>
<script nonce="{nonce}">
const base=location.pathname,status=document.getElementById('status'),$=id=>document.getElementById(id);
const view=$('view'),img=$('screen'),stamp=$('stamp'),liveSrc=view.dataset.live,box=$('pagebox');
// A phone gets the site at phone width and the sign-in card first; a computer gets the live browser open.
const desktop=matchMedia('(hover: hover) and (pointer: fine)').matches,narrow=!desktop;
let card=null,busy=false,wantCode=false,ended=false;
function setBusy(on){{busy=on;document.querySelectorAll('form button,#options button,#done').forEach(b=>b.disabled=on);}}
async function post(path,body,quiet){{if(!quiet){{status.textContent='Working…';setBusy(true);}}
 try{{const r=await fetch(base+path,{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{...body,narrow}}),cache:'no-store',credentials:'omit'}});
  const j=await r.json();if(!quiet)status.textContent=j.ok?(j.message||''):(j.error||'Not sent.');if(j.card)render(j.card);soon();return j;}}
 catch(e){{if(!quiet)status.textContent='Connection problem. Try again.';return {{ok:false}};}}
 finally{{if(!quiet)setBusy(false);}}}}
function render(c){{card=c;$('headline').textContent=c.headline;$('host').textContent=c.host?'Page: '+c.host:'';
 $('siteerror').hidden=!c.site_error;$('siteerror').textContent=c.site_error?'The site says: “'+c.site_error+'”':'';
 const n=$('notices');n.textContent='';for(const t of c.notices||[]){{const d=document.createElement('div');d.className='notice';d.textContent=t;n.appendChild(d);}}
 $('cmd').hidden=!c.command;$('cmdtext').textContent=c.command||'';
 const o=$('options');o.textContent='';for(const label of c.options||[]){{const b=document.createElement('button');b.type='button';b.textContent=label;
  b.addEventListener('click',()=>post('/login',{{op:'choose',label}}));o.appendChild(b);}}
 $('choices').hidden=!(c.options||[]).length;$('choicehead').textContent=c.step==='choose'?'Choose how to sign in':'Other buttons on the page';
 const code=c.step==='code'||wantCode;
 $('codecard').hidden=!code;$('signin').hidden=code||!c.form;
 if(c.step==='choose')$('signin').before($('choices'));else $('codecard').after($('choices'));
 $('done').classList.toggle('primary',!!c.finish);
 if((c.step==='unknown'||(c.notices||[]).some(t=>t.includes('CAPTCHA')))&&!box.open)box.open=true;}}
async function check(){{if(busy||ended||document.hidden)return;await post('/login',{{op:'state'}},true);}}
$('recheck').addEventListener('click',async()=>{{status.textContent='Checking…';await post('/login',{{op:'state'}},true);status.textContent='';}});
$('havecode').addEventListener('click',()=>{{wantCode=true;if(card)render(card);else{{$('codecard').hidden=false;$('signin').hidden=true;}}$('otp').focus();}});
$('copy').addEventListener('click',async()=>{{try{{await navigator.clipboard.writeText($('cmdtext').textContent);status.textContent='Copied. Paste it in Telegram and send.';}}catch(e){{status.textContent='Press and hold the line to copy it.';}}}});
// While the site waits for an approval elsewhere (or I could not read the page), look again every few seconds.
setInterval(()=>{{if(card&&['approve','unknown'].includes(card.step))check();}},6000);
document.addEventListener('visibilitychange',()=>{{if(!document.hidden)check();}});
// The picture of the page: only fetched while "Show the page" is open.
let live=false,frame=null,loading=false,fails=0;
function refresh(){{if(live||loading||ended||document.hidden||!box.open)return;loading=true;img.src=base+'/shot?t='+Date.now()+(narrow?'&n=1':'');}}
function soon(){{setTimeout(refresh,900);}}
img.addEventListener('load',()=>{{loading=false;fails=0;stamp.textContent='Updated '+new Date().toLocaleTimeString([],{{hour:'numeric',minute:'2-digit',second:'2-digit'}});}});
img.addEventListener('error',()=>{{loading=false;if(++fails>=4){{ended=true;stamp.textContent='Picture stopped. Reload this page or ask the assistant for a new link.';}}}});
img.addEventListener('click',async e=>{{const r=img.getBoundingClientRect();if(!r.width||!r.height)return;
 status.textContent='Tapped.';await post('/tap',{{x:Math.min(1,Math.max(0,(e.clientX-r.left)/r.width)),y:Math.min(1,Math.max(0,(e.clientY-r.top)/r.height))}},true);setTimeout(check,1500);}});
function setLive(on){{live=on;
 if(on){{frame=document.createElement('iframe');frame.setAttribute('sandbox','allow-same-origin allow-scripts');frame.setAttribute('title','Private browser');frame.src=liveSrc;view.prepend(frame);img.hidden=true;}}
 else{{if(frame){{frame.remove();frame=null;}}img.hidden=false;refresh();}}
 $('mode').textContent=on?'Picture view':'Live view';$('viewhint').hidden=on;}}
$('mode').addEventListener('click',()=>setLive(!live));
$('refresh').addEventListener('click',()=>{{ended=false;fails=0;loading=false;refresh();}});
box.addEventListener('toggle',()=>{{if(box.open){{ended=false;fails=0;refresh();}}}});
document.querySelectorAll('[data-scroll]').forEach(b=>b.addEventListener('click',()=>post('/scroll',{{direction:b.dataset.scroll}},true)));
setInterval(refresh,3000);document.addEventListener('visibilitychange',refresh);
if(desktop){{box.open=true;setLive(true);}}
$('login').addEventListener('submit',async e=>{{e.preventDefault();const username=$('username').value,password=$('password').value;
 if(!username&&!password){{status.textContent='Fill your user ID or your password first.';return;}}$('password').value='';await post('/login',{{username,password}});}});
$('code').addEventListener('submit',async e=>{{e.preventDefault();const code=$('otp').value.trim();if(!code)return;$('otp').value='';wantCode=false;await post('/code',{{code}});}});
$('free').addEventListener('submit',async e=>{{e.preventDefault();const text=$('text').value;if(!text)return;$('text').value='';await post('/keys',{{text}});setTimeout(check,1200);}});
document.querySelectorAll('[data-key]').forEach(b=>b.addEventListener('click',async()=>{{await post('/keys',{{key:b.dataset.key}});setTimeout(check,1200);}}));
document.querySelector('[data-clear]').addEventListener('click',()=>post('/keys',{{clear:true}}));
$('done').addEventListener('click',async()=>{{const j=await post('/done',{{}});if(j.ok&&j.saved){{ended=true;$('done').disabled=true;$('headline').textContent='Saved. You can close this page.';}}}});
post('/login',{{op:'state'}},true);
</script></body></html>'''


def message_page(text):
    return B.plain_page(B_ROOT, 'Private sign-in', '<p class="pc-msg">' + html.escape(text) + '</p>', B.PLAIN_NONCE, 'Private sign-in')


def handler_for(broker):
    class Handler(http.server.BaseHTTPRequestHandler):
        server_version = 'owner'
        sys_version = ''

        def log_message(self, *args):  # never log paths (they carry the sign-in token)
            pass

        def send(self, status, body, ctype, nonce=None):
            if ctype.startswith('text/html'):       # 0.58.9: a message page gets a nonce here; every page, this device's colours
                body, own = B.seal(body)
                nonce, body = nonce or own, B.look(body, self.headers.get('Cookie'))
            data = body.encode()
            self.send_response(status)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            csp = ("default-src 'none'; frame-src https://www.browserbase.com; connect-src 'self'; img-src 'self'; font-src 'self'; base-uri 'none'; "
                   "form-action 'none'; frame-ancestors 'none'")
            if nonce:
                csp += f"; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'"
            self.send_header('Content-Security-Policy', csp)
            self.end_headers()
            self.wfile.write(data)

        def send_image(self, data):
            self.send_response(200)
            self.send_header('Content-Type', 'image/jpeg')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy', "default-src 'none'")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            m = PATH.match(self.path.split('?')[0])
            if m and m.group(2) == '/shot':
                try:
                    narrow = 'n=1' in (self.path.split('?', 1) + [''])[1].split('&')
                    out = broker.call('site_signin_shot', {'token': m.group(1), 'narrow': narrow}, True)
                    data = base64.b64decode(out['image_b64'], validate=True)
                    if not data.startswith(b'\xff\xd8') or len(data) > 4_000_000:
                        raise RuntimeError('not a picture')
                    return self.send_image(data)
                except ValueError as e:
                    return self.send(429 if str(e) == 'Too fast.' else 410, json.dumps({'ok': False, 'error': str(e)}), 'application/json')
                except Exception:
                    return self.send(503, '{"ok":false}', 'application/json')
            if not m or m.group(2):
                return self.send(404, message_page('Not found.'), 'text/html; charset=utf-8')
            try:
                info = broker.call('site_signin_page', {'token': m.group(1)}, True)
            except ValueError as e:
                return self.send(410, message_page(str(e)), 'text/html; charset=utf-8')
            except Exception:
                return self.send(503, message_page('The private browser is not available right now. Try again in a minute.'), 'text/html; charset=utf-8')
            live = info['live_view_url'] + ('&' if '?' in info['live_view_url'] else '?') + 'navbar=false'
            nonce = secrets.token_urlsafe(16)
            takeover = info.get('kind') == 'takeover'
            page = PAGE.format(nonce=nonce, brand=B.css(B_ROOT), mark=B.mark(B_ROOT, 32), public_host=html.escape(urllib.parse.urlsplit(ORIGIN).hostname or ''), site=html.escape(info['site']), live=html.escape(live, quote=True),
                               heading='Private browser' if takeover else 'Private sign-in', done='I’m done' if takeover else 'I’m signed in')
            self.send(200, page, 'text/html; charset=utf-8', nonce)

        def do_POST(self):
            m = PATH.match(self.path.split('?')[0])
            if not m or not m.group(2):
                return self.send(404, '{"ok":false}', 'application/json')
            origin = self.headers.get('Origin')
            if origin and origin != ORIGIN:
                return self.send(403, '{"ok":false,"error":"Wrong site."}', 'application/json')
            if (self.headers.get('Content-Type') or '').split(';')[0].strip() != 'application/json':
                return self.send(415, '{"ok":false}', 'application/json')
            try:
                length = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                length = -1
            if not 0 <= length <= 2048:
                return self.send(413, '{"ok":false,"error":"Too long."}', 'application/json')
            body = None
            try:
                body = json.loads(self.rfile.read(length) or b'{}')
                if not isinstance(body, dict):
                    raise ValueError('Bad request.')
                token = m.group(1)
                if m.group(2) == '/shot':
                    raise ValueError('Not found.')
                narrow = body.get('narrow') is True
                if m.group(2) == '/tap':
                    out = broker.call('site_signin_tap', {'token': token, 'x': body.get('x'), 'y': body.get('y'), 'narrow': narrow}, True)
                elif m.group(2) == '/scroll':
                    out = broker.call('site_signin_scroll', {'token': token, 'direction': body.get('direction'), 'narrow': narrow}, True)
                elif m.group(2) == '/keys':
                    broker.call('site_signin_keys', {'token': token, 'text': body.get('text'), 'key': body.get('key'), 'clear': body.get('clear'), 'narrow': narrow}, True)
                    out = {'ok': True, 'message': 'Sent. Check the page.'}
                elif m.group(2) == '/login' and body.get('op') == 'state':
                    # 0.34.4: the sign-in card's questions travel on the existing /login route (no web-server change needed).
                    out = broker.call('site_signin_state', {'token': token, 'narrow': narrow}, True)
                elif m.group(2) == '/login' and body.get('op') == 'choose':
                    out = broker.call('site_signin_choose', {'token': token, 'label': body.get('label'), 'narrow': narrow}, True)
                elif m.group(2) == '/login':
                    out = broker.call('site_signin_login', {'token': token, 'username': body.get('username'), 'password': body.get('password'), 'narrow': narrow}, True)
                elif m.group(2) == '/code':
                    out = broker.call('site_signin_code', {'token': token, 'code': body.get('code'), 'narrow': narrow}, True)
                else:
                    r = broker.call('site_signin_done', {'token': token}, True)
                    saved = r.get('status') in ('owner_connected', 'done')
                    out = {'ok': True, 'saved': saved,
                           'message': ('Done. The assistant continues by itself; you can close this page.' if saved else (r.get('note') or 'Not saved yet.'))}
            except ValueError as e:
                out = {'ok': False, 'error': str(e)}
            except Exception:
                out = {'ok': False, 'error': 'Not sent. Try again.'}
            body = None  # the typed text is not kept
            self.send(200, json.dumps(out), 'application/json')
    return Handler


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


def start(broker, port=3340):
    import threading
    server = Server(('127.0.0.1', port), handler_for(broker))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
