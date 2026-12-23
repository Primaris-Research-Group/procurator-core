"""Browser setup wizard (0.30.0, Tier 1 of the lay-person install plan).

The installer mints a one-time link and prints it:  https://<domain>/assistant/dashboard/setup/<token>
Opening it walks the owner through four steps on one page, with nothing typed into a terminal:

  1. Model key      — Anthropic key, checked live, saved to .env
  2. Telegram bot   — BotFather token, checked with getMe (shows the bot's @name)
  3. Your phone     — one button opens the bot with a one-time start code; pressing Start makes the presser the owner
                      (setup_core.wait_for_start). Then owner.json, PROCURATOR_OWNER_ID, the Telegram allow-list and a gateway
                      restart are applied, the bot says hello, and the page hands over to the dashboard (Accounts tab) with a
                      single-use sign-in link.
  4. Your passkey   — 0.57.0. The page makes the one-time passkey link itself (the same 10-minute, single-use link as
                      `sudo procurator passkey-link`) and shows it as a button and as a QR code, with one instruction: create
                      it on the phone you will sign in with. Before this step existed the first passkey needed a root command
                      nobody was told about, and a passkey made on the wrong device looked, on the phone, like "a passkey
                      that does not exist".

Security:
  * the link is 32 random bytes, stored only as a SHA-256 hash, valid 24 hours, and dead once setup completes;
  * a box that already has an owner refuses the wizard unless the link was minted with --reconfigure;
  * POSTs must be JSON and carry the X-Procurator-Setup header (a cross-site form cannot), and the Origin must match;
  * keys and tokens are never echoed, rendered, logged or returned; status shows only "saved" and the bot's @username;
  * step 4 works only after setup has completed, only while the box has no passkey at all, only inside the link's two-hour
    grace window and at most PASSKEY_LINKS times; each new passkey link retires the one before. It is not tied to one browser:
    the page tells a computer user to open the setup page (or scan the code) on the phone that should hold the passkey.

CLI (the installer runs this as root):
  python3 setup_wizard.py mint --base https://box.example.com [--hours 24] [--reconfigure]   -> prints the URL
"""
import hashlib
import html
import json
import os
import re
import secrets
import sys
import threading
import time
from pathlib import Path

import brand as B
import setup_core as core

ROOT = '/assistant/dashboard'
LINK_FILE = 'setup-link.json'
TOKEN = re.compile(r'[A-Za-z0-9_-]{40,64}')
PASSKEY_LINKS = 5          # passkey links one setup link may make (each lasts 10 minutes and retires the one before)


def _h(v):
    return hashlib.sha256(v.encode()).hexdigest()


CLAIM_FILE = 'setup-claim.json'
CLAIM_HASH = re.compile(r'[0-9a-f]{64}')
CLAIM_TOKEN = re.compile(r'[A-Za-z0-9_-]{40,64}')
CLAIM_HOURS = 48


class Claims:
    """0.57.4 (plan A1): the no-terminal start. The start page makes a random claim token in the visitor's browser and puts only its
    SHA-256 into the droplet's user data (cloud-init). The installer registers that hash here. Opening
    /assistant/dashboard/setup/claim?t=TOKEN once, within 48 hours of install, mints the one-time setup link and goes to it.
    The token is single use; the hash alone opens nothing; the start page stores nothing on any server."""

    def __init__(self, state_dir, now=time.time):
        self.path = Path(state_dir) / CLAIM_FILE
        self.now = now

    def register(self, hash_hex):
        if not isinstance(hash_hex, str) or not CLAIM_HASH.fullmatch(hash_hex):
            raise ValueError('The claim is a SHA-256 in hex (64 characters).')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps({'hash': hash_hex, 'created': self.now(), 'used': None}))
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.path)

    def _read(self):
        try:
            return json.loads(self.path.read_text())
        except (OSError, ValueError):
            return None

    def state(self):
        rec = self._read()
        if not rec:
            return 'none'
        if rec.get('used'):
            return 'claimed'
        return 'waiting' if rec.get('created', 0) + CLAIM_HOURS * 3600 >= self.now() else 'expired'

    def redeem(self, token, links, base):
        """The setup link's address, or None (wrong, used or expired token). Marks the claim used before minting."""
        if not isinstance(token, str) or not CLAIM_TOKEN.fullmatch(token):
            return None
        rec = self._read()
        if not rec or rec.get('used') or rec.get('created', 0) + CLAIM_HOURS * 3600 < self.now():
            return None
        if not secrets.compare_digest(rec.get('hash', ''), _h(token)):
            return None
        rec['used'] = self.now()
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(rec))
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.path)
        return links.mint(base)


class SetupLinks:
    """The one live setup link, stored as a hash in the web broker's state directory."""

    def __init__(self, state_dir, now=time.time):
        self.path = Path(state_dir) / LINK_FILE
        self.now = now

    def mint(self, base, hours=24, reconfigure=False):
        token = secrets.token_urlsafe(32)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._write({'hash': _h(token), 'created': self.now(), 'expires': self.now() + hours * 3600,
                     'reconfigure': bool(reconfigure), 'used': None, 'done': None})
        return base.rstrip('/') + ROOT + '/setup/' + token

    def _write(self, rec):
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(rec))
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.path)

    def _read(self):
        try:
            return json.loads(self.path.read_text())
        except (OSError, ValueError):
            return None

    def check(self, token, grace_s=7200):
        """The record when the token is the live one. A completed link keeps answering (status only) for `grace_s` so the page
        can show "done" across the broker restart that completion causes."""
        if not isinstance(token, str) or not TOKEN.fullmatch(token):
            return None
        rec = self._read()
        if not rec or not secrets.compare_digest(rec.get('hash', ''), _h(token)):
            return None
        if rec.get('used'):
            return rec if (rec.get('done') and rec['used'] + grace_s > self.now()) else None
        return rec if rec.get('expires', 0) >= self.now() else None

    def complete(self, owner_name, bot):
        rec = self._read() or {}
        rec['used'] = self.now()
        rec['done'] = {'owner': str(owner_name or '')[:40], 'bot': str(bot or '')[:60]}
        self._write(rec)

    def count_passkey_link(self, token):
        """One more passkey link for this setup link. Returns how many it has made now, or None when it may make no more."""
        rec = self.check(token)
        if not rec or not rec.get('done'):
            return None
        n = int(rec.get('passkey_links') or 0)
        if n >= PASSKEY_LINKS:
            return None
        rec['passkey_links'] = n + 1
        self._write(rec)
        return n + 1


class Wizard:
    """One setup in progress. The verified bot token is held in memory only until the applier writes it to .env."""

    def __init__(self, links, box, apply=None, opener=None, login_link=None, timezone='', passkeys=None, public='', set_language=None):
        self.links, self.box = links, box
        self.set_language = set_language        # 0.58.7: callable(code) -> 'en'|'es' (the broker keeps the owner's language)
        self.lang = ''                          # what this setup page chose; '' until it does
        self.passkeys = passkeys                # callable() -> the dashboard's Passkeys (0.57.0, step 4), or None on a box without them
        self.public = public.rstrip('/')        # https://this.box (the passkey link is absolute: it is also drawn as a QR code)
        self.apply = apply or core.FileApplier(links.path.parent)
        self.opener = opener or core._urlopen
        self.login_link = login_link            # callable(next_path) -> single-use dashboard sign-in URL
        self.timezone = timezone
        self.lock = threading.RLock()
        self.next_link = ''
        self.reset()

    def reset(self):
        self.bot = None
        self.code = None
        self.state = 'idle'        # idle -> waiting -> confirm -> finishing -> done | error
        self.error = ''
        self.owner = None
        self.photo = self.pair_qr = ''
        self.thread = None

    # -- guards
    def allowed(self, token):
        rec = self.links.check(token)
        if not rec:
            return None, ('This setup link has expired or was already used. On the server, run:  sudo bash /opt/procurator/bin/install.sh --setup-link')
        if (not rec.get('done') and not rec.get('reconfigure') and self.state not in ('finishing', 'error')
                and core.owner_configured(self.box.owner_file)):
            return None, 'This assistant already has an owner. Send /panel to your bot for the dashboard.'
        return rec, ''

    # -- steps
    def status(self, rec=None):
        env = core.read_env(self.box.env)
        rec = rec or {}
        with self.lock:
            if rec.get('done'):
                if not self.next_link and self.login_link:
                    try:
                        self.next_link = self.login_link('/accounts')
                    except Exception:
                        self.next_link = ''
                return {'model': True, 'bot': rec['done'].get('bot', ''), 'state': 'done', 'error': '', 'owner': rec['done'].get('owner', ''),
                        'link': '', 'next': self.next_link, 'passkey': self.passkey_state(rec)}
            return {'model': bool(core.ANTHROPIC_KEY.fullmatch(env.get('ANTHROPIC_API_KEY', ''))),
                    'bot': ('@' + self.bot['username']) if self.bot else '',
                    'state': self.state, 'error': self.error,
                    'owner': (self.owner or {}).get('first_name', ''),
                    **self.pairing(),
                    # 0.59.2: who pressed Start, for "is this you?". Nothing is saved until the person at this page says yes.
                    'who': {'name': ' '.join(x for x in (self.owner.get('first_name'), self.owner.get('last_name')) if x)[:80],
                            'username': str(self.owner.get('username') or '')[:40], 'photo': self.photo} if (self.state == 'confirm' and self.owner) else None,
                    'next': ''}

    def pairing(self):
        """The link of step 3, its QR code (for a phone, when this page is open on a computer), and what to send by hand."""
        if not (self.bot and self.code and self.state == 'waiting'):
            return {'link': ''}
        link = core.pair_link(self.bot['username'], self.code)
        if not self.pair_qr:
            try:
                import qr
                self.pair_qr = qr.svg(link, 220, 'QR code that opens your bot in Telegram')
            except Exception:
                self.pair_qr = ''
        return {'link': link, 'pair_qr': self.pair_qr, 'send': '/start ' + self.code}

    # -- step 4 (0.57.0)
    def _pk(self):
        try:
            return self.passkeys() if callable(self.passkeys) else self.passkeys
        except Exception:
            return None

    def passkey_state(self, rec):
        """'enrolled' (a passkey is on file), 'ready' (this page may make a link), 'spent' (it made its last one) or 'off'."""
        pk = self._pk()
        if pk is None or not self.public:
            return 'off'
        if pk.enrolled():
            return 'enrolled'
        return 'ready' if int((rec or {}).get('passkey_links') or 0) < PASSKEY_LINKS else 'spent'

    def passkey_link(self, token):
        pk = self._pk()
        if pk is None or not self.public:
            raise core.SetupError('Passkeys are not available on this server.')
        if pk.enrolled():
            raise core.SetupError('A passkey is already on file. Sign in with it; to add another, use Settings › Sign-in and passkeys on the dashboard.')
        with self.lock:
            n = self.links.count_passkey_link(token)
        if n is None:
            raise core.SetupError('This setup page has made all the passkey links it can. On the server, run:  sudo procurator passkey-link')
        url = self.public + ROOT + '/passkey/enroll/' + pk.enroll_link()
        try:
            import qr
            code = qr.svg(url, 232, 'QR code of your one-time passkey link')
        except Exception:
            code = ''
        return {'url': url, 'qr': code, 'left': PASSKEY_LINKS - n}

    def save_model(self, key):
        key = core.verify_anthropic(key, opener=self.opener)      # friendly errors here; the applier checks again as root
        self.apply('save_model', {'key': key}, 60)
        return {'model': True}

    def save_bot(self, token):
        bot = core.verify_bot(token, opener=self.opener)
        with self.lock:
            if self.state in ('waiting', 'confirm', 'finishing'):
                raise core.SetupError('Pairing is already in progress. Finish it on your phone, or reload this page to start over.')
            self.bot, self.code, self.state, self.error = bot, None, 'idle', ''
        return {'bot': '@' + bot['username']}

    def start_pairing(self):
        with self.lock:
            if not self.bot:
                raise core.SetupError('Add your bot first (step 2).')
            if not core.ANTHROPIC_KEY.fullmatch(core.read_env(self.box.env).get('ANTHROPIC_API_KEY', '')):
                raise core.SetupError('Add your model key first (step 1).')
            if self.state in ('waiting', 'confirm', 'finishing'):
                return self.pairing()
            self.code, self.state, self.error, self.owner, self.photo, self.pair_qr = core.new_code(), 'waiting', '', None, '', ''
            self.thread = threading.Thread(target=self._pair, daemon=True)
            self.thread.start()
            return self.pairing()

    def _pair(self):
        bot, code = self.bot, self.code
        lang = self.speaks()
        try:
            try:
                owner = core.wait_for_start(bot['token'], code, opener=self.opener, lang=lang)
            except core.GatewayBusy:
                self.apply('stop_gateway', {}, 120)       # an earlier install is reading the bot; stop it and listen ourselves
                owner = core.wait_for_start(bot['token'], code, opener=self.opener, lang=lang)
            # 0.59.2 (Dec 22): a phone number somebody else had used before opened that person's Telegram account, and it became the
            # server's owner without a word. Now the page shows who pressed Start and asks; nothing is written before the yes.
            photo = core.owner_photo(bot['token'], owner['id'], opener=self.opener)
            with self.lock:
                self.owner, self.photo, self.state = owner, photo, 'confirm'
            core.say_hello(bot['token'], owner['id'], core.ASK_PAGE[lang], opener=self.opener)
        except core.SetupError as e:
            with self.lock:
                self.state, self.error = 'error', str(e)
        except Exception:
            with self.lock:
                self.state, self.error = 'error', 'Setup stopped unexpectedly. Reload the page and try step 3 again.'

    def speaks(self):
        """'es' or 'en': what the bot's own lines are written in while it pairs."""
        import i18n
        return 'es' if (self.lang or i18n.language()) == 'es' else 'en'

    def confirm(self, yes):
        """The answer to "is this you?". Yes finishes setup; no forgets that account, and step 3 starts again with a new link."""
        with self.lock:
            if self.state in ('finishing', 'done'):
                return {'state': self.state}
            if self.state != 'confirm' or not self.owner:
                raise core.SetupError('Nobody has pressed Start yet. Open the link in step 3 first.')
            if not yes:
                bot, who = self.bot, self.owner
                self.state, self.owner, self.photo, self.code, self.pair_qr = 'idle', None, '', None, ''
            else:
                self.state = 'finishing'
                self.thread = threading.Thread(target=self._finish, daemon=True)
                self.thread.start()
                return {'state': 'finishing'}
        core.say_hello(bot['token'], who['id'], core.NOT_CONNECTED[self.speaks()], opener=self.opener)
        return {'state': 'idle'}

    def _finish(self):
        bot, owner = self.bot, self.owner
        try:
            # The applier writes .env/owner.json, sets the allow-list, restarts the gateway, says hello, marks this link done and
            # then restarts the brokers (this process included); the page picks up "done" from the link record afterwards.
            self.apply('finish', {'bot_token': bot['token'], 'owner': owner, 'timezone': self.timezone, 'language': self.lang or self.box_language()}, 300)
            with self.lock:
                self.state = 'done'
        except core.SetupError as e:
            with self.lock:
                self.state, self.error = 'error', str(e)
        except Exception:
            with self.lock:
                self.state, self.error = 'error', 'Setup stopped unexpectedly. Reload the page and try step 3 again.'

    @staticmethod
    def box_language():
        """0.58.8: the language chosen while installing, for an owner who never touched the page's own choice ('' when none was)."""
        import i18n
        return i18n.language() if i18n.installer_language() else ''

    # -- HTTP glue (called from dashboard.py)
    def handle(self, method, token, sub, body, origin_ok):
        """0.58.8: the answer in the box's language: errors are written in English here and in setup_core, and translated once."""
        code, out = self.answer(method, token, sub, body, origin_ok)
        return code, spanish_error(out)

    def answer(self, method, token, sub, body, origin_ok):
        rec, why = self.allowed(token)
        if not rec:
            return 410, {'ok': False, 'error': why}
        if method == 'GET':
            if sub == 'status':
                return 200, {'ok': True, **self.status(rec)}
            return 404, {'ok': False, 'error': 'Not found.'}
        if not origin_ok:
            return 403, {'ok': False, 'error': 'Open the setup link directly and try again.'}
        if sub == 'lang':                       # 0.58.7: English or Español, before step 1 and at any time after
            import i18n
            code = i18n.normalize((body or {}).get('language'))
            if not code:
                return 400, {'ok': False, 'error': 'Language is en or es.'}
            with self.lock:
                self.lang = code
            try:
                if self.set_language:
                    self.set_language(code)
            except Exception:
                pass
            return 200, {'ok': True, 'language': code}
        if rec.get('done'):
            if sub == 'passkey':
                try:
                    return 200, {'ok': True, **self.passkey_link(token)}
                except core.SetupError as e:
                    return 400, {'ok': False, 'error': str(e)}
            return 409, {'ok': False, 'error': 'Setup is already complete.'}
        if sub == 'passkey':
            return 409, {'ok': False, 'error': 'Finish steps 1 to 3 first.'}
        try:
            if sub == 'model':
                return 200, {'ok': True, **self.save_model(body.get('key'))}
            if sub == 'bot':
                return 200, {'ok': True, **self.save_bot(body.get('token'))}
            if sub == 'pair':
                return 200, {'ok': True, **self.start_pairing()}
            if sub == 'confirm':
                if (body or {}).get('yes') not in (True, False):
                    return 400, {'ok': False, 'error': 'Answer yes or no.'}
                return 200, {'ok': True, **self.confirm(body['yes'])}
            if sub == 'restart':
                with self.lock:
                    if self.state == 'error':
                        self.state, self.error = 'idle', ''
                return 200, {'ok': True}
        except core.SetupError as e:
            return 400, {'ok': False, 'error': str(e)}
        return 404, {'ok': False, 'error': 'Not found.'}


def spanish_error(out):
    """The 'error' of an answer in the box's language. Commands, codes and addresses in it stay as they are (i18n.py)."""
    import i18n
    if isinstance(out, dict) and out.get('error') and i18n.language() != 'en':
        out = {**out, 'error': i18n.strip_keep(i18n.tr(str(out['error'])))}
    return out


def run_applier(state_dir, box, opener=None):
    """bin/setup-apply.py: apply the pending wizard request (as root), write the result, then restart the brokers if asked."""
    d = Path(state_dir) / 'setup'
    req_path = d / 'request.json'
    try:
        req = json.loads(req_path.read_text())
    except (OSError, ValueError):
        return None
    finally:
        try:
            req_path.unlink()                        # the request may hold a key: it never outlives this read
        except OSError:
            pass
    rid = str(req.get('id', ''))[:32]
    try:
        out = core.apply_request(req, box, opener=opener or core._urlopen)
        if req.get('action') == 'finish':
            SetupLinks(state_dir).complete(out.get('owner_first') or out.get('owner_name'), out.get('bot'))
    except core.SetupError as e:
        out = {'ok': False, 'error': str(e)}
    except Exception:
        out = {'ok': False, 'error': 'That step failed on the server. See: journalctl -u procurator-setup -n 30'}
    restart = out.pop('restart', False)
    tmp = d / '.result.tmp'
    tmp.write_text(json.dumps({'id': rid, **out}))
    os.chmod(tmp, 0o600)
    os.replace(tmp, d / 'result.json')
    if restart:
        time.sleep(2)                                # let the waiting wizard read the result before its broker restarts
        try:
            box.restart_brokers()
        except core.SetupError:
            pass
    return out


def esc(s):
    return html.escape(str(s), quote=True)


LANG_BAR = ('<div class="langbar" id="langbar"><a href="#" data-lang="en"__EN__>English</a><span aria-hidden="true"> · </span>'
            '<a href="#" data-lang="es"__ES__>Español</a></div>')
LANG_JS = ("document.querySelectorAll('#langbar a').forEach(function(a){a.onclick=function(e){e.preventDefault();"
           "fetch(BASE+'/lang',{method:'POST',headers:{'Content-Type':'application/json','X-Procurator-Setup':'1'},body:JSON.stringify({language:a.getAttribute('data-lang')}),credentials:'same-origin'})"
           ".then(function(){location.reload()}).catch(function(){location.reload()})}});")


def page(nonce, token, status, lang=None):
    """0.58.7: lang 'es' gives the page in Spanish (setup_wizard_es.py). None: the language the box has now (i18n.language()),
    which the page's own English / Español choice sets."""
    import i18n
    lang = lang or i18n.language()
    src = PAGE
    if lang == 'es':
        import setup_wizard_es
        src = setup_wizard_es.page_es(PAGE)[0]
    cur = ' aria-current="true" class="on"'
    src = (src.replace('<main>', '<main>' + LANG_BAR.replace('__EN__', cur if lang != 'es' else '').replace('__ES__', cur if lang == 'es' else ''), 1)
           .replace('a{color:var(--accent)}', 'a{color:var(--accent)}.langbar{font:500 13px var(--mono);margin:0 0 14px;text-align:right}.langbar a{text-decoration:none;color:var(--muted)}.langbar a.on{color:var(--fg);font-weight:700}', 1)
           .replace('paint(st);if(st.state', LANG_JS + 'paint(st);if(st.state', 1))
    boot = json.dumps(status).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    # 0.56.2: the brand's fonts, tokens, favicon and mark (brand.py), served by the box
    return (src.replace('__BRAND_HEAD__', B.head(ROOT)).replace('__BRAND_CSS__', B.css(ROOT)).replace('__MARK__', B.mark(ROOT, 36))
            .replace('__NONCE__', nonce).replace('__BASE__', esc(ROOT + '/setup/' + token)).replace('__STATUS__', boot))


def blocked_page(message):
    """Shown when the setup link cannot be used. It has no style element of its own beyond the brand's (the dashboard's send()
    gives the page a nonce for it)."""
    import i18n
    if i18n.language() == 'es':
        return B.plain_page(ROOT, 'Configurar PROCURATOR', '<h1>Configurar PROCURATOR</h1><p>%s</p>' % esc(i18n.strip_keep(i18n.tr(message))),
                            B.PLAIN_NONCE, 'Configuración').replace('<html lang="en">', '<html lang="es">', 1)
    return B.plain_page(ROOT, 'PROCURATOR setup', '<h1>PROCURATOR setup</h1><p>%s</p>' % esc(message), B.PLAIN_NONCE, 'Setup')


PAGE = r'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>Set up PROCURATOR</title>__BRAND_HEAD__
<style nonce="__NONCE__">
__BRAND_CSS__
*{box-sizing:border-box}[hidden]{display:none!important}body{margin:0;background-color:var(--bg);background-image:radial-gradient(var(--dots) 1px,transparent 1px);background-size:28px 28px;color:var(--fg);font:17px/1.55 var(--sans);-webkit-font-smoothing:antialiased}
header{background:var(--bar);color:var(--bar-fg);border-bottom:1px solid var(--bar-line)}header .w{max-width:1200px;margin:0 auto;padding:0 32px;min-height:72px;display:flex;align-items:center;gap:12px}
header b{font-weight:600;font-size:16px;letter-spacing:.1em}header span{font:500 11px/1 var(--mono);letter-spacing:.12em;text-transform:uppercase;color:#F1A429;margin-left:2px}header .mark{display:block}
main{max-width:680px;margin:0 auto;padding:36px 16px 72px}
.kicker{font:500 12px/1 var(--mono);letter-spacing:.12em;text-transform:uppercase;color:var(--signal);margin:6px 0 12px}
h1{font-size:clamp(34px,7vw,46px);line-height:1.06;letter-spacing:-.035em;font-weight:600;margin:0 0 10px}.lede{color:var(--muted);margin:0 0 24px}
.step{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:22px;margin:0 0 16px}
.step h2{font-size:19px;font-weight:600;letter-spacing:-.01em;margin:0 0 8px;display:flex;gap:12px;align-items:center}
.n{width:32px;height:32px;border-radius:50%;background:#1A1F2C;box-shadow:inset 0 0 0 1px #2B3245;color:#F1A429;display:inline-grid;place-items:center;font:500 14px var(--mono);flex:0 0 auto}
.done .n{background:var(--key);color:#0A0C12;box-shadow:none}.done .n::after{content:"✓";font-family:var(--sans);font-weight:700}.done .n span{display:none}
#pkqr svg{display:block;margin:10px 0;border-radius:8px;max-width:100%;height:auto}
.locked{opacity:.5}.done label,.done input,.done button{display:none}.done ol{display:none}
ol{margin:8px 0 12px;padding-left:22px;color:var(--muted)}ol li{margin:5px 0}ol b{color:var(--fg)}
code{font:.9em var(--mono);background:var(--chip);padding:1px 5px;border-radius:4px}
label{display:block;font:500 11px/1 var(--mono);letter-spacing:.1em;text-transform:uppercase;color:var(--label);margin:16px 0 8px}
input{width:100%;font:16px var(--mono);padding:12px 14px;border:1px solid var(--line2);border-radius:8px;background:var(--field);color:var(--fg)}input::placeholder{color:var(--label)}
input:focus-visible,button:focus-visible,a:focus-visible{outline:2px solid var(--focus);outline-offset:2px}
button,.btn{display:inline-flex;align-items:center;margin-top:14px;font:600 16px var(--sans);background:var(--btn-bg);color:var(--btn-fg);border:0;border-radius:10px;height:48px;padding:0 22px;cursor:pointer;text-decoration:none}
button:hover,.btn:hover{background:var(--btn-hover)}
button[disabled]{opacity:.5;cursor:wait}.btn.big{font-size:17px;height:54px;padding:0 26px;border-radius:10px}
.ok{color:var(--ok-fg);font-weight:600}.bad{color:var(--bad-fg);font-weight:600}.sub{color:var(--muted);font-size:15px}
.msg{margin-top:10px;min-height:1px;font-size:15px}
.who{display:flex;gap:14px;align-items:center;margin:14px 0 4px}.who img,.who .face{width:56px;height:56px;border-radius:50%;flex:0 0 auto;object-fit:cover}.who .face{background:var(--chip);display:grid;place-items:center;font:600 22px var(--sans)}.who b{display:block;font-size:18px}.btns{display:flex;flex-wrap:wrap;gap:12px}.btn2{background:transparent;color:var(--fg);box-shadow:inset 0 0 0 1px var(--line2)}.btn2:hover{background:var(--chip)}#pairqr svg{display:block;margin:12px 0;border-radius:8px;max-width:100%;height:auto}
.wait{display:flex;gap:10px;align-items:center;margin-top:14px;color:var(--muted)}
.dot{width:10px;height:10px;border-radius:50%;background:var(--key);animation:p 1.2s infinite}@keyframes p{50%{opacity:.25}}
@media (prefers-reduced-motion:reduce){.dot{animation:none}}
a{color:var(--accent)}.final{background:#0A0C12;color:#EDEFF3;border-color:#2B3245}.final h2{color:#FFFFFF}.final .sub{color:#9AA3B5}.final code{background:#1A1F2C;color:#EDEFF3}
</style></head><body>
<header><div class="w">__MARK__<b>PROCURATOR</b><span>setup</span></div></header>
<main>
<div class="kicker">First run</div>
<h1>Four steps and you're done.</h1>
<p class="lede">About ten minutes. Keep your phone nearby: step 3 happens in Telegram, and step 4 puts your passkey on it. Nothing you paste here is shown again or sent anywhere except to check it.</p>

<section class="step" id="s1"><h2><span class="n"><span>1</span></span>Your AI model key</h2>
<ol><li>Open <a href="https://console.anthropic.com/settings/keys" target="_blank" rel="noopener">console.anthropic.com › API keys</a> (make an account and add a payment method if it asks).</li>
<li>Press <b>Create key</b>, name it "PROCURATOR", and copy it. It starts with <code>sk-ant-</code>.</li></ol>
<label for="key">Anthropic API key</label><input id="key" type="password" autocomplete="off" spellcheck="false" placeholder="sk-ant-…">
<button id="b1">Check and save</button><div class="msg" id="m1"></div></section>

<section class="step locked" id="s2"><h2><span class="n"><span>2</span></span>Your Telegram bot</h2>
<ol><li>On your phone, install <b>Telegram</b> if you don't have it, then open <a href="https://t.me/BotFather" target="_blank" rel="noopener">@BotFather</a>.</li>
<li>Send <code>/newbot</code>. Give it any name (e.g. "My Assistant"), then a username that ends in <b>bot</b> (e.g. <code>alex_assistant_bot</code>).</li>
<li>BotFather replies with a token like <code>123456789:AA…</code>. Copy it (tap and hold), and paste it here. Using a computer? Telegram Desktop or web.telegram.org works too.</li></ol>
<label for="tok">Bot token</label><input id="tok" type="password" autocomplete="off" spellcheck="false" placeholder="123456789:AA…">
<button id="b2">Check bot</button><div class="msg" id="m2"></div></section>

<section class="step locked" id="s3"><h2><span class="n"><span>3</span></span>Connect your phone</h2>
<p class="sub">Do this <b>on your phone</b>, where you have Telegram. Your bot opens: press <b>Start</b>. Then this page asks if it is you. The person you confirm here becomes the only one the assistant listens to.</p>
<button id="b3">Get my link</button>
<div id="pairbox" hidden>
<div id="pairpc" hidden><p class="sub"><b>Scan this with your phone's camera</b>, then press Start in Telegram.</p><div id="pairqr"></div>
<p class="sub">Is Telegram installed on this computer? <a href="#" id="plink2" target="_blank" rel="noopener">Open my bot here</a>. If nothing happens, it is not installed: use your phone.</p></div>
<a class="btn big" id="plink" href="#" target="_blank" rel="noopener">Open my bot in Telegram</a>
<p class="sub">If the link does not open: in Telegram, search for <b id="pbot"></b> and send it exactly this: <code id="ptext"></code></p>
<div class="wait" id="pwait"><span class="dot"></span><span id="pstate">Waiting for you to press Start…</span></div></div>
<div id="whobox" hidden><p class="sub"><b>Is this you?</b> This Telegram account pressed Start:</p>
<div class="who"><img id="wpic" alt="" hidden><span class="face" id="wface" aria-hidden="true"></span><div><b id="wname"></b><span class="sub" id="wuser"></span></div></div>
<p class="sub">If the name or the picture is someone else's, press No. A new phone number that another person used before can open that person's Telegram account.</p>
<div class="btns"><button id="byes">Yes, this is me</button><button id="bno" class="btn2">No, this is not me</button></div></div>
<div class="wait" id="fwait" hidden><span class="dot"></span><span id="fstate"></span></div>
<div class="msg" id="m3"></div></section>

<section class="step" id="s5" hidden><h2><span class="n"><span>4</span></span>Your passkey</h2>
<p id="onemore" hidden><b>One step left.</b> Your assistant already answers in Telegram, but without a passkey you cannot sign in to your dashboard from a new device or approve anything from your vault.</p>
<p class="sub" id="pkwhy">A passkey (Face ID, a fingerprint or your screen lock) signs you in to your dashboard and approves the sign-ins your assistant makes from your vault. <b>Create it on the phone you will sign in with.</b> A passkey lives on the device, and in the password manager, where it was made: one made on a computer is not offered on your phone.</p>
<button id="b4">Make my passkey link</button>
<div id="pkbox" hidden><a class="btn big" id="pklink" href="#" target="_blank" rel="noopener">Create my passkey on this device</a>
<p class="sub" id="pkscan">On a computer? Scan this with your phone's camera instead, and create the passkey on the phone.</p>
<div id="pkqr"></div>
<p class="sub">The link works once, for 10 minutes. Open it in Chrome or Safari, not inside Telegram. <a href="#" id="pkagain">Make a new link</a></p></div>
<p class="sub" id="pkdone" hidden><b class="ok">Your passkey is on file.</b> You were shown recovery codes with it: keep them somewhere only you can open.</p>
<p class="sub" id="pklater" hidden>No phone with you? <a href="#" id="pkskip">Finish without a passkey</a>. You can make it later: on the server, <code>sudo procurator passkey-link</code> gives you a new link.</p>
<div class="msg" id="m4"></div></section>

<section class="step final" id="s4" hidden><h2><span class="n"><span>✓</span></span>You're set up</h2>
<p class="sub" id="donetext">Your assistant just messaged you on Telegram.</p>
<p class="sub" id="nopk" hidden><b>You still have no passkey.</b> Your dashboard and your vault need it. When you are ready, run this on the server: <code>sudo procurator passkey-link</code></p>
<p class="sub">Say hi to it there: it asks a few quick questions — what to call you, he/she/they, and what you want help with.</p>
<a class="btn big" id="dash" href="#">Next: connect your Apple and Google accounts</a>
<p class="sub">That opens your dashboard. Later, send <code>/panel</code> to your bot whenever you want it again.</p></section>
</main>
<script type="application/json" id="boot">__STATUS__</script>
<script nonce="__NONCE__">
(function(){
var BASE="__BASE__", st=JSON.parse(document.getElementById('boot').textContent);
function $(i){return document.getElementById(i)}
var onPhone=/iPhone|iPad|iPod|Android/.test(navigator.userAgent)||(/Macintosh/.test(navigator.userAgent)&&navigator.maxTouchPoints>1);
function msg(id,t,ok){var m=$(id);m.textContent=t||'';m.className='msg '+(ok?'ok':'bad')}
function post(sub,body,btn,mid){btn.disabled=true;msg(mid,'Checking…',true);
 return fetch(BASE+'/'+sub,{method:'POST',headers:{'Content-Type':'application/json','X-Procurator-Setup':'1'},body:JSON.stringify(body||{}),credentials:'same-origin'})
 .then(function(r){return r.json()}).then(function(j){btn.disabled=false;if(!j.ok){msg(mid,j.error||'That did not work.',false);throw 0}return j})
 .catch(function(e){btn.disabled=false;if(e!==0)msg(mid,'The server did not answer. Check your connection and try again.',false);throw e})}
function paint(s){
 if(s.model){$('s1').classList.add('done');$('s2').classList.remove('locked');msg('m1','Saved and working.',true)}
 if(s.bot){$('s2').classList.add('done');$('s3').classList.remove('locked');msg('m2','Found your bot: '+s.bot,true)}
 if(s.link){$('pairbox').hidden=false;$('plink').href=s.link;$('plink2').href=s.link;$('pbot').textContent=s.bot||'';$('ptext').textContent=s.send||'';$('b3').hidden=true;
  if(!onPhone&&s.pair_qr){$('pairpc').hidden=false;$('plink').hidden=true;if(qrOf!==s.link){qrOf=s.link;$('pairqr').innerHTML=s.pair_qr}}}
 $('whobox').hidden=s.state!=='confirm';
 if(s.state==='confirm'&&s.who){$('pairbox').hidden=true;$('b3').hidden=true;msg('m3','',true);
  $('wname').textContent=s.who.name||'(no name)';$('wuser').textContent=s.who.username?'@'+s.who.username:'(no username)';
  var pic=/^data:image\/(jpeg|png);base64,/.test(s.who.photo||'');$('wpic').hidden=!pic;$('wface').hidden=pic;if(pic&&$('wpic').src!==s.who.photo)$('wpic').src=s.who.photo;$('wface').textContent=(s.who.name||'?').charAt(0)}
 $('fwait').hidden=s.state!=='finishing';
 if(s.state==='finishing'){$('pairbox').hidden=true;$('b3').hidden=true;$('fstate').textContent='Paired'+(s.owner?' with '+s.owner:'')+'. Finishing — restarting your assistant (about a minute)…'}
 if(s.state==='error'){msg('m3',s.error,false);$('b3').hidden=false;$('b3').textContent='Try again';$('pairbox').hidden=true}
 if(s.state==='done'){$('s3').classList.add('done');$('pairbox').hidden=true;
  if(s.next){$('dash').href=s.next}else{$('dash').hidden=true;$('donetext').textContent='Your assistant just messaged you on Telegram. Send /panel there for your dashboard.'}
  if(s.owner)$('donetext').textContent='Welcome, '+s.owner+'. Your assistant just messaged you on Telegram.';
  paintPasskey(s.passkey)}
}
// 0.59.2: "You're set up" waits for the passkey (Dec 22: it was shown while step 4 was still open, and the step was missed).
function finished(without){$('onemore').hidden=true;$('s4').hidden=false;$('nopk').hidden=!without}
// Step 4 (0.57.0): the passkey. 'ready' shows the button; a made link shows the button to use it here and its QR code for the phone;
// the page then watches for the passkey to arrive (it is created in another tab, or on the phone).
var pkTimer=null,pkShown=false,pkSkipped=false,qrOf='';
function paintPasskey(p){
 if(!p||p==='off'){finished(false);return}
 $('s5').hidden=false;
 if(p==='enrolled'){finished(false);$('s5').classList.add('done');$('pkbox').hidden=true;$('pkdone').hidden=false;$('pklater').hidden=true;msg('m4','',true);clearTimeout(pkTimer);return}
 $('pklater').hidden=pkSkipped;if(!pkSkipped)$('onemore').hidden=false;
 if(p==='spent'&&!pkShown){$('b4').hidden=true;msg('m4','This page has made all the passkey links it can. On the server, run: sudo procurator passkey-link',false)}
}
function pkWatch(){clearTimeout(pkTimer);pkTimer=setTimeout(function(){fetch(BASE+'/status',{credentials:'same-origin'}).then(function(r){return r.json()}).then(function(j){if(j.ok){paintPasskey(j.passkey);if(j.passkey!=='enrolled')pkWatch()}}).catch(pkWatch)},4000)}
function makePasskey(){post('passkey',{},$('b4'),'m4').then(function(j){pkShown=true;msg('m4','',true);$('b4').hidden=true;$('pkbox').hidden=false;$('pklink').href=j.url;
  $('pkqr').innerHTML=j.qr||'';if(onPhone){$('pkqr').hidden=true;$('pkscan').hidden=true}
  if(j.left<1)$('pkagain').hidden=true;pkWatch()}).catch(function(){})}
$('b4').onclick=makePasskey;$('pkskip').onclick=function(e){e.preventDefault();pkSkipped=true;$('pklater').hidden=true;finished(true)};
$('pkagain').onclick=function(e){e.preventDefault();makePasskey()};
var timer=null;function poll(){fetch(BASE+'/status',{credentials:'same-origin'}).then(function(r){return r.json()}).then(function(j){if(j.ok){paint(j);if(j.state==='waiting'||j.state==='confirm'||j.state==='finishing'){timer=setTimeout(poll,2000)}}else{msg('m3',j.error,false)}}).catch(function(){timer=setTimeout(poll,4000)})}
$('b1').onclick=function(){post('model',{key:$('key').value.trim()},$('b1'),'m1').then(function(){$('key').value='';paint({model:true})}).catch(function(){})};
$('b2').onclick=function(){post('bot',{token:$('tok').value.trim()},$('b2'),'m2').then(function(j){$('tok').value='';paint({model:true,bot:j.bot})}).catch(function(){})};
$('b3').onclick=function(){post('restart',{},$('b3'),'m3').then(function(){return post('pair',{},$('b3'),'m3')}).then(function(){msg('m3','',true);clearTimeout(timer);poll()}).catch(function(){})};
function answer(yes,b){post('confirm',{yes:yes},b,'m3').then(function(){msg('m3','',true);$('whobox').hidden=true;
  if(!yes){$('b3').hidden=false;$('b3').textContent='Get a new link';msg('m3','Nothing was connected. Open the new link with your own Telegram account.',true);return}clearTimeout(timer);poll()}).catch(function(){})}
$('byes').onclick=function(){answer(true,$('byes'))};$('bno').onclick=function(){clearTimeout(timer);answer(false,$('bno'))};
paint(st);if(st.state==='waiting'||st.state==='confirm'||st.state==='finishing')poll();
})();
</script>
</body></html>'''


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description='PROCURATOR setup link')
    sub = ap.add_subparsers(dest='cmd', required=True)
    m = sub.add_parser('mint', help='mint a one-time setup link and print it')
    m.add_argument('--base', required=True, help='https://your.domain')
    m.add_argument('--hours', type=int, default=24)
    m.add_argument('--reconfigure', action='store_true', help='allow the wizard even though an owner is already set')
    m.add_argument('--state-dir', default=os.environ.get('PROCURATOR_WEB_STATE', '/var/lib/procurator-web'))
    ap_apply = sub.add_parser('apply', help='apply the pending wizard request (root; run by the setup service)')
    ap_apply.add_argument('--state-dir', default=os.environ.get('PROCURATOR_WEB_STATE', '/var/lib/procurator-web'))
    c = sub.add_parser('claim-register', help='0.57.4: register the start page\'s claim hash (cloud-init route)')
    c.add_argument('--hash', required=True)
    c.add_argument('--state-dir', default=os.environ.get('PROCURATOR_WEB_STATE', '/var/lib/procurator-web'))
    a = ap.parse_args(argv)
    if a.cmd == 'claim-register':
        Claims(a.state_dir).register(a.hash.strip().lower())
        print('claim registered: open the start page and press "Open my setup" (valid %d hours, once)' % CLAIM_HOURS)
        return 0
    if a.cmd == 'apply':
        out = run_applier(a.state_dir, core.Box())
        print('setup: %s' % ('nothing to do' if out is None else ('ok' if out.get('ok') else 'failed: ' + out.get('error', ''))))
        return 0
    if not re.fullmatch(r'https://[a-z0-9.-]+(:\d+)?', a.base.rstrip('/')):
        raise SystemExit('--base must be https://your.domain')
    print(SetupLinks(a.state_dir).mint(a.base, a.hours, a.reconfigure))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
