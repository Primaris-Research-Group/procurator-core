"""Home browser lane (web 0.19.0, PROCURATOR browsing plan Phase 5).

Two lanes run the same Node driver and the same gates:
- cloud: Browserbase (as before),
- home:  real Chrome on the owner's always-on PC, run by browser-worker 1.0 under WSL2, on their home internet with one
         persistent Chrome profile shared by all tasks (0.20.3; /homeprofile separate: one per site). The PC PULLS jobs over the existing SSH relay (build-relay.py --browser NAME);
         the droplet never connects to the PC. Sign-in to a home profile is done at the PC itself (/homesignin SITE,
         then /homeready SITE); no password ever crosses the relay.

The broker writes one job file per driver operation to /var/lib/procurator-web/lanes/<machine>/jobs/ and waits for the
result. A job the PC has not claimed when the wait runs out is withdrawn (it can never run late); one it claimed but did
not answer counts as unconfirmed, exactly like a cloud browser that stops answering mid-action.

Lane choice per website (owner setting site_lane: home | cloud | either; /weblane): the defaults prefer home for
.gov, insurers (leaveco.example), pharmacies (cvs.com), utilities, walmart.com and target.com and fall back to cloud when the PC
is offline; "home" means home only.

0.35.0 (Mac browser node plan 2026-11-15): more than one home machine. The PC keeps its machine name "home" (owners may
call it "pc"); the Mac is "mac". Sign-ins are tracked per machine; a site opens on a machine where it is signed in, else
on the first online machine in the owner's order (home_machine_order, default Mac first). /weblane SITE home:mac (or
home:pc) pins a site to one machine with no fallback. Every lane choice for an opened browser is recorded (lane_last)
so /weblane SITE can say where the last browser for a site ran and why.

0.48.0 (route planner, routes.py): owner machines first. A website nobody listed now prefers a home machine (it was the cloud
browser); the cloud browser is used when no home machine can take it. Among the home machines, what has worked for that
website (a learned score) comes before "where it is signed in" and the machine order; a saved login is never opened on a
machine with no history for it when its usual machine is offline (the owner names a machine for that task instead). The
owner's one-task route (/routeonce SITE mac|pc|cloud) wins over a standing /weblane pin, once.
"""
import base64
import json
import os
import re
import time
import urllib.parse
import uuid
from pathlib import Path

ONLINE_MS = 90_000
HOME_DEFAULT = re.compile(r'(?:\.gov$|(?:^|\.)leaveco\.example$|(?:^|\.)cvs\.com$|(?:^|\.)walmart\.com$|(?:^|\.)target\.com$|power|energy|electric|utilit|water|gasco|\bgas\b)', re.I)
PROFILE = re.compile(r'[^a-z0-9.-]+')
# 0.20.3 (Nov 6, "the bot always opens a browser with no history"): by default every home task now uses ONE persistent
# Chrome profile on the PC, so history, cache, cookies and every site the owner signed in to carry over between tasks and sites.
# /homeprofile separate restores the old one-profile-per-site isolation. Signing in is still their: the gates refuse
# password, code and sign-in controls whatever the profile.
SHARED_PROFILE = 'procurator'
SIGNING_WINDOW_S = 15 * 60
# 0.35.0: words the owner and the assistant may use for a home machine -> machine name on the droplet.
MACHINE_WORDS = {'pc': 'home', 'home': 'home', 'mac': 'mac'}
# 0.59.7 (Dec 25, the first PC added with a join code): the join registers a Windows PC as "pc", and every word "pc" here means the
# older name "home". No computer had that name, so "on my PC", /homesignin SITE pc and the vault's own opening all answered "Their PC
# is offline" while /weblane showed it online. Both names are the PC; Lanes.known says which one is registered on this server.
PC_NAMES = ('home', 'pc')
MACHINE = re.compile(r'^[a-z0-9-]{1,20}$')
DEFAULT_ORDER = ['mac', 'home']
LAST_KEEP = 40
ACT_WAIT_S = 120     # 0.48.0: how long a step on a home machine may take, trace upload included (driver: 68 s)
ACT_GRACE_S = 25

def machine_name(word):
    w = str(word or '').strip().lower()
    w = MACHINE_WORDS.get(w, w)
    if not MACHINE.match(w):
        raise ValueError('Name a home machine: mac or pc.')
    return w

def machine_word(name):
    """How a machine is named to the owner: the PC (machine "home" or "pc") is "pc"."""
    return 'pc' if name in PC_NAMES else name

def lane_text(lane):
    return 'home:' + machine_word(lane.split(':', 1)[1]) if str(lane).startswith('home:') else lane

def profile_name(name):
    return PROFILE.sub('-', (name or 'default').lower()).strip('-.')[:60] or 'default'

OFFLINE_GIVE_UP_S = 30 * 60
# 0.37.1 (Nov 15): why a machine is offline, in words the assistant can pass on. Before, every message said "ask them to wake
# it", and the assistant told the owner to restart a "companion app" (there is none) while the Mac was awake on a Wi-Fi
# network that blocks the link to the server. Browser worker 1.2.4 reports its outages when it is back (kind, how long).
OUTAGE_WORDS = {
    'network_blocked': ('the network it was on blocked its link to the server (some Wi-Fi networks do this; the machine itself stayed awake and online)',
                        'It reconnects by itself within about a minute once it is on a network that lets it through, such as their phone hotspot or their usual network.'),
    'no_network': ('it had no internet connection',
                   'It reconnects by itself within about a minute of having a connection again.'),
    'asleep': ('it was asleep (a closed lid, or sleep while on battery)',
               'It reconnects within about a minute of being woken.'),
    'server_refused': ('the server refused its key',
                       'The owner needs to re-run the home browser installer on it and answer Y to "Register".'),
    'other': ('the link to the server failed for a reason the machine could not name',
              'It keeps trying by itself every minute.'),
}
BACK_NOTICE_MIN_S = 60          # a machine back after at least this long offline gets a Telegram notice, if the assistant needed it
BACK_NOTICE_WINDOW_S = 3600

class Lanes:
    def __init__(self, broker, state, poll=0.2, sleep=time.sleep, now=time.time):
        self.b, self.root = broker, Path(state) / 'lanes'
        self.users = None          # 0.57.0 (C4): set by the broker: name -> what was using that machine
        self.poll, self.sleep, self.now = poll, sleep, now
        self.started = {}
        self.signing = {}      # site -> (time, profile): a sign-in window the owner may still be using on the PC
        self.pinned = None     # 0.52.4: session id -> the profile it was opened in, when fixed at open (a live-pilot case's own profile)
        self.needed = {}       # 0.37.1: machine -> when the assistant was told it is offline (it then gets a notice when it is back)
        self.seen_state = {}   # machine -> (online, offline since)
        self.routes = None     # 0.48.0: routes.Routes, set by the broker (None: the pre-0.48 choice)

    # ---------- machines ----------
    def machines(self):
        out = []
        if not self.root.is_dir():
            return out
        for d in sorted(self.root.iterdir()):
            try:
                h = json.loads((d / 'hello.json').read_text())
            except (OSError, ValueError):
                continue
            seen = max(h.get('seen_at') or 0, self._alive(d))
            out.append({**h, 'online': self.now() * 1000 - seen < ONLINE_MS, 'last_seen_s': int(self.now() - seen / 1000)})
        return out

    def _alive(self, d):
        try:
            return json.loads((d / 'alive.json').read_text()).get('at') or 0
        except (OSError, ValueError):
            return 0

    def known(self, name):
        """0.59.7: the computer registered here that a name means. Only the PC has two names (PC_NAMES): the one that is registered, the
        one that is online when both are, and the name as it came when neither is."""
        if name not in PC_NAMES:
            return name
        here = sorted((m for m in self.machines() if m.get('name') in PC_NAMES), key=lambda m: (not m['online'], PC_NAMES.index(m['name'])))
        return here[0]['name'] if here else name

    def named(self, word):
        """The computer a word of the owner or the assistant means ("pc", "mac", or a registered name)."""
        return self.known(machine_name(word))

    def machine_order(self):
        order = self._setting('home_machine_order', None)
        return list(dict.fromkeys(self.known(x) for x in (order if isinstance(order, list) else DEFAULT_ORDER) if isinstance(x, str)))

    def set_machine_order(self, words):
        order = [self.named(w) for w in words]
        if not order or len(set(order)) != len(order):
            raise ValueError('Give each home machine once, e.g. /homeorder pc mac.')
        self._put('home_machine_order', order)
        return order

    def paused(self):
        """0.38.1 (Nov 16): machines the owner set aside with /homepause (e.g. the PC while they work at the Mac).
        A paused machine is skipped unless the owner names it for that browser (browser=pc)."""
        return [self.named(x) for x in self._setting('home_machine_paused', [])]

    def set_paused(self, machine, off=False):
        name = self.named(machine)
        if name not in {m['name'] for m in self.machines()} | {'home', 'mac'}:
            raise ValueError('Use /homepause mac or /homepause pc.')
        now = [x for x in self.paused() if x != name] + ([] if off else [name])
        self._put('home_machine_paused', now)
        return now

    def pick_machine(self, site=None, want=None):
        """0.35.0: the online home machine to use. want: only that machine (an owner's explicit choice also wakes a paused
        one). site: a machine where the site is signed in wins; then the owner's order (default: Mac first, then the PC).
        None when no suitable machine is online."""
        off = set(self.paused())
        on = [m for m in self.machines() if m['online'] and (want is None or m['name'] == want) and (m['name'] not in off or want == m['name'])]
        if site:
            ready = [m for m in on if self.site_ready(m, site)]
            on = ready or on
        order = self.machine_order()
        rank = lambda m: (order.index(m['name']) if m['name'] in order else len(order), m['name'])
        return sorted(on, key=rank)[0] if on else None

    def online_machine(self, want=None):
        return self.pick_machine(None, want)

    def machine(self, name):
        return next((m for m in self.machines() if m['name'] == name), None)

    def is_mac(self, name):
        """0.58.5 (A2): a Mac by the system its worker reports (vitals.os, "macOS ..."), not by its name: the Mac installer takes any
        BROWSER_NAME (it defaults to mac). A worker that reports no system (an older one) counts as a Mac only when named mac."""
        m = self.machine(name) or {}
        system = str((m.get('vitals') or {}).get('os') or '')
        if system:
            return system.lower().startswith('macos')
        return name == 'mac'

    @staticmethod
    def noun(m):
        """What the owner calls a machine in messages: PC, Mac, or its name."""
        name = m.get('name') if isinstance(m, dict) else m
        return 'PC' if name is None or name in PC_NAMES else 'Mac' if name == 'mac' else name

    def label(self, m):
        m = m if isinstance(m, dict) else (self.machine(m) or {'name': m})
        return m.get('label') or ('Mac' if m.get('name') == 'mac' else 'PC' if m.get('name') in PC_NAMES else m.get('name'))

    # ---------- lane choice ----------
    def rules(self):
        with self.b.db() as db:
            r = db.execute("SELECT value FROM owner_settings WHERE key='site_lane'").fetchone()
        return json.loads(r['value']) if r else {}

    def _setting(self, key, default):
        with self.b.db() as db:
            r = db.execute('SELECT value FROM owner_settings WHERE key=?', (key,)).fetchone()
        return json.loads(r['value']) if r else default

    def _put(self, key, value):
        with self.b.db() as db:
            db.execute('INSERT OR REPLACE INTO owner_settings VALUES(?,?)', (key, json.dumps(value)))

    # ---------- home profile (0.20.3) ----------
    def profile_mode(self):
        return 'separate' if self._setting('home_profile', 'shared') == 'separate' else 'shared'

    def set_profile_mode(self, mode):
        if mode not in ('shared', 'separate'):
            raise ValueError('Use /homeprofile shared or /homeprofile separate.')
        self._put('home_profile', mode)
        return self.profile_status()

    def shared_ready(self, machine='home'):
        """Sites signed in to the shared profile on one machine. 0.35.0: per machine; the pre-0.35 list belonged to the PC."""
        name = machine.get('name') if isinstance(machine, dict) else machine
        got = self._setting('home_shared_ready:' + name, None)
        if got is None and name == 'home':
            got = self._setting('home_shared_ready', [])
        return set(got or [])

    def _put_ready(self, machine, sites):
        self._put('home_shared_ready:' + machine, sorted(sites))

    def profile_status(self):
        by = {machine_word(m['name']): sorted(self.shared_ready(m['name'])) for m in self.machines()}
        if not by:
            by = {'pc': sorted(self.shared_ready('home'))}
        return {'mode': self.profile_mode(), 'profile': SHARED_PROFILE if self.profile_mode() == 'shared' else 'one per site',
                'signed_in_sites': sorted(set().union(*by.values())), 'signed_in_by_machine': by}

    @staticmethod
    def _legacy_ready(machine, site):
        return any(p['name'] == profile_name(site) and p['ready'] for p in (machine or {}).get('profiles', []))

    def site_ready(self, machine, site):
        if not machine:
            return False
        if self.profile_mode() == 'shared' and site in self.shared_ready(machine['name']):
            return True
        return self._legacy_ready(machine, site)    # a site signed in before 0.20.3 keeps its own profile until the owner signs in again

    def owner_cloud(self, origin):
        """0.32.4: the owner set this website to the cloud browser with /weblane (their rule wins over a sign-in at the PC)."""
        if not origin:
            return False
        host = urllib.parse.urlsplit(origin if '://' in origin else 'https://' + origin).hostname or ''
        rule = self.rule_for(host[4:] if host.startswith('www.') else host)
        return rule['source'] == 'owner' and rule['lane'] == 'cloud'

    def ready_online(self, site, origin=None):
        """0.20.3 (Nov 6 hotels.com): the owner signed this saved login in at the PC (/homeready) and the PC is online now, and the owner
        did not set its website to the cloud with /weblane (their rule wins)."""
        if self.owner_cloud(origin) or not site:
            return False
        m = self.pick_machine(site, self.pinned(origin))
        return bool(m and self.site_ready(m, site))

    def pinned(self, origin):
        """0.35.0: the machine the owner pinned this website to (/weblane SITE home:mac), else None."""
        if not origin:
            return None
        host = urllib.parse.urlsplit(origin if '://' in origin else 'https://' + origin).hostname or ''
        lane = self.rule_for(host[4:] if host.startswith('www.') else host)['lane']
        return lane.split(':', 1)[1] if lane.startswith('home:') else None

    def home_profile(self, site=None, machine=None, host=None):
        """The Chrome profile a home browser uses. Shared mode: the one PROCURATOR profile, except a site still signed in
        only in its own pre-0.20.3 profile. Separate mode: one profile per saved login, or per website."""
        if self.profile_mode() == 'separate':
            return profile_name(site or host)
        m = machine if isinstance(machine, dict) else self.machine(machine)
        if site and site not in self.shared_ready((m or {}).get('name') or 'home'):
            if self._legacy_ready(m, site):
                return profile_name(site)
        return SHARED_PROFILE

    def pending_signin(self, site, machine=None):
        """0.38.3 (Nov 18, Riverside MyChart): the sign-in window this site already has open on a machine, if any. Chrome runs one
        process per profile, so opening a second window for the same profile closes the first — with whatever the owner had
        typed in it. The window stands for SIGNING_WINDOW_S or until they send /homeready."""
        entry = self.signing.get(site)
        if not entry:
            return None
        at, profile, where = (tuple(entry) + (None,))[:3]
        if self.now() - at > SIGNING_WINDOW_S or (machine and self.named(machine) != where):
            return None
        return {'machine': where, 'profile': profile, 'opened_at': at, 'seconds_ago': int(self.now() - at)}

    def signing_conflict(self, profile, machine=None):
        """A sign-in window the owner opened in this profile (on this machine) in the last 15 minutes and has not confirmed with /homeready."""
        for site, entry in list(self.signing.items()):
            at, prof, where = (tuple(entry) + (None,))[:3]          # pre-0.35 entries have no machine
            if self.now() - at > SIGNING_WINDOW_S:
                self.signing.pop(site, None)
            elif prof == profile and (machine is None or where == machine):
                return site
        return None

    def set_rule(self, domain, lane):
        rules = self.rules()
        lane = str(lane or '').strip().lower()
        if lane == 'default':
            rules.pop(domain, None)
        elif lane in ('home', 'cloud', 'either'):
            rules[domain] = lane
        elif lane.startswith('home:') or lane in MACHINE_WORDS and lane != 'home':
            # 0.35.0: home:mac / home:pc (or just mac / pc) pins the site to one machine, with no fallback.
            rules[domain] = 'home:' + self.named(lane.split(':', 1)[-1])
        else:
            raise ValueError('Use home, home:mac, home:pc, cloud, either or default.')
        with self.b.db() as db:
            db.execute("INSERT OR REPLACE INTO owner_settings VALUES('site_lane',?)", (json.dumps(rules),))
        return self.rule_for(domain)

    def rule_for(self, domain):
        # 0.19.2 (Nov 6 compat run): a rule for wikipedia.org also covers en.wikipedia.org; the most specific rule wins.
        rules, parts = self.rules(), (domain or '').split('.')
        for i in range(0, max(1, len(parts) - 1)):
            cand = '.'.join(parts[i:])
            if cand in rules:
                lane = str(rules[cand])
                if lane.startswith('home:'):
                    lane = 'home:' + self.known(lane.split(':', 1)[1])      # 0.59.7: a pin to the PC follows the name it is registered under
                return {'domain': domain, 'lane': lane, 'source': 'owner', 'rule': cand}
        # 0.48.0: home first for every website nobody listed (was: the cloud unless it matched HOME_DEFAULT).
        return {'domain': domain, 'lane': 'prefer_home', 'source': 'default'}

    def wants_home(self, domain):
        """Nov 6 (Leaveco): would a browser for this site run on the PC right now? home rule: yes; either/default-home: when the PC
        is online; cloud: no. Used before reusing a cloud browser and before sending a cloud sign-in link."""
        lane = self.rule_for(domain)['lane']
        if lane == 'home' or lane.startswith('home:'):
            return True
        if lane in ('either', 'prefer_home'):
            return bool(self.online_machine())
        return False

    def choose(self, origin, practice=False, service=None, site=None, prefer=None, owner_once=False):
        """('home', machine, reason) or ('cloud', None, reason). Raises when the owner set home-only and no home machine can open it.
        prefer ('home' | 'cloud', Nov 6; 0.35.0 also 'mac' | 'pc'): the owner asked in chat for a home machine (or the cloud) for
        this browser. It wins over the built-in defaults. Over a rule the owner set with /weblane it wins only between home
        machines (0.57.7: he names the PC for a site he set to the Mac, or the other way round); a rule that keeps a site at home
        still keeps it out of the cloud, and one that keeps it in the cloud keeps it there."""
        home_words = ('home', 'mac', 'pc')
        if practice or service:
            if prefer in home_words or (prefer and prefer != 'cloud'):
                raise ValueError('Practice and connected-project browsers always run in the cloud.')
            return 'cloud', None, 'practice and project browsers run in the cloud'
        host = urllib.parse.urlsplit(origin or '').hostname or ''
        domain = host[4:] if host.startswith('www.') else host
        rule = self.rule_for(domain)
        lane = rule['lane']
        pinned = lane.split(':', 1)[1] if lane.startswith('home:') else None
        named = rule.get('rule') or domain
        home_only = lane == 'home' or pinned is not None
        if owner_once and prefer:
            # 0.48.0: the owner's own route for this one task (/routeonce) wins over their standing /weblane pin.
            pinned, home_only = None, False
            if prefer == 'cloud':
                return 'cloud', None, 'cloud browser (your route for this task: /routeonce)'
            if lane == 'cloud':
                lane = 'either'
        if prefer == 'cloud':
            if home_only and rule['source'] == 'owner':
                raise ValueError('The owner set %s to %s only (/weblane). It opens in the cloud only if the owner changes that: /weblane %s cloud (or either).' % (
                    named, 'their %s' % self.noun(pinned) if pinned else 'their PC' if len(self.machines()) <= 1 else 'their home browsers', named))
            return 'cloud', None, 'cloud browser (the owner asked for the cloud)'
        if prefer:
            want = None if prefer == 'home' else self.named(prefer)
            if lane == 'cloud' and rule['source'] == 'owner':
                raise ValueError('The owner set %s to the cloud browser (/weblane). It opens at home only if the owner changes that: /weblane %s home (or either).' % (named, named))
            # 0.57.7 (Dec 12, ALDI: "open the PC browser and try there" was refused twice because aldi.us was set to the Mac, and the
            # owner's yes in chat had nowhere to go). A home machine the owner names for this browser wins over his standing choice
            # of the other home machine, for this one browser; the rule itself stays. A rule still keeps a site out of the cloud.
            other = pinned if pinned and want and want != pinned else None
            want = want or pinned
            m = self.pick_machine(site, want)
            if not m:
                # 0.38.1: say so when the only machine that could have taken it is one the owner set aside with /homepause.
                idle = [x for x in self.paused() if want is None or x == want]
                if idle and any(m2['online'] for m2 in self.machines() if m2['name'] in idle):
                    raise ValueError('Their %s is set aside right now (/homepause). They can bring it back with /homepause %s off, or ask for the other machine.'
                                     % (' and '.join(self.noun(x) for x in idle), machine_word(idle[0])))
                raise ValueError('The home browser cannot open there. ' + self.offline_text_for(want, 'offer %s.' % ('another machine or the cloud browser' if want else 'the cloud browser')))
            if site and not self.site_ready(m, site):
                # 0.51.14: the vault first (a website with a vault login never reaches this line); signing in by hand is the fallback.
                raise ValueError('%s is not signed in on their %s yet and the owner keeps no vault login for it. Suggest he saves one on the dashboard (Vault > Add login) so the vault can sign in for him; '
                                 'only if he says he will sign in himself, call web_home_signin site=%s%s (a Chrome window opens there; after he sends /homeready %s, open it again).' % (
                    site, self.noun(m), site, ' machine=' + machine_word(m['name']) if len(self.machines()) > 1 else '', site))
            return 'home', m['name'], 'home browser on %s (%s)' % (self.label(m), 'your route for this task: /routeonce' if owner_once else
                'the owner asked for their %s%s' % (self.noun(m), ' for this browser; %s usually runs on their %s (/weblane)' % (named, self.noun(other)) if other else ''))
        if lane == 'cloud':
            return 'cloud', None, 'cloud browser for ' + domain
        if not pinned:
            planned = self.planned(domain, site)
            if planned:
                return planned
        m = self.pick_machine(site, pinned)
        if m and site and not self.site_ready(m, site):
            # pick_machine prefers a machine where the site is signed in, so none that is online has it.
            if home_only:
                raise ValueError('%s is set to %s, but %s is not signed in there yet. Ask them to run /homesignin %s%s, sign in, then /homeready %s.' % (
                    domain, 'their ' + self.noun(pinned) if pinned else 'the home browser', site, site, ' ' + machine_word(m['name']) if len(self.machines()) > 1 else '', site))
            return 'cloud', None, '%s is not signed in on an online home machine yet; using the cloud login' % site
        if m:
            return 'home', m['name'], 'home browser on %s (%s)' % (self.label(m), 'set by them' if rule['source'] == 'owner' else 'default for this kind of site')
        if home_only:
            raise ValueError('%s is set to %s only. %s' % (domain, 'their ' + self.noun(pinned) if pinned else 'the home browser',
                self.offline_text_for(pinned, 'the owner can let it open elsewhere with /weblane %s either.' % domain)))
        return 'cloud', None, 'no home machine is online; cloud browser instead'

    def planned(self, domain, site=None):
        """0.48.0: the learned choice (routes.py) or None to fall through to "where it is signed in", then the machine order.
        Raises when a saved login's usual machine cannot take it and no other machine that is signed in has run it before."""
        if not self.routes or not domain:
            return None
        usual = self.routes.usual(domain)
        if not usual:
            return None
        off = set(self.paused())
        online = {m['name']: m for m in self.machines() if m['online'] and m['name'] not in off}
        um = online.get(usual)
        if um and (not site or self.site_ready(um, site)):
            return 'home', usual, 'home browser on %s (%s)' % (self.label(um), self.routes.explain(domain, usual, self.noun))
        why = ('set aside (/homepause)' if usual in off else 'not signed in there any more' if um else
               'offline' + (' for %d min' % self.why_offline(self.machine(usual))['offline_min'] if self.machine(usual) else ''))
        order = self.machine_order()
        alts = sorted((m for n, m in online.items() if n != usual and (not site or (self.site_ready(m, site) and self.routes.worked_on(domain, n)))),
                      key=lambda m: (order.index(m['name']) if m['name'] in order else len(order), m['name']))
        if alts:
            m = alts[0]
            return 'home', m['name'], 'home browser on %s (your %s usually runs %s but is %s; %s)' % (
                self.label(m), self.noun(usual), domain, why, 'signed in there and worked there before' if site else 'next home machine')
        if site:
            ready_new = [self.noun(n) for n, m in online.items() if n != usual and self.site_ready(m, site)]
            raise ValueError('%s usually runs on their %s, which is %s. %sIt is not opened on a machine where it has never run without the owner: '
                'wait for the %s, or the owner names a machine for this one task (/routeonce %s %s, or they say which machine and you pass browser=).' % (
                site, self.noun(usual), why, ('It is signed in on their %s but has never run there. ' % ' and '.join(ready_new)) if ready_new else '',
                self.noun(usual), domain, machine_word(next(iter(n for n in online if n != usual), 'home'))))
        return None

    def record(self, origin, lane, machine, reason, site=None):
        """0.35.0: remember where the last browser for a website ran and why (/weblane SITE shows it)."""
        host = urllib.parse.urlsplit(origin or '').hostname or ''
        domain = host[4:] if host.startswith('www.') else host
        if not domain:
            return None
        last = self._setting('lane_last', {})
        if not isinstance(last, dict):
            last = {}
        last.pop(domain, None)
        last[domain] = {'lane': lane, 'machine': machine_word(machine) if machine else None, 'reason': str(reason)[:300], 'site': site, 'at': int(self.now())}
        while len(last) > LAST_KEEP:
            last.pop(next(iter(last)))
        self._put('lane_last', last)
        return last[domain]

    def last_decision(self, domain):
        d = (domain or '').lower()
        d = d[4:] if d.startswith('www.') else d
        last = self._setting('lane_last', {})
        return last.get(d) if isinstance(last, dict) else None

    # ---------- 0.37.1: why a machine is offline, and telling the owner when it is back ----------
    def outage_history(self, m):
        return [o for o in (m.get('outages') or []) if isinstance(o, dict) and o.get('kind') in OUTAGE_WORDS]

    # 0.57.0 (C4; Dec 9: the PC went offline in the middle of a practice quiz and the assistant told the owner why, as fact. It
    # could not know: the sentence it was given said "Likely reason: it was asleep", taken from what the PC had reported after
    # EARLIER outages). A machine that is offline cannot say why; it reports the cause with its first check-in when it is back.
    # So the answer now gives what is known (the last check-in, what was using the machine and what happens to it), says that
    # the cause is not known yet, and gives earlier causes as history only.
    def clock(self, ts):
        """A time for the owner, in the server's zone (the container's TZ is the owner's)."""
        t = time.localtime(ts)
        return time.strftime('%I:%M %p', t).lstrip('0') + ('' if time.localtime(self.now())[:3] == t[:3] else time.strftime(' on %b ', t) + str(t.tm_mday))

    def why_offline(self, m):
        """For an offline machine: {'offline_min', 'last_seen', 'cause_known': False, 'likely_reason', 'recovery', 'basis', 'history', 'kind'}.
        likely_reason is what its EARLIER outages were, never a statement about this one (0.57.0)."""
        history = self.outage_history(m)
        minutes = max(1, int(m.get('last_seen_s', 0) // 60))
        base = {'offline_min': minutes, 'last_seen': self.clock(self.now() - m.get('last_seen_s', 0)), 'cause_known': False}
        if history:
            kinds = [o['kind'] for o in history[-3:]]
            kind = max(set(kinds), key=lambda k: (kinds.count(k), kinds[::-1].index(k) * -1))
            reason, recovery = OUTAGE_WORDS[kind]
            same = kinds.count(kind)
            basis = 'from what the %s reported after its last outage%s' % (self.noun(m), '' if len(history) == 1 else 's (%d of the last %d)' % (same, len(kinds)))
            return {**base, 'likely_reason': reason, 'recovery': recovery, 'basis': basis, 'kind': kind,
                    'history': 'For reference only, not a finding about this outage: %s was the cause %s.' % (
                        reason, 'of its last outage' if len(history) == 1 else 'of %d of its last %d outages' % (same, len(kinds)))}
        return {**base, 'kind': None, 'history': '',
                'likely_reason': 'either it is asleep or switched off, or it is on a network that blocks its link to the server (some Wi-Fi networks do)',
                'recovery': 'It reconnects by itself within a minute or so once it is awake and on a network that lets it through.',
                'basis': 'no outage report from it yet (its browser helper is older than 1.2.4)'}

    def using_text(self, m):
        """What was using the machine when it went quiet, and what becomes of it (the broker supplies the list; see Broker.machine_users)."""
        try:
            users = self.users(m.get('name')) if self.users else []
        except Exception:
            users = []
        if not users:
            return 'Nothing of the owner\'s was running on it: no browser was open there.'
        parts = ['%s (%s)' % (u['what'], u['state']) for u in users[:6]]
        return ('What was using it: ' + '; '.join(parts) + ('; and %d more' % (len(users) - 6) if len(users) > 6 else '') + '. Tell the owner this list. '
                'A page that was open is still there if the machine only slept or lost its network, and is gone if it restarted; which one is known when it is back.')

    def offline_text(self, m, offer=''):
        """What the assistant is told when it needs an offline machine. Also arranges the owner's notice for when it is back."""
        m = m if isinstance(m, dict) else (self.machine(m) or {'name': m})
        w = self.why_offline(m)
        self.needed[m.get('name')] = self.now()
        noun = self.noun(m)
        return ('Their %s is offline: it has not reached the server for %d min (last check-in %s). WHY IS NOT KNOWN YET: an offline machine cannot '
                'report, and the %s itself says what happened (asleep, restarted, no network, a network that blocked it) with its first check-in '
                'when it is back. Tell the owner exactly that; do not give a cause as fact and do not guess one. %s%s %s There is nothing to open or '
                'restart on the %s from here: its browser helper runs by itself in the background. Checking again within a minute will not change '
                'this, so do not keep checking. The owner gets a Telegram message from the system as soon as it is back, with the cause it reports; tell them that.%s') % (
                    noun, w['offline_min'], w['last_seen'], noun, (w['history'] + ' ') if w['history'] else
                    'Usual causes, none of them confirmed: ' + w['likely_reason'] + ' (' + w['basis'] + '). ', self.using_text(m), w['recovery'], noun,
                    (' Meanwhile ' + offer) if offer else '')

    def offline_text_for(self, want, offer=''):
        """The same, for 'their Mac' (want) or, with no machine named, every registered machine."""
        ms = [m for m in self.machines() if not m['online'] and (want is None or m['name'] == want)]
        if not ms:
            # 0.59.7: "offline" is said only of a computer that is registered here and silent. This line used to say it of one that was
            # online under another name, and of one that does not exist.
            more = (' Meanwhile ' + offer) if offer else ''
            every = self.machines()
            if want and any(m['name'] == want for m in every):
                return 'Their %s is online but cannot be used for this right now (set aside with /homepause, or it checked in a moment ago). Try once more.%s' % (self.noun(want), more)
            if not every:
                return 'No home computer is added to this server yet. The owner adds one on the dashboard: Machines, Add a computer.' + more
            if want:
                return 'No %s is added to this server. Added here: %s.%s' % (self.noun(want), ', '.join('%s (%s)' % (self.label(m), machine_word(m['name'])) for m in every), more)
            return 'No home machine can take this right now.' + more
        return ' '.join(self.offline_text(m, offer if i == len(ms) - 1 else '') for i, m in enumerate(ms))

    def no_answer_text(self, m, lead=None):
        """A machine that checked in moments ago but did not take a request."""
        self.needed[m.get('name')] = self.now()
        return (lead or 'The %s did not take the request in time. Nothing was changed.') % self.noun(m) + (' It checked in moments ago, so it has probably just gone offline '
                '(asleep, or moved to a network that blocks its link to the server); there is nothing to open or restart on it. Try once more '
                'in a minute; if that fails too, offer the other machine or the cloud browser. The owner gets a Telegram message when it is back.')

    def incident_text(self, m, i):
        """0.56.1 (fix list F25): what the machine's page watch did, in the owner's words."""
        site = ('the %s page' % ' and '.join(i['hosts'])) if i.get('hosts') else 'a page'
        why = {'cpu': 'it had been using %s of the %s\'s processors for over a minute' % ('%d%%' % i['cpu_pct'] if i.get('cpu_pct') else 'too much', self.noun(m)),
               'memory': 'it was holding %.1f GB of memory and still growing' % (i.get('mem_mb', 0) / 1024),
               'hung': 'it had stopped answering for over a minute while working flat out'}[i['why']]
        if i.get('failed') and not i.get('reloaded'):
            then = 'I could not load it again by myself: ask me to open the site again.'
        elif i.get('reloaded'):
            then = 'It is open again on the same address in the same browser, so it should still be signed in.'
        else:
            then = 'What ran away was a part embedded in the page; the page itself is still open. If it looks broken, ask me to open the site again.'
        return ('I stopped %s in the PROCURATOR browser on your %s: %s. %s A step that was running in it at that moment did not finish; '
                'nothing else on the %s was touched.' % (site, self.noun(m), why, then, self.noun(m)))

    def watch_incidents(self, notify, m):
        """Each thing a machine's page watch did is told to the owner once (browser worker 1.7.26 reports the last hour's with every
        check-in). on_incident, when the broker set it, hears about each first: the browser's next read says what happened."""
        out = []
        told = self._setting('incidents_told', [])
        told = [x for x in told if isinstance(x, str)][-200:] if isinstance(told, list) else []
        for i in (m.get('incidents') or [])[:10]:
            if not isinstance(i, dict) or i.get('why') not in ('cpu', 'memory', 'hung') or not isinstance(i.get('id'), str):
                continue
            key = '%s:%s' % (m['name'], i['id'])
            if key in told or self.now() - (i.get('at') or 0) > 3600:
                continue
            told.append(key)
            self._put('incidents_told', told)
            text = self.incident_text(m, i)
            try:
                hook = getattr(self, 'on_incident', None)
                if hook:
                    hook(m, i, text)
            except Exception:
                pass
            try:
                notify(text); out.append(text)
            except Exception:
                pass
        return out

    def watch(self, notify):
        """Called every few seconds by the broker. When a machine the assistant needed comes back, tell the owner (once)."""
        out = []
        for m in self.machines():
            try:
                out += self.watch_incidents(notify, m)        # 0.56.1 (F25)
            except Exception:
                pass
            hook = getattr(self, 'on_asks', None)             # 0.59.15: Chrome's own permission boxes open there
            if hook and m['online'] and m.get('asks'):
                try:
                    hook(m)
                except Exception:
                    pass
            name, online = m['name'], bool(m['online'])
            was, since = self.seen_state.get(name, (online, None))
            if not online and was:
                since = self.now() - m.get('last_seen_s', 0)
            if online and not was and since is not None:
                away = self.now() - since
                asked = self.needed.get(name)
                if asked and self.now() - asked <= BACK_NOTICE_WINDOW_S and away >= BACK_NOTICE_MIN_S:
                    recent = [o for o in self.outage_history(m) if o.get('end', 0) >= since - 120]
                    why = OUTAGE_WORDS[recent[-1]['kind']][0] if recent else None
                    text = 'Your %s is back online after about %d min%s. Tell the assistant to carry on.' % (
                        self.noun(m), max(1, int(away // 60)), (': ' + why) if why else '')
                    try:
                        notify(text); out.append(text)
                    except Exception:
                        pass
                    self.needed.pop(name, None)
                since = None
            self.seen_state[name] = (online, since)
        return out

    def last_seen_text(self):
        ms = self.machines()
        return ', '.join('%s %d min ago' % (m['name'], m['last_seen_s'] // 60) for m in ms) or 'never'

    # ---------- jobs ----------
    def _dirs(self, machine):
        base = self.root / machine
        for sub in ('jobs', 'claims', 'results'):
            (base / sub).mkdir(parents=True, exist_ok=True, mode=0o700)
        self._claims_once(base)
        return base

    CLAIMS_MARK = '.claims-cleared-0.50.1'

    def _claims_once(self, base):
        """0.50.1: until now an answered job kept its claim file while its result file was deleted, so the deploy test's D09 counted
        every answered job as lost (1,428 on the PC, 477 on the Mac on Nov 22: +11 per test run on each machine, the test's own jobs).
        Old claims cannot be told apart, and a claim has no use once its job file is gone, so claims older than an hour are cleared
        once per machine. From here on a claim that stays means a job that got no answer."""
        mark = base / self.CLAIMS_MARK
        if mark.exists():
            return
        cut = time.time() - 3600
        for p in (base / 'claims').glob('*.json'):
            try:
                if p.stat().st_mtime < cut:
                    p.unlink()
            except OSError:
                pass
        try:
            mark.write_text(str(int(time.time())))
        except OSError:
            pass

    @staticmethod
    def _result(path):
        """The PC's answer, or None while it is not (completely) there. 0.20.4: a half-written file is waited for, not an error."""
        try:
            return json.loads(path.read_text()).get('stdout') or ''
        except (OSError, ValueError):
            return None

    def submit(self, machine, op, payload, timeout=70, grace=20):
        """Write the job, wait for its result. Returns (stdout, state) with state ok | withdrawn | lost."""
        base = self._dirs(machine)
        jid = uuid.uuid4().hex[:24]
        job = {'id': jid, 'op': op, 'created_at': int(self.now() * 1000), **payload}
        tmp = base / 'jobs' / (jid + '.tmp')
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as f:
            json.dump(job, f)
        os.replace(tmp, base / 'jobs' / (jid + '.json'))
        result = base / 'results' / (jid + '.json')
        claim = base / 'claims' / (jid + '.json')
        answered = False
        try:
            end = self.now() + timeout
            while self.now() < end:
                got = self._result(result) if result.exists() else None
                if got is not None:
                    answered = True
                    return got, 'ok'
                self.sleep(self.poll)
            # Not claimed yet: withdraw it so it can never run late (the relay claims with an exclusive create too).
            try:
                fd = os.open(claim, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                os.write(fd, b'{"by":"broker-withdrawn"}')
                os.close(fd)
                return '', 'withdrawn'
            except FileExistsError:
                pass
            end = self.now() + grace
            while self.now() < end:
                got = self._result(result) if result.exists() else None
                if got is not None:
                    answered = True
                    return got, 'ok'
                self.sleep(self.poll)
            return '', 'lost'
        finally:
            # 0.50.1: an answered job leaves nothing behind. A lost job keeps its claim (the deploy test's D09 counts those);
            # a withdrawn one keeps its "broker-withdrawn" marker.
            for p in (base / 'jobs' / (jid + '.json'), result) + ((claim,) if answered else ()):
                try:
                    p.unlink()
                except OSError:
                    pass

    def withdraw_jobs(self, op):
        """At start-up only: jobs of this kind the process before left behind. submit() withdraws a job nobody took, but a process that died
        could not, and the relay would hand it to the computer whenever that comes online: hours later, with nobody waiting for the
        answer. Claimed here first, it can never run; one that was already taken is left to end. Their files go: they hold the content."""
        n = 0
        for f in self.root.glob('*/jobs/*.json'):
            try:
                if json.loads(f.read_text()).get('op') != op:
                    continue
                claim = f.parent.parent / 'claims' / f.name
                try:
                    fd = os.open(claim, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                    os.write(fd, b'{"by":"broker-withdrawn"}')
                    os.close(fd)
                    n += 1
                except FileExistsError:
                    pass
                f.unlink(missing_ok=True)
                (f.parent.parent / 'results' / f.name).unlink(missing_ok=True)
            except (OSError, ValueError, AttributeError):
                continue
        return n

    @staticmethod
    def parts(provider_id):
        m = re.fullmatch(r'home:([a-z0-9-]{1,20}):([a-f0-9]{16})', provider_id or '')
        if not m:
            raise ValueError('Not a home browser.')
        return m.group(1), m.group(2)

    def profile_for(self, s):
        pin = self.pinned(s.get('id')) if self.pinned else None
        if pin:
            return pin
        host = urllib.parse.urlsplit(s.get('origin') or '').hostname or 'default'
        machine = self.parts(s['provider_id'])[0] if str(s.get('provider_id') or '').startswith('home:') else None
        return self.home_profile(s.get('site_login'), machine, host[4:] if host.startswith('www.') else host)

    def opened(self):
        """0.59.14: banks and payment sites the owner opened (/sitepolicy). A computer refuses them by itself unless the job names them."""
        try:
            import site_policy
            rules = self.b.site_rules()
            names = [d for d in site_policy.FINANCE if site_policy.policy(d, rules)['mode'] != 'never']
        except Exception:
            names = []
        return {'opened_sites': names} if names else {}

    def start(self, machine, session_id, profile, url=None):
        from broker import CreationRejected
        # Remember when it started: until the PC's next heartbeat lists it, its absence there proves nothing.
        self.started[session_id] = self.now() * 1000
        out, state = self.submit(machine, 'start', {'session_id': session_id, 'profile': profile, 'url': url, **self.opened()}, timeout=45)
        try:
            r = json.loads(out.strip().splitlines()[-1]) if out.strip() else {}
        except ValueError:
            r = {}
        if state == 'withdrawn':
            # 0.19.1 (Nov 6 QA): the PC never took the job, so nothing started: a clean failure, not "uncertain".
            raise CreationRejected(self.no_answer_text(self.machine(machine) or {'name': machine}, 'The %s did not pick up the request; nothing was started.'))
        if state == 'ok' and not r.get('ok'):
            raise CreationRejected('The home browser refused to start: %s' % str(r.get('error') or 'no reason given')[:200])
        if state != 'ok':
            raise RuntimeError('home browser start unconfirmed (the PC took the job but did not answer)')
        return {'id': 'home:%s:%s' % (machine, session_id)}

    def run(self, s, operation, **kwargs):
        from broker import driver_result
        cap = kwargs.pop('_wait', None)   # 0.55.0: a retry's shorter wait (broker CALL_BUDGET); never sent to the PC
        machine, sid = self.parts(s['provider_id'])
        payload = {'operation': operation, 'practice': bool(s['practice']), 'url': s['url'], 'origin': s['origin'],
                   **({'site_domain': s['site_domain']} if s.get('site_domain') else {}), **({'tab': s['tab']} if s.get('tab') else {}), **self.opened(), **kwargs}
        if operation == 'act':
            steps = []
            for st in kwargs.get('steps') or []:
                if st.get('kind') == 'upload' and st.get('file_path'):
                    st = {**st, 'file_b64': base64.b64encode(Path(st['file_path']).read_bytes()).decode()}
                steps.append(st)
            payload['steps'] = steps
        # 0.48.0 (Nov 22, Aldi on the PC): a click gives the home machine's driver up to 68 s, and its answer then travels back
        # through the relay with the page trace (tracing on). Two approved clicks that worked came back "unconfirmed" because
        # the wait ended at 70 + 20 s. Steps now wait ACT_WAIT_S (+ grace) before anything is called unconfirmed; reads keep 70.
        wait, grace = (ACT_WAIT_S, ACT_GRACE_S) if operation == 'act' else (70, 20)
        if cap and operation != 'act':
            wait, grace = min(wait, max(5, int(cap) - 5)), 5
        out, state = self.submit(machine, 'driver', {'session_id': sid, 'profile': self.profile_for(s), 'input': payload}, timeout=wait, grace=grace)
        n = len(kwargs.get('steps', []))
        if state == 'withdrawn':
            # The PC never took it: nothing happened on the page.
            return {'ok': False, 'kind': 'not_dispatched', 'error_stage': 'connect', 'error_type': 'home_offline'} if operation == 'act' else {'ok': False, 'kind': 'home_offline'}
        return driver_result(out, operation, n, timed_out=state == 'lost')

    def inspect(self, provider_id):
        machine, sid = self.parts(provider_id)
        m = next((x for x in self.machines() if x['name'] == machine), None)
        if not m:
            return {'id': provider_id, 'status': 'COMPLETED'}   # the machine was removed: nothing can be running there
        if not m['online']:
            # Offline for a while (30 min): its browser cannot be driven any more; free the slot. Shorter: unknown, left as is.
            if m.get('last_seen_s', 0) > OFFLINE_GIVE_UP_S:
                return {'id': provider_id, 'status': 'COMPLETED'}
            raise TimeoutError('home browser offline')
        if sid in (m.get('sessions') or []):
            return {'id': provider_id, 'status': 'RUNNING'}
        if (m.get('seen_at') or 0) <= self.started.get(sid, 0):
            raise TimeoutError('no heartbeat from the PC since this browser started')   # unknown: left as it is
        return {'id': provider_id, 'status': 'COMPLETED'}

    def close(self, provider_id):
        machine, sid = self.parts(provider_id)
        self.submit(machine, 'close', {'session_id': sid}, timeout=15, grace=5)
        return {}

    def signin(self, site, url, machine=None):
        want = self.named(machine) if machine else None
        m = self.pick_machine(None, want)
        if not m:
            raise ValueError(self.offline_text_for(want))
        profile = SHARED_PROFILE if self.profile_mode() == 'shared' else profile_name(site)
        out, state = self.submit(m['name'], 'signin', {'profile': profile, 'url': url, **self.opened()}, timeout=45)
        if state != 'ok':
            raise ValueError(self.no_answer_text(m))
        self.signing[site] = (self.now(), profile, m['name'])
        return {'machine': m['name'], 'machine_word': machine_word(m['name']), 'label': self.label(m), 'profile': profile,
                'headed': m.get('headed'), 'shared': profile == SHARED_PROFILE, 'several': len(self.machines()) > 1}

    def mark_ready(self, site, ready=True, machine=None):
        """/homeready SITE [mac|pc]. Without a machine: the one where the sign-in window for this site was opened, else the first online."""
        want = self.named(machine) if machine else (tuple(self.signing.get(site) or ()) + (None, None, None))[2]
        m = self.pick_machine(None, want)
        if not m:
            raise ValueError(self.offline_text_for(want))
        if self.profile_mode() == 'shared':
            # The machine closes the sign-in window; which sites are signed in to the shared profile is kept here, per machine.
            out, state = self.submit(m['name'], 'profile', {'profile': SHARED_PROFILE, 'ready': True}, timeout=30)
            if state != 'ok':
                raise ValueError(self.no_answer_text(m))
            done = self.shared_ready(m['name'])
            (done.add if ready else done.discard)(site)
            self._put_ready(m['name'], done)
            if not ready and self._legacy_ready(m, site):
                self.submit(m['name'], 'profile', {'profile': profile_name(site), 'ready': False}, timeout=30)
            profile = SHARED_PROFILE
        else:
            out, state = self.submit(m['name'], 'profile', {'profile': profile_name(site), 'ready': bool(ready)}, timeout=30)
            if state != 'ok':
                raise ValueError(self.no_answer_text(m))
            profile = profile_name(site)
            # 0.59.2: signed in to its own profile, it keeps it when the owner goes back to /homeprofile shared. It used to fall back to
            # the shared profile, so a second Outlook account set up this way showed the first one again.
            done = self.shared_ready(m['name'])
            if ready and site in done:
                done.discard(site)
                self._put_ready(m['name'], done)
        self.signing.pop(site, None)
        return {'machine': m['name'], 'machine_word': machine_word(m['name']), 'label': self.label(m), 'site': site, 'profile': profile, 'ready': bool(ready)}

DRIVER_PROTO = 38   # 0.56.6: 38 asks driver 0.46.2 for the length and fingerprint of a long box (value_len, value_sha256)
# 0.59.0 (speed S3): 39 also asks driver 0.48.0 to say when a read was taken while the page still waited for its own data (pending)
# 0.59.14: 40 also asks driver 0.50.0 for Chrome's own account box (chrome_box)
# 0.59.15: 41 also asks driver 0.51.0 for Chrome's own permission boxes (chrome_ask)
DRIVER_PROTO = 41
PROTO_OPERATIONS = ('init', 'snapshot', 'act', 'look')
READ_OPERATIONS = ('snapshot', 'look', 'point', 'frame', 'screenshot')   # driver operations that only read the page


class LaneProvider:
    """Wraps the cloud provider: sessions whose provider id starts with home: go to the PC, everything else to Browserbase."""
    def __init__(self, inner, lanes):
        object.__setattr__(self, 'inner', inner)
        object.__setattr__(self, 'lanes', lanes)

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def __setattr__(self, name, value):
        setattr(self.inner, name, value)

    def run(self, session, operation, **kwargs):
        # 0.37.0: tell the driver which reading features this server understands. A driver sends the fields added since
        # 0.36.0 (panels, overlays, field hints, text_find, its version) only when asked, so a home machine with a newer
        # or an older driver than the server still agrees with it on what an approved page was. Sent with every operation
        # that reads the page for the assistant (the same set, so a read, a look and a step all describe one page alike);
        # the owner's private sign-in operations are left exactly as they were.
        if operation in PROTO_OPERATIONS:
            kwargs.setdefault('proto', DRIVER_PROTO)
        relaxed = getattr(self.lanes, 'relaxed', None)                  # 0.54.2: the owner's /webrelaxed switch, to the driver
        if callable(relaxed):
            try:
                if relaxed():
                    kwargs['relaxed'] = True
            except Exception:
                pass
        # 0.57.8: a site the owner keeps on the narrow layout gets it with EVERY operation, from this one place, so a read, a picture
        # and a step see the page alike. (It was added to stop the page being resized and does not: the narrow layout ends with each
        # operation's own connection; see Broker.NARROW_TRIALS, 0.57.9.) A caller that names a layout itself is left alone.
        layout = getattr(self.lanes, 'layout', None)
        if callable(layout) and 'viewport' not in kwargs:
            try:
                named = layout(session)
                if named:
                    kwargs['viewport'] = named
            except Exception:
                pass
        if operation not in READ_OPERATIONS:
            # Anything that can change a page (a step, a navigation, the owner's taps) drops page text kept for extraction.
            hook = getattr(self, 'page_changed', None)
            if callable(hook):
                try:
                    hook(session)
                except Exception:
                    pass
        began = time.monotonic()      # 0.57.9: every operation is timed here, relay and driver included (Broker.op_done)
        try:
            if str(session.get('provider_id') or '').startswith('home:'):
                out = self.lanes.run(session, operation, **kwargs)
            else:
                out = self.inner.run(session, operation, **kwargs)
            watch = getattr(self.lanes, 'op_result', None)       # 0.58.5 (A2): a locked Mac (Broker.lock_watch)
            if callable(watch):
                try:
                    watch(session, operation, out)
                except Exception:
                    pass
            return out
        finally:
            done = getattr(self.lanes, 'op_done', None)
            if callable(done):
                try:
                    done(session, operation, time.monotonic() - began)
                except Exception:
                    pass

    def inspect(self, identifier):
        if str(identifier or '').startswith('home:'):
            return self.lanes.inspect(identifier)
        return self.inner.inspect(identifier)

    def close(self, identifier):
        if str(identifier or '').startswith('home:'):
            return self.lanes.close(identifier)
        return self.inner.close(identifier)

    def api(self, method, path, *args, **kwargs):
        if 'sessions/home:' in str(path):
            where = Lanes.noun(str(path).split('sessions/home:', 1)[1].split(':', 1)[0])
            raise ValueError('This browser runs on the %s at home: there is no web live view. Use the %s itself (or remote desktop to it); the Chrome window is titled with the site.' % (where, where))
        return self.inner.api(method, path, *args, **kwargs)
