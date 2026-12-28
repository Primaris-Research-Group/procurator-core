"""Owner-connected saved logins for ordinary websites (one isolated Browserbase context per site).

The owner signs in privately through a live-view link; the bot never sees or stores
passwords or codes. Later browsers for that site start already signed in. Actions are
still governed by task grants and reviews; account-changing actions always need review.
"""
import hashlib
import os
import re
import secrets
import time
import urllib.parse

import icloud_web
import signin_words as W

NAME = re.compile(r'[a-z0-9][a-z0-9-]{1,29}')
LOGIN_PATH = re.compile(r'/(?:auth|login|log-in|signin|sign-in|sso|oauth|identity|account/login)(?:/|$|\?)', re.I)


# Well-known sign-in starting points, so the owner can send just "/siteconnect leaveco".
# The owner signs in from there inside the private browser (e.g. taps "Log in").
PRESETS = {'leaveco': 'https://www.leaveco.example/', 'hotels': 'https://www.hotels.com/', 'amazon': 'https://www.amazon.com/',
           'target': 'https://www.target.com/', 'expedia': 'https://www.expedia.com/', 'publix': 'https://www.publix.com/',
           'cvs': 'https://www.cvs.com/', 'walgreens': 'https://www.walgreens.com/'}
_SECOND_LEVEL = {'co', 'com', 'net', 'org', 'gov', 'edu', 'ac', 'gob', 'mil'}


# 0.52.0 (#94, Nov 26, Georgia Medical Board): the task card said "Website: georgia.gov (all its pages)", which is every agency of
# the state's government. A US state's .gov domain is shared by its agencies, so the website is the agency under it
# (gateway.medicalboard.georgia.gov -> medicalboard.georgia.gov; dph.georgia.gov stays dph.georgia.gov).
_US_STATES = ('alabama alaska arizona arkansas california colorado connecticut delaware florida georgia hawaii idaho illinois indiana iowa kansas kentucky louisiana maine '
              'maryland massachusetts michigan minnesota mississippi missouri montana nebraska nevada newhampshire newjersey newmexico newyork northcarolina northdakota ohio oklahoma '
              'oregon pennsylvania rhodeisland southcarolina southdakota tennessee texas utah vermont virginia washington westvirginia wisconsin wyoming '
              'al ak az ar ca co ct de fl ga hi id il in ia ks ky la me md ma mi mn ms mo mt ne nv nh nj nm ny nc nd oh ok or pa ri sc sd tn tx ut vt wa wv wi wy dc pr mass wyo').split()   # not 'va': va.gov is Veterans Affairs, one website
_STATE_GOV = {x + '.gov' for x in _US_STATES}


def site_domain(origin):
    """Registrable domain of an origin: https://services.leaveco.example -> leaveco.example (bbc.co.uk kept whole)."""
    host = (urllib.parse.urlsplit(origin or '').hostname or '').lower()
    labels = host.split('.')
    if len(labels) >= 3 and '.'.join(labels[-2:]) in _STATE_GOV:
        return '.'.join(labels[-3:])
    if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in _SECOND_LEVEL:
        return '.'.join(labels[-3:])
    return '.'.join(labels[-2:])


# Hosting platforms where each subdomain belongs to a different owner: browsing stays on the exact origin.
_MULTI_TENANT = {'github.io', 'herokuapp.com', 'vercel.app', 'netlify.app', 'myshopify.com', 'wixsite.com', 'squarespace.com',
                 'blogspot.com', 'wordpress.com', 'pages.dev', 'web.app', 'firebaseapp.com', 'azurewebsites.net', 'cloudfront.net',
                 'appspot.com', 'webflow.io', 'glitch.me', 'onrender.com', 'fly.dev', 'workers.dev', 'amazonaws.com', 'googleusercontent.com'}


def browse_domain(origin):
    """The website a browser task may move around in: the registrable domain (tables.toasttab.com ->
    toasttab.com), except on shared hosting platforms. Nov 4: Mabella's Toast Tables booking moved from
    tables.toasttab.com to another toasttab.com host after the security check and the bot was locked out."""
    d = site_domain(origin)
    if not d or '.' not in d or d in _MULTI_TENANT or urllib.parse.urlsplit(origin or '').scheme != 'https':
        return None
    return d


# 0.54.2 (Dec 1, Outlook on the PC: the page went to Microsoft's sign-in site and could no longer be read, pressed or pictured).
# While the owner's relaxed mode is on (broker.relaxed sets RELAXED[0]), the big sign-in services count as part of every browser's
# website: a site sends its visitors there to sign in and they come back.
RELAXED = [False]
SIGNIN_HOSTS = re.compile(r'(?:^|\.)(?:login\.microsoftonline\.com|login\.microsoft\.com|login\.live\.com|account\.live\.com|login\.windows\.net|'
                          r'account\.microsoft\.com|mysignins\.microsoft\.com|okta\.com|oktapreview\.com|okta-emea\.com|auth0\.com|onelogin\.com|'
                          r'pingidentity\.com|pingone\.com|duosecurity\.com|duo\.com|accounts\.google\.com|appleid\.apple\.com|idmsa\.apple\.com)$', re.I)


def in_scope(session, origin, strict=False):
    """Same origin, or (signed-in sessions only) any HTTPS host of the saved login's domain.
    Portals move between subdomains after sign-in (www → services → leave.leaveco.example)."""
    if not isinstance(origin, str):
        return False
    if origin == session.get('origin'):
        return True
    # 0.54.3 (Dec 1, owner: "make the browser web address agnostic"): with the open browser on (the default), every http(s)
    # page counts as part of the browser's website: a redirect to Microsoft's sign-in, a link to another shop, a new tab.
    # strict=True keeps the old rule where it decides something else (which saved login a website belongs to).
    if RELAXED[0] and not strict:
        q = urllib.parse.urlsplit(origin)
        if q.scheme in ('https', 'http') and q.hostname:
            return True
    domain = session.get('site_domain')
    if not domain:
        return False
    p = urllib.parse.urlsplit(origin)
    host = (p.hostname or '').lower()
    return p.scheme == 'https' and p.port in (None, 443) and bool(host) and (host == domain or host.endswith('.' + domain))


def site_name(value):
    if not isinstance(value, str) or not NAME.fullmatch(value):
        raise ValueError('Use a short site name: 2–30 lowercase letters, digits or hyphens (e.g. leaveco).')
    return value


def looks_signed_out(snapshot):
    """A visible password field or a login/sign-in URL means the saved login has expired."""
    path = urllib.parse.urlsplit(snapshot.get('url', '')).path
    if LOGIN_PATH.search(path + '/'):
        return True
    if icloud_web.signed_out(snapshot):   # 0.59.16: icloud.com shows one "Sign In" button and no password field
        return True
    return any(c.get('type') == 'password' for c in snapshot.get('controls', []))


class SiteLogins:
    def __init__(self, broker):
        self.b = broker
        with broker.db() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS site_logins(name TEXT PRIMARY KEY,start_url TEXT,origin TEXT,context_id TEXT,status TEXT,updated REAL,session_id TEXT,sequence INTEGER);
            CREATE TABLE IF NOT EXISTS site_sessions(session_id TEXT PRIMARY KEY,name TEXT);
            CREATE TABLE IF NOT EXISTS owner_pages(page_hash TEXT PRIMARY KEY,session_id TEXT,site TEXT,expires REAL,used INTEGER DEFAULT 0,created REAL);''')
            cols = [r['name'] for r in db.execute('PRAGMA table_info(site_logins)')]
            if 'signin_hash' not in cols:
                db.execute('ALTER TABLE site_logins ADD COLUMN signin_hash TEXT')
                db.execute('ALTER TABLE site_logins ADD COLUMN signin_expires REAL')
        self._key_counts = {}
        self._sent_at = {}
        self._shot_at = {}
        self._state_at = {}
        self._events = []      # finished owner sign-ins, taken once by the gateway plugin to wake the assistant

    def row(self, name):
        with self.b.db() as db:
            r = db.execute('SELECT * FROM site_logins WHERE name=?', (site_name(name),)).fetchone()
        return dict(r) if r else None

    def home_login_for(self, origin):
        """0.20.3: the saved login for this website that the owner signed in at the PC, while the PC is online (else None)."""
        lanes = getattr(self.b, 'lanes', None)
        if not lanes or not origin or origin == 'practice':
            return None
        domain = site_domain(origin)
        with self.b.db() as db:
            rows = db.execute('SELECT name,origin FROM site_logins').fetchall()
        for r in rows:
            if site_domain(r['origin']) == domain and lanes.ready_online(r['name'], r['origin']):
                return r['name']
        return None

    def drop_cloud_signin(self, r):
        """0.20.3 (Nov 6 hotels.com): a cloud sign-in link was sent for a site the owner then used on their PC. The PC wins: the link
        stops working and the login no longer counts as "owner signing in", which had blocked the PC browser's snapshots."""
        if not r or r['status'] != 'awaiting_owner_sign_in':
            return False
        status = 'home_only' if not r['context_id'] else 'reauthentication_required'
        with self.b.db() as db:
            db.execute('UPDATE site_logins SET status=?,signin_hash=NULL,signin_expires=NULL,updated=? WHERE name=?', (status, time.time(), r['name']))
        return True

    @staticmethod
    def home_session(s):
        """A browser running on the owner's PC (no web live view, so no private sign-in or takeover page)."""
        return str((s or {}).get('provider_id') or '').startswith('home:')

    def open_session(self, r):
        """The browser this saved login is attached to, if it is still open (else None)."""
        if not r or not r.get('session_id'):
            return None
        try:
            s = self.b.session(r['session_id'])
        except Exception:
            return None
        if s.get('status') != 'open' or s.get('site_login') != r['name']:
            return None
        if (s.get('created') or 0) + (s.get('timeout_seconds') or 0) < time.time() + 60:
            return None
        return s

    def home_ready_on(self, r):
        """0.37.2 (Nov 15, Hospitalco): the owner signed this login in on a home machine (/homeready) that is online now."""
        lanes = getattr(self.b, 'lanes', None)
        try:
            if not lanes or not lanes.ready_online(r['name'], r['origin']):
                return None
            m = lanes.pick_machine(r['name'], lanes.pinned(r['origin']))
            return m if m and lanes.site_ready(m, r['name']) else None
        except Exception:
            return None

    def public(self, r):
        out = {'site': r['name'], 'start_url': r['start_url'], 'origin': r['origin'], 'status': r['status'],
               'updated': r['updated'], 'signed_in_browsing': r['status'] in ('owner_connected', 'home_only')}
        # 0.37.2 (Nov 15, Hospitalco): the owner was sent a cloud sign-in link, then signed in on the PC and sent /homeready.
        # The cloud login was then listed as "reauthentication_required", and the assistant told the owner three times that
        # the site was still waiting for sign-in. A sign-in on an online home machine is what counts.
        home = self.home_ready_on(r) if r['status'] != 'home_only' else None
        if home:
            noun = self.b.lanes.noun(home)
            return {**out, 'status': 'signed_in_at_home', 'signed_in_browsing': True, 'where': 'their ' + noun,
                    'note': 'Signed in on their %s (the owner sent /homeready). Open it now with web_browser_open site_login=%s browser=%s; '
                            'do not ask the owner to sign in again.' % (noun, r['name'], __import__('lanes').machine_word(home['name']))}
        if r['status'] == 'home_only':
            out['where'] = 'home PC only'
            out['note'] = 'Signed in on their PC (/homesignin). Open with web_browser_open site_login=' + r['name'] + '; it runs on the PC. If the PC shows a sign-in page, call web_send_signin_link: the owner is asked to sign in at the PC.'
            return out
        s = self.open_session(r) if r['status'] == 'owner_connected' else None
        if s:
            # Nov 5 Leaveco: a login made in one cloud browser did not carry over to the next one, so the browser the owner
            # signed in to stays open and the assistant continues in it.
            out['open_browser'] = s['id']
            out['open_browser_note'] = 'The owner signed in to this open browser. Continue there (web_browser_snapshot id ' + s['id'] + '); do not open a new one.'
        return out

    def context(self, name):
        r = self.row(name)
        if r and r['status'] == 'home_only':
            return r      # signed in on their PC only (/homesignin NAME URL); no cloud context
        if not r or not r['context_id']:
            raise ValueError('There is no saved login called "' + name + '" yet. Ask the assistant for a ' + name + ' sign-in link '
                             '(assistant: call web_send_signin_link with site ' + name + ').')
        return r

    def mark(self, name, status):
        with self.b.db() as db:
            db.execute('UPDATE site_logins SET status=?,updated=? WHERE name=?', (status, time.time(), name))
        if status == 'owner_connected' and hasattr(self.b, 'outlook_boxes'):
            self.b.outlook_boxes.forget(name)   # 0.59.2: signed in again, perhaps to another account
        if status == 'owner_connected' and hasattr(self.b, 'log'):
            self.b.log({'key': 'signin-%s-%d' % (''.join(c for c in name if c.isalnum() or c in '-_.')[:40], int(time.time() // 60)), 'kind': 'signin', 'status': 'completed',
                        'title': 'You signed in to ' + name + '; saved login ready for signed-in browsing',
                        'details': 'You signed in privately on your sign-in page; the assistant never saw or typed the password or codes.'})

    def takeover_page(self, session_id):
        """Nov 6 (Leaveco, again): takeover links used to be the raw Browserbase live view, which has no iPhone keyboard and no
        password manager. Every takeover now gets the private phone page (picture view, typing boxes, password-manager
        sign-in, code box; live view on a computer) bound to that one browser. Owner-only; the link never reaches the bot."""
        s = self.b.session(session_id)
        if s.get('status') != 'open' or not s.get('provider_id'):
            raise ValueError('Browser session is not open.')
        if str(s['provider_id']).startswith('home:'):
            where = 'Mac' if str(s.get('provider_id') or '').startswith('home:mac:') else 'PC'   # 0.35.0
            raise ValueError('This browser runs on the %s at home; take over there (or by remote desktop).' % where)
        now = time.time()
        expires = min(now + 45 * 60, (s.get('created') or now) + (s.get('timeout_seconds') or 900) - 30)
        if expires < now + 60:
            raise ValueError('This browser closes in less than a minute; ask the assistant to open a fresh one.')
        site = browse_domain(s.get('url') or '') or 'the website'
        token = secrets.token_urlsafe(32)
        with self.b.db() as db:
            db.execute('UPDATE owner_pages SET used=1 WHERE session_id=? AND used=0', (s['id'],))   # only the newest link works
            db.execute('DELETE FROM owner_pages WHERE expires<?', (now - 86400,))
            db.execute('INSERT INTO owner_pages(page_hash,session_id,site,expires,used,created) VALUES(?,?,?,?,0,?)',
                       (hashlib.sha256(token.encode()).hexdigest(), s['id'], site[:80], expires, now))
        return {'id': s['id'], 'site': site, 'page_url': self.signin_base() + token, 'minutes': max(1, int((expires - now) // 60))}

    def signin(self, token):
        """The pending sign-in (or takeover page) a phone-page token belongs to, or an error."""
        if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{40,64}', token):
            raise ValueError('This sign-in link is not valid.')
        digest = hashlib.sha256(token.encode()).hexdigest()
        with self.b.db() as db:
            r = db.execute('SELECT * FROM site_logins WHERE signin_hash=?', (digest,)).fetchone()
            page = None if r else db.execute('SELECT * FROM owner_pages WHERE page_hash=?', (digest,)).fetchone()
        if page:
            if page['used'] or page['expires'] < time.time():
                raise ValueError('This link has expired or was already used. Ask the assistant for a new takeover link.')
            s = self.b.session(page['session_id'])
            if s.get('status') != 'open':
                raise ValueError('That browser has closed. Ask the assistant for a new takeover link.')
            return {'name': page['site'], 'signin_hash': digest, 'kind': 'takeover'}, s
        if not r or r['status'] != 'awaiting_owner_sign_in' or not r['session_id'] or (r['signin_expires'] or 0) < time.time():
            raise ValueError('This sign-in link has expired or was already used. Send /siteconnect NAME in Telegram for a new one.')
        s = self.b.session(r['session_id'])
        if s.get('status') != 'open':
            raise ValueError('The private browser for this sign-in has closed. Send /siteconnect ' + r['name'] + ' for a new one.')
        return {**dict(r), 'kind': 'signin'}, s

    # 0.34.4 sign-in card: the page state in plain words, for the owner's sign-in page only.
    STEP_WORDS = {
        'username': 'The site is asking for your user ID or email.',
        'password': 'The site is asking for your password.',
        'code': 'The site is asking for a verification code. Check your texts, email or authenticator app.',
        'approve': 'The site is waiting for you to approve this sign-in on your phone or in your email. I keep checking.',
        'choose': 'The site wants you to choose how to sign in.',
        'signed_in': 'It looks like you are signed in.',
        'unknown': 'I don’t see a sign-in box on the page. If you are signed in, tap the button below. Otherwise open “Show the page”.',
    }

    def home_pc(self):
        try:
            return self.b.home_summary().get('registered') is True
        except Exception:
            return False

    def signin_card(self, r, state):
        """What the owner's sign-in page shows: one headline, short notices, the page's own sign-in buttons. Never sent to the bot."""
        st = state if isinstance(state, dict) else {}
        clean = lambda v, n: re.sub(r'[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]', ' ', str(v or ''))[:n].strip()
        step = st.get('step') if st.get('step') in self.STEP_WORDS else 'unknown'
        takeover = r.get('kind') == 'takeover'
        name, host, provider = r['name'], clean(st.get('host'), 120), clean(st.get('provider'), 20)
        options = [clean(o, 60) for o in (st.get('options') or []) if isinstance(o, str)][:8]
        if step in ('username', 'password', 'code'):
            # The form's own button is pressed for the owner; listing it again next to "Continue" only confuses.
            options = [o for o in options if not re.fullmatch(r'(?i)continue|next|verify|submit|log ?in|sign ?in', W.es(o))]
        blocked = bool(st.get('passkey') or st.get('refused'))
        headline = self.STEP_WORDS[step]
        if step == 'unknown' and st.get('passkey'):
            headline = 'The site is asking for a passkey.'
        elif step == 'unknown' and st.get('refused'):
            headline = 'The site would not sign in from this browser.'
        if step == 'signed_in':
            headline += ' Tap “' + ('I’m done' if takeover else 'I’m signed in') + '” to ' + ('hand the browser back.' if takeover else 'save it.')
        if step == 'unknown' and takeover and not blocked:
            headline = 'Open “Show the page” to see the browser, then tap “I’m done”.'
        notices, pc = [], self.home_pc() and not takeover
        # A passkey or a refusal cannot be fixed from any view of this cloud browser: only a browser on the owner's own computer.
        elsewhere = ('sign in on your PC instead (the line below opens the window there)' if pc
                     else 'this site can only be signed in from a browser on your own computer (the home browser on a PC, which is not set up here)')
        entering = step in ('username', 'password', 'code')
        if provider and entering:
            notices.append('This step is on ' + provider + '’s own sign-in page, so enter your ' + provider + ' details. ' + provider +
                           ' sometimes refuses cloud browsers; if it does, I will say so here.')
        if st.get('refused'):
            notices.append('The site refused to sign in from this cloud browser. To get past that, ' + elsewhere + '.')
        if st.get('passkey'):
            notices.append('A passkey on your phone cannot be used by a cloud browser. Pick another way below if one is listed '
                           '(password or code); otherwise ' + elsewhere + '.')
        if st.get('challenge'):
            notices.append('The page shows a human check (CAPTCHA). Open “Show the page” and complete it there. On a computer this same link gives you the full browser.')
        card = {'step': step, 'host': host, 'headline': headline, 'notices': notices, 'options': options,
                'site_error': clean(st.get('error'), 160), 'kind': 'takeover' if takeover else 'signin',
                'form': step in ('username', 'password') or (step == 'unknown' and not takeover and not blocked),
                'finish': step in ('signed_in', 'unknown') and not blocked}
        if pc and blocked:
            card['command'] = '/homesignin ' + name
        return card

    def signin_call(self, action, args):
        r, s = self.signin(args.get('token'))
        # A phone asks for the page at phone width (0.34.4): the picture then fills the screen instead of a shrunken desktop page.
        view = {'viewport': 'mobile'} if args.get('narrow') is True else {}
        if action == 'site_signin_page':
            link = self.b.call('takeover', {'id': s['id']}, privileged=True)
            return {'site': r['name'], 'live_view_url': link['live_view_url'], 'kind': r['kind']}
        if action == 'site_signin_state':
            # What the page asks for now. At most one check every second or so; never returned to the bot.
            last = self._state_at.get(r['signin_hash'], 0)
            if time.time() - last < 1.0:
                raise ValueError('Too fast.')
            self._state_at[r['signin_hash']] = time.time()
            out = self.b.provider.run(s, 'owner_state', **view)
            if not out.get('ok'):
                raise ValueError('The page could not be checked. Try again.')
            return {'ok': True, 'card': self.signin_card(r, out.get('state'))}
        if action == 'site_signin_choose':
            label = args.get('label')
            if not isinstance(label, str) or not 1 <= len(label) <= 60 or re.search(r'[\x00-\x1f\x7f]', label):
                raise ValueError('Choose one of the buttons shown.')
            count = self._key_counts.get(r['signin_hash'], 0) + 1
            self._key_counts[r['signin_hash']] = count
            if count > 200:
                raise ValueError('Too many entries for one sign-in. Ask the assistant for a new link.')
            out = self.b.provider.run(s, 'owner_choose', label=label, with_state=True, **view)
            card = self.signin_card(r, out.get('state'))
            if not out.get('ok'):
                return {'ok': False, 'error': 'That button is no longer on the page. Pick from the choices shown now.', 'card': card}
            return {'ok': True, 'message': 'Pressed “' + label + '”.', 'card': card}
        if action == 'site_signin_shot':
            # Picture of the private browser for their phone (the embedded live view blocks the iPhone keyboard).
            # Only ever returned to the sign-in page, never to the bot.
            last = self._shot_at.get(r['signin_hash'], 0)
            if time.time() - last < 0.8:
                raise ValueError('Too fast.')
            self._shot_at[r['signin_hash']] = time.time()
            out = self.b.provider.run(s, 'owner_shot', **view)
            if not out.get('ok') or not isinstance(out.get('image_b64'), str):
                raise ValueError('The picture could not be taken. Try again.')
            return {'ok': True, 'image_b64': out['image_b64'], 'host': str(out.get('host') or '')[:120]}
        if action in ('site_signin_tap', 'site_signin_scroll'):
            count = self._key_counts.get(r['signin_hash'], 0) + 1
            self._key_counts[r['signin_hash']] = count
            if count > 400:
                raise ValueError('Too many entries for one sign-in. Ask the assistant for a new link.')
            if action == 'site_signin_scroll':
                direction = args.get('direction')
                if direction not in ('up', 'down'):
                    raise ValueError('Scroll up or down.')
                out = self.b.provider.run(s, 'owner_scroll', direction=direction, **view)
            else:
                x, y = args.get('x'), args.get('y')
                if not all(type(v) in (int, float) and 0 <= v <= 1 for v in (x, y)):
                    raise ValueError('Tap inside the picture.')
                out = self.b.provider.run(s, 'owner_tap', x=float(x), y=float(y), **view)
            if not out.get('ok'):
                raise ValueError('That did not reach the page. Try again.')
            return {'ok': True}
        if action == 'site_signin_keys':
            text, key, clear = args.get('text') or '', args.get('key'), bool(args.get('clear'))
            if not isinstance(text, str) or len(text) > 256 or re.search(r'[\x00-\x1f\x7f]', text):
                raise ValueError('Type up to 256 characters at a time.')
            if key is not None and key not in ('Tab', 'Enter', 'Backspace', 'Escape', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Space'):
                raise ValueError('Unsupported key.')
            count = self._key_counts.get(r['signin_hash'], 0) + 1
            self._key_counts[r['signin_hash']] = count
            if count > 200:
                raise ValueError('Too many entries for one sign-in. Send /siteconnect again for a new link.')
            out = self.b.provider.run(s, 'owner_keys', text=text, key=key, clear=clear, **view)
            if not out.get('ok'):
                raise ValueError('The text could not be sent. Tap the field in the browser and try again.')
            return {'ok': True}
        if action in ('site_signin_login', 'site_signin_code'):
            count = self._key_counts.get(r['signin_hash'], 0) + 1
            self._key_counts[r['signin_hash']] = count
            if count > 200:
                raise ValueError('Too many entries for one sign-in. Send /siteconnect again for a new link.')
            if action == 'site_signin_code':
                code = args.get('code')
                if not isinstance(code, str) or not re.fullmatch(r'[A-Za-z0-9-]{1,12}', code.strip()):
                    raise ValueError('Enter the code exactly as you received it.')
                out = self.b.provider.run(s, 'owner_code', code=code.strip(), with_state=True, **view)
            else:
                user, password = args.get('username') or '', args.get('password') or ''
                for v in (user, password):
                    if not isinstance(v, str) or len(v) > 256 or re.search(r'[\x00-\x1f\x7f]', v):
                        raise ValueError('That entry is not valid.')
                if not user and not password:
                    raise ValueError('Fill your user ID or your password first (your password manager can do it).')
                # 0.34.4: the user ID alone is fine (sites that ask for the email first, or sign in by code or link).
                out = self.b.provider.run(s, 'owner_login', username=user, password=password, with_state=True, **view)
                user = password = None
            card = self.signin_card(r, out.get('state'))
            if out.get('ok'):
                return {'ok': True, 'message': 'Sent.', 'card': card}
            reason = out.get('reason')
            return {'ok': False, 'card': card, 'error': {
                'no_login_form': 'I could not find a sign-in box on the page. Use one of the choices shown, or tap its Log in / Sign in link first in “Show the page”.',
                'no_code_box': 'I could not find a code box. Open “Show the page”, tap the box there, and use the typing line.',
                'username_needed': 'This site asks for your user ID or email first. Fill that line and try again.',
                'password_needed': 'The site is showing its password box. Fill the password line and try again.',
                'password_box_not_shown': 'Your user ID was sent, but the site did not show a password box. See what it asks for now.',
            }.get(reason, 'It could not be filled. Open “Show the page”, tap the box there, and use the typing line.')}
        if action == 'site_signin_done' and r['kind'] == 'takeover':
            with self.b.db() as db:
                db.execute('UPDATE owner_pages SET used=1 WHERE page_hash=?', (r['signin_hash'],))
            if s.get('site_login'):
                # The owner may have signed in to a saved login in this browser: record it the same way the sign-in page does.
                try:
                    self.call('site_ready', {'site': s['site_login']}, True)
                except Exception:
                    pass
            self._events.append({'site': r['name'], 'browser': s['id'], 'at': time.time(), 'kind': 'takeover'})
            del self._events[:-20]
            try:
                self.b.provider.telegram('Done in browser ' + s['id'] + ' (from your private page). The assistant takes a fresh look and continues; no need to reply.')
            except Exception:
                pass
            return {'status': 'done'}
        if action == 'site_signin_done':
            done = self.call('site_ready', {'site': r['name']}, True)
            if done.get('status') == 'owner_connected':
                with self.b.db() as db:
                    db.execute('UPDATE site_logins SET signin_hash=NULL WHERE name=?', (r['name'],))
                kept = self.open_session(self.row(r['name']))
                if kept:
                    self._events.append({'site': r['name'], 'browser': kept['id'], 'at': time.time()})
                    del self._events[:-20]
                try:
                    self.b.provider.telegram('Signed in to ' + r['name'] + ' (confirmed from the sign-in page). ' +
                                             ('The assistant is continuing in that same browser; no need to reply.' if kept else
                                              'Saved login ready; the assistant can open it already signed in.'))
                except Exception:
                    pass
            return done
        raise ValueError('Unknown sign-in operation.')

    def request_signin(self, args):
        """Bot-requested sign-in: the broker sends the private link straight to the owner's Telegram.
        The model only learns that a link was sent, never the link itself (Nov 4: owner-typed
        /siteconnect commands were not reaching the command handler).
        Every request sends a link that works now (Nov 4, 7 pm: a link made in the terminal blocked
        the bot's request for 10 minutes, so the bot pointed them to a "link in this chat" that was
        never sent). Only the hash of a link is stored, so an earlier link cannot be resent: while
        the private browser is still open the link is re-issued for it (the old one stops working);
        otherwise a fresh sign-in starts."""
        name = site_name(args.get('site'))
        r, now, pending = self.row(name), time.time(), False
        # 0.34.3: no sign-in link for a site where saved logins are off (Nov 11: the bot sent the owner to a chatgpt.com site
        # login for the ChatGPT Library, which the project reader already covers).
        origin = (r or {}).get('origin') or args.get('url') or PRESETS.get(name) or {'chatgpt': 'https://chatgpt.com/', 'claude': 'https://claude.ai/'}.get(name)
        if origin and hasattr(self.b, 'site_rule'):
            try:
                rule = self.b.site_rule(origin)
            except Exception:
                rule = None
            if rule and rule['mode'] in ('never', 'read_only'):
                raise ValueError('No sign-in link sent: saved logins are off for ' + rule['domain'] + '. ' + rule['reason'])
        # 0.51.14 (Nov 27, Lakeview MyChart): with a vault login for this website, the vault is the only sign-in the assistant may start.
        # Before, this sent the owner "lakeview runs on your PC ... send /homesignin" while he had asked for the vault, on the Mac.
        vault = self.vault_for(origin, name)
        if vault:
            raise ValueError('No sign-in link sent: the owner keeps a vault login for this website ("%s"). The vault is the way in: call web_vault_signin site=%s '
                             '(add browser=mac or browser=pc when the owner named a machine; the vault opens the sign-in page itself). Do not offer a manual sign-in.'
                             % (vault['site'], vault['site']))
        home = self.home_signin_needed(name, r, args)
        if home:
            return home
        if r and r['status'] == 'awaiting_owner_sign_in' and r['session_id'] and (r['signin_expires'] or 0) > now + 600:
            try:
                s = self.b.session(r['session_id'])
                pending = s.get('status') == 'open' and not self.home_session(s)
            except Exception:
                pending = False
        inplace = None
        if not pending and r and r['status'] in ('owner_connected', 'reauthentication_required', 'signing_up'):
            inplace = self.open_session(r)
            # 0.32.4 (Nov 9 Leaveco): after /weblane SITE cloud, the browser still open for the site could be the PC's. A private
            # sign-in link can only drive a cloud browser (the PC has no web view), so that one is skipped and a fresh
            # cloud sign-in starts below (the idle PC browser gives way like any idle browser).
            if inplace and self.home_session(inplace):
                inplace = None
            if inplace and (inplace['created'] + inplace['timeout_seconds']) - now < 300:
                inplace = None
            if inplace:
                with self.b.db() as db:
                    busy = db.execute("SELECT id FROM plans WHERE session_id=? AND status IN ('executing','uncertain','verification_pending') LIMIT 1",
                                      (inplace['id'],)).fetchone()
                if busy:
                    raise ValueError('An action is still being checked in browser ' + inplace['id'] + '; resolve it before asking them to sign in.')
        if inplace:
            # Nov 5 Leaveco: a sign-in in a separate private browser did not carry over to the next browser (twice), so the
            # owner signs in to the SAME browser the assistant is using, then the assistant continues there.
            creating = r['status'] == 'signing_up'
            token = secrets.token_urlsafe(32)
            expires = min(now + 45 * 60, inplace['created'] + inplace['timeout_seconds'] - 60)
            with self.b.db() as db:
                db.execute("UPDATE site_logins SET status='awaiting_owner_sign_in',signin_hash=?,signin_expires=?,updated=? WHERE name=?",
                           (hashlib.sha256(token.encode()).hexdigest(), expires, now, name))
            getattr(self, '_ready_checked', set()).discard((name, inplace['id']))
            self._sent_at[name] = now
            minutes = str(max(1, int((expires - now) // 60)))
            if creating:
                # Nov 6 Publix: account creation. The assistant filled the ordinary fields; the owner sets the password, enters any
                # code and presses the create button themselves, so no account is made in their name without their tap.
                self.b.provider.telegram('Finish creating your ' + name + ' account (private link, works on your phone):\n\n' + self.signin_base() + token +
                                         '\n\nThis opens the sign-up page the assistant has been filling in. Check its entries, choose your password '
                                         '(let your iPhone suggest a strong one and save it), enter any texted or emailed code, and tap the site\'s '
                                         'Create account / Sign up button yourself. When you can see your new account, tap "I\'m signed in" and the assistant '
                                         'continues in the same browser. It never sees your password or codes. The link works for ' + minutes + ' minutes.')
            else:
                self.b.provider.telegram('Sign in to ' + name + ' (private link, works on your phone):\n\n' + self.signin_base() + token +
                                     '\n\nThis opens the browser the assistant is already using. The page tells you what the site is asking for at each step: '
                                     'let your iPhone fill your saved password and tap Continue; a texted code goes in the code box. When it says you '
                                     'are signed in, tap "I\'m signed in" and the assistant continues by itself. It never sees what you enter. '
                                     'The link works for ' + minutes + ' minutes.')
            return {'site': name, 'sent': True, 'browser': inplace['id'],
                    'note': 'The private sign-in link for browser ' + inplace['id'] + ' (the one you are using) was sent to the owner in Telegram. '
                    'You cannot read this browser until the owner finishes. When the owner taps "I\'m signed in" you are woken automatically: then take a fresh '
                    'web_browser_snapshot of the SAME browser and continue. Do not open a new browser. Do not ask for passwords or codes.'}
        if pending and now - self._sent_at.get(name, 0) < 90:
            return {'site': name, 'sent': False, 'note': 'A working sign-in link for ' + name + ' went to their Telegram less than 2 minutes ago. '
                    'Ask them to open the newest sign-in message there. Do not ask for passwords or codes.'}
        if pending:
            token = secrets.token_urlsafe(32)
            with self.b.db() as db:
                db.execute('UPDATE site_logins SET signin_hash=? WHERE name=?', (hashlib.sha256(token.encode()).hexdigest(), name))
            url, minutes = self.signin_base() + token, int((r['signin_expires'] - now) // 60)
        else:
            result = self.call('site_connect', {'site': name, **({'url': args['url']} if args.get('url') else {})}, True)
            url, minutes = result['signin_url'], 45
        self._sent_at[name] = now
        self.b.provider.telegram('Sign in to ' + name + ' (private link, works on your phone):\n\n' + url +
                                 '\n\nOpen it. The page tells you what the site is asking for at each step: let your iPhone fill your saved password and tap Continue; '
                                 'a texted code goes in the code box. When it says you are signed in, tap "I\'m signed in". '
                                 'The assistant never sees what you enter. The link works for ' + str(minutes) + ' minutes; '
                                 'any earlier sign-in link for ' + name + ' no longer works.')
        return {'site': name, 'sent': True, 'note': 'The private sign-in link was sent to the owner in Telegram just now. Tell them to open the newest '
                'sign-in message there. When the owner taps "I\'m signed in" you are woken automatically; then check web_site_logins: it lists the '
                'open_browser the owner signed in to. Continue in THAT browser (fresh web_browser_snapshot), do not open a new one. Do not ask for passwords or codes.'}

    def vault_for(self, origin, name=None):
        """0.57.3 (B8): the vault login for this website or this short name (the broker's vault_login_for), or None."""
        f = getattr(self.b, 'vault_login_for', None)
        if not f or not (origin or name):
            return None
        try:
            return f(origin, name=name)
        except TypeError:
            return f(origin) if origin else None

    @staticmethod
    def vault_note(vault, machine=None):
        where = (' browser=' + __import__('lanes').machine_word(machine)) if machine else ''
        return {'site': vault['site'], 'sent': False, 'vault': vault['site'],
                'note': 'Nothing was sent to the owner: he keeps a vault login for this website ("' + vault['site'] + '"). Sign in with it: call web_vault_signin site=' +
                        vault['site'] + where + ' (the vault opens the sign-in page itself, or uses the browser already open there; he approves with Face ID). '
                        'Do not offer a manual sign-in and do not say there is no vault login.'}

    def home_signin_needed(self, name, r, args):
        """Nov 6 (Leaveco): a site that runs on their PC is signed in at the PC (/homesignin), never through a cloud link. Returns
        the answer for the bot (and tells them in Telegram, with a copy button), or None when the cloud sign-in applies."""
        lanes = getattr(self.b, 'lanes', None)
        origin = (r or {}).get('origin') or ''
        if not origin and (args.get('url') or PRESETS.get(name)):
            try:
                origin = self.b.url_validator(args.get('url') or PRESETS[name])[1]   # 0.57.3: a known name (leaveco) with no saved row yet
            except Exception:
                origin = ''
        domain = site_domain(origin) if origin else ''
        # 0.32.4: the owner's /weblane SITE cloud wins over an earlier sign-in at the PC (status home_only).
        if lanes and origin and lanes.owner_cloud(origin):
            return None
        # 0.20.3 (Nov 6 hotels.com): a login the owner signed in at the PC counts too, even with no /weblane rule (the assistant's
        # sign-in request never sets one), so the assistant is not sent a cloud link for a site that already works at home.
        if not lanes or not domain or not ((r or {}).get('status') == 'home_only' or lanes.wants_home(domain) or (r and lanes.ready_online(name, origin))):
            return None
        # 0.57.3 (B8, Dec 10 Leaveco): the machine the owner's rule pins this website to (home:mac) is the one named and asked for.
        try:
            lane = lanes.rule_for(domain)['lane']
        except Exception:
            lane = ''
        pinned = lane.split(':', 1)[1] if lane.startswith('home:') else None
        from lanes import machine_word
        noun = (lambda m: 'PC' if machine_word(m) == 'pc' else 'Mac' if m == 'mac' else str(m))
        vault = self.vault_for(origin, name)
        if vault:
            return self.vault_note(vault, pinned)
        if lanes.online_machine(pinned) if pinned else lanes.online_machine():
            # Nov 6: open the sign-in window on the PC right away (the owner signs in there and sends /homeready).
            try:
                out = self.b.call('home_signin_request', {'site': name, **({'machine': machine_word(pinned)} if pinned else {})})
                return {'site': name, 'sent': out.get('sent', False), 'lane': 'home', 'note': out['note']}
            except ValueError as e:
                if 'browser task is running' in str(e):
                    # 0.57.3 (Dec 10): the site was already open at its sign-in page on that machine, so no second window could open.
                    # The owner signs in in that browser; the assistant then carries on in it.
                    return {'site': name, 'sent': False, 'lane': 'home', 'note': 'A browser is already open on the owner\'s ' + noun(pinned or 'mac') +
                            ' (' + str(e).split('(')[-1].split(')')[0] + '), so no second sign-in window was opened. If it shows ' + domain +
                            '\'s sign-in page, ask the owner to sign in in that window himself (he keeps no vault login for ' + domain +
                            '), then continue in the same browser with a fresh web_browser_snapshot. If it is another website, close it first (web_browser_close) and ask again.'}
        last = self._sent_at.get('home:' + name, 0)
        word = (' ' + machine_word(pinned)) if pinned else ''
        if time.time() - last > 90:
            self._sent_at['home:' + name] = time.time()
            # 0.51.14: the vault comes first; signing in by hand at a home machine is the fallback, and the message says so.
            message = ('There is no vault login for ' + domain + ' yet. Easiest: save it once on the dashboard (Vault > Add login) and ask me again; I sign in '
                       'with it on your ' + (noun(pinned) if pinned else 'Mac or PC') + ' and you approve with Face ID. Or sign in yourself' +
                       (' on your ' + noun(pinned) if pinned else ' at a home computer') + ': send /homesignin ' + name + word +
                       ' (a Chrome window opens on ' + domain + '), sign in, then send /homeready ' + name + word + '.')
            try:
                send = getattr(self.b, 'send_with_buttons', None)
                rows = [[{'text': '🖥 Copy /homesignin', 'copy_text': {'text': '/homesignin ' + name + word}},
                         {'text': '✅ Copy /homeready', 'copy_text': {'text': '/homeready ' + name + word}}]]
                send(message, rows) if send else self.b.provider.telegram(message)
            except Exception:
                pass
        here = noun(pinned) if pinned else 'home computer'
        return {'site': name, 'sent': True, 'lane': 'home',
                'note': name + ' runs on their ' + here + ' (lane rule for ' + domain + '), so no cloud sign-in link was sent. He keeps no vault login for it. The owner was asked in Telegram to sign in '
                'on the ' + here + ' (/homesignin ' + name + word + ', then /homeready ' + name + word + '). Wait for them to say the owner is done, then open the site again with '
                'web_browser_open site_login=' + name + ((' browser=' + word.strip()) if word else '') + '. Do not open a cloud browser for it and do not ask for passwords or codes.'}

    def ensure_context(self, name, start, origin):
        """Saved-login row + its Browserbase context (one isolated cookie jar per site)."""
        r = self.row(name)
        if r and site_domain(r['origin']) != site_domain(origin):
            raise ValueError('That name is already used for ' + r['origin'] + '. Remove it with /sitedisconnect first, or pick another name.')
        if not r:
            with self.b.db() as db:
                db.execute('INSERT INTO site_logins(name,start_url,origin,context_id,status,updated,session_id,sequence) VALUES(?,?,?,NULL,?,?,NULL,0)', (name, start, origin, 'context_creating', time.time()))
            try:
                created = self.b.provider.api('POST', 'contexts', {'name': 'procurator-site-' + name})
                identifier = created.get('id')
                if not isinstance(identifier, str) or not re.fullmatch(r'[a-fA-F0-9-]{20,64}', identifier):
                    raise RuntimeError('Unconfirmed context')
            except Exception:
                self.mark(name, 'context_uncertain')
                raise ValueError('Saved-login storage could not be confirmed. The operator must inspect it; do not create another.') from None
            with self.b.db() as db:
                db.execute('UPDATE site_logins SET context_id=? WHERE name=?', (identifier, name))
        else:
            with self.b.db() as db:
                db.execute('UPDATE site_logins SET start_url=? WHERE name=?', (start, name))
        return self.context(name)

    def free_the_browser(self):
        """The private sign-in page drives a CLOUD browser. 0.51.15: only cloud browsers give way, and only when the cloud is
        full (WEB_CLOUD_BROWSERS); browsers on the Mac and the PC are never closed for it. Idle ones (including an unfinished
        private sign-in) give way, oldest first; one in the middle of an action stops it."""
        lane_of = getattr(self.b, 'lane_of_provider', None) or (lambda p: 'home' if str(p or '').startswith('home:') else 'cloud')
        cap = self.b.browser_cap('cloud') if hasattr(self.b, 'browser_cap') else 1
        with self.b.db() as db:
            cloud = [x['id'] for x in db.execute("SELECT id,provider_id FROM sessions WHERE status IN ('open','creating') ORDER BY created").fetchall()
                     if lane_of(x['provider_id']) == 'cloud']
            acting = {x['session_id'] for x in db.execute("SELECT session_id FROM plans WHERE status IN ('executing','uncertain','verification_pending')").fetchall()}
        need = len(cloud) - cap + 1
        if need <= 0:
            return
        idle = [x for x in cloud if x not in acting]
        if len(idle) < need:
            raise ValueError('Another browser is in the middle of an action; finish or resolve it first (browser ' + sorted(acting & set(cloud))[0] + ').')
        for other in idle[:need]:
            try:
                self.b.call('close', {'id': other})
            except Exception:
                pass

    def signup(self, args):
        """Nov 6 Publix: create a NEW account on a site. Opens the site's sign-up page in a browser the assistant can see,
        so it fills the ordinary fields (name, birth date, address, email, phone) in a form-filling task. Password, security
        questions, codes and the final create button are their, through the private link (web_send_signin_link) for THIS
        browser. Afterwards the login is saved like any other."""
        name = site_name(args.get('site'))
        address = args.get('url') or PRESETS.get(name)
        if not address:
            raise ValueError('Pass the official sign-up page (or the site\'s home page) as url for ' + name + '.')
        start, origin = self.b.url_validator(address)
        if hasattr(self.b, 'site_rule'):
            rule = self.b.site_rule(origin)
            if rule['mode'] in ('never', 'read_only'):
                raise ValueError('No account creation on ' + rule['domain'] + ': ' + rule['reason'])
        r = self.row(name)
        if r and r['status'] == 'owner_connected':
            raise ValueError('There is already a saved ' + name + ' login. Open it with web_browser_open site_login=' + name + ' instead of creating another account.')
        # 0.38.1 (Nov 16, Acmelab): the owner was already signed in on a home machine and the assistant started a sign-up anyway.
        if r and self.home_ready_on(r):
            raise ValueError('The owner is already signed in to ' + name + ' on his ' + self.b.lanes.noun(self.home_ready_on(r))
                             + '. Open it with web_browser_open site_login=' + name + ' instead of creating another account.')
        if r and r['status'] == 'signing_up':
            kept = self.open_session(r)
            if kept:
                return {**self.public(r), 'browser': kept['id'], 'reused': True,
                        'note': 'The sign-up browser is still open; continue in it (web_browser_snapshot id ' + kept['id'] + ').'}
        self.ensure_context(name, start, origin)
        self.free_the_browser()
        self.mark(name, 'signing_up')
        sequence = (self.row(name)['sequence'] or 0) + 1
        with self.b.db() as db:
            db.execute('UPDATE site_logins SET sequence=?,signin_hash=NULL,signin_expires=NULL WHERE name=?', (sequence, name))
        session = self.b.call('open', {'url': start, 'session_minutes': 120, 'request_id': f'signup-{name}-{sequence}', 'site_login': name}, privileged=True)
        return {**self.public(self.row(name)), 'browser': session['id'], 'snapshot': session.get('snapshot'),
                'note': ('Sign-up browser ' + session['id'] + ' is open on ' + start + ' and you can see it. 1) Find the site\'s Sign up / Create account / Register page '
                         '(for pharmacies, the pharmacy account sign-up). 2) Fill the ordinary fields with ONE autonomous task (web_task_prepare on this browser, '
                         'mode autonomous, fill_form true, facts from owner_profile: name, birth date, address, email, phone); ask them only for values you do not have. '
                         '3) Never type a password, security answer, code, SSN or card number: when the form reaches those fields (or a CAPTCHA), call '
                         'web_send_signin_link site=' + name + ': the owner finishes them in THIS browser and taps the create button themselves. 4) When the owner taps "I\'m signed in" '
                         'you are woken: continue in the same browser (e.g. add them as a patient). Do not open another browser.')}

    def signin_base(self):
        return __import__('owner_config').public_base() + '/assistant/signin/'

    def call(self, action, args, privileged):
        if action == 'site_takeover_page':
            if not privileged:
                raise ValueError('Takeover links go only to the owner.')
            return self.takeover_page(args.get('id'))
        if action == 'site_signin_request':
            return self.request_signin(args)
        if action == 'site_signin_events':
            # Finished owner sign-ins (site + browser id only), handed once to the gateway plugin so it can wake the assistant.
            out, self._events = self._events, []
            return {'events': [e for e in out if time.time() - e['at'] < 1800]}
        if action in ('site_signin_page', 'site_signin_keys', 'site_signin_done', 'site_signin_login', 'site_signin_code',
                      'site_signin_shot', 'site_signin_tap', 'site_signin_scroll', 'site_signin_state', 'site_signin_choose'):
            if not privileged:
                raise ValueError('Only the owner sign-in page can do this.')
            return self.signin_call(action, args)
        if action == 'site_signup':
            # Not owner-only: the owner asked the assistant to create the account; opening a public sign-up page commits nothing,
            # every field is still gated, and the owner sets the password and taps the create button themselves.
            return self.signup(args)
        if action == 'site_list':
            with self.b.db() as db:
                rows = db.execute('SELECT * FROM site_logins ORDER BY name').fetchall()
            return {'sites': [self.public(dict(r)) for r in rows],
                    'note': 'Signed-in sites open with web_browser_open site_login=NAME. Passwords and codes are only ever entered by the owner.'}
        if not privileged:
            raise ValueError('Only the authenticated owner can connect, confirm or remove a saved site login.')
        name = site_name(args.get('site'))
        if action == 'site_connect':
            address = args.get('url') or PRESETS.get(name)
            if not address:
                raise ValueError('Which website? Send /siteconnect ' + name + ' followed by the address where you normally sign in (for example the one in your benefits email).')
            start, origin = self.b.url_validator(address)
            if hasattr(self.b, 'site_rule'):
                rule = self.b.site_rule(origin)
                if rule['mode'] in ('never', 'read_only'):
                    raise ValueError('No saved login for ' + rule['domain'] + ': ' + rule['reason'])
            self.ensure_context(name, start, origin)
            self.mark(name, 'awaiting_owner_sign_in')
            sequence = (self.row(name)['sequence'] or 0) + 1
            with self.b.db() as db:
                db.execute('UPDATE site_logins SET sequence=? WHERE name=?', (sequence, name))
            # Only one cloud browser runs at a time. An idle earlier browser (e.g. the bot's own
            # signed-out Leaveco attempt) blocked every sign-in on Nov 4; the owner's sign-in wins,
            # unless an action is mid-flight in that browser.
            self.free_the_browser()
            # 0.32.4: the private sign-in page drives this browser, so it is always a cloud one (the PC has no web view).
            session = self.b.call('open', {'url': start, 'session_minutes': 45, 'request_id': f'site-{name}-{sequence}', 'site_login': name,
                                           'browser': 'cloud'}, privileged=True)
            link = self.b.call('takeover', {'id': session['id']}, privileged=True)
            # Phone sign-in page: the Browserbase live view has no mobile keyboard, so the owner types
            # in our page and the server types it into the field the owner tapped. One link per sign-in,
            # 45 minutes, only while this sign-in is pending; only its hash is stored.
            token = secrets.token_urlsafe(32)
            with self.b.db() as db:
                db.execute('UPDATE site_logins SET signin_hash=?,signin_expires=? WHERE name=?',
                           (hashlib.sha256(token.encode()).hexdigest(), time.time() + 45 * 60, name))
            return {**self.public(self.row(name)), 'session_id': session['id'], 'live_view_url': link['live_view_url'],
                    'signin_url': self.signin_base() + token}
        r = self.context(name)
        if action == 'site_ready':
            if r['status'] == 'owner_connected':
                return self.public(r)
            if r['status'] != 'awaiting_owner_sign_in' or not r['session_id']:
                raise ValueError('There is no sign-in in progress for ' + name + ', so nothing was saved. '
                                 'Ask me for a new sign-in link, or send /siteconnect ' + name + '.')
            # The second /siteready for the same sign-in is trusted (the owner can see the page; we can't).
            checked = getattr(self, '_ready_checked', set()); self._ready_checked = checked
            if r['status'] == 'awaiting_owner_sign_in' and r['session_id'] and (name, r['session_id']) not in checked:
                checked.add((name, r['session_id']))
                # Confirm the private browser really is signed in before saving (only a yes/no is used;
                # no page content leaves this check).
                closed = False
                try:
                    s = self.b.session(r['session_id'])
                    if s.get('status') != 'open':
                        closed, out = True, {'ok': False}
                    else:
                        out = self.b.provider.run(s, 'snapshot')
                except ValueError as e:
                    closed, out = 'ended' in str(e) or 'not open' in str(e), {'ok': False}
                except Exception:
                    out = {'ok': False}
                if closed:
                    # Nov 4: a /siteready after the 45-minute sign-in window had closed was saved as
                    # "ready" without anyone having signed in. Never save an unverified closed window.
                    checked.discard((name, r['session_id']))
                    self.mark(name, 'reauthentication_required')
                    raise ValueError('That private sign-in window has already closed (they last 45 minutes), so nothing was saved. '
                                     'Ask me for a new sign-in link, or send /siteconnect ' + name + '.')
                if not out.get('ok'):
                    return {**self.public(r), 'status': 'still_signed_out',
                            'note': 'I could not check the sign-in browser just now. If you can see your account there, send /siteready ' + name + ' again.'}
                if looks_signed_out(out.get('snapshot') or {}):
                    # (one-time check; the next /siteready saves without re-checking)
                    return {**self.public(r), 'status': 'still_signed_out',
                            'note': 'The private browser still shows a sign-in page. Finish signing in there (including any code), then send /siteready ' + name + ' again.'}
            # The browser the owner just signed in to stays open (until its lifetime ends or the assistant closes it):
            # some portals (Leaveco, Nov 5) do not carry a login into a new cloud browser. Closing it later saves the login.
            self.mark(name, 'owner_connected')
            return self.public(self.row(name))
        if action == 'site_disconnect':
            if r['session_id']:
                try:
                    self.b.call('close', {'id': r['session_id']})
                except Exception:
                    pass
            try:
                self.b.provider.api('DELETE', 'contexts/' + r['context_id'])
            except Exception:
                pass
            with self.b.db() as db:
                db.execute('DELETE FROM site_logins WHERE name=?', (name,))
            if hasattr(self.b, 'outlook_boxes'):
                self.b.outlook_boxes.forget(name)   # 0.59.2
            return {'site': name, 'status': 'removed', 'note': 'The saved login was deleted. Signing out on the website itself also ends its server session.'}
        raise ValueError('Unknown saved-login operation.')
