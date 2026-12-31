"""Routines (0.57.0): a low-stakes workflow the owner approved card by card is learned, and later runs with fewer cards.

Why (Dec 9, a 15-question practice quiz): fifteen cards that differed only in the question number, each for the same press on
the same kind of page. The owner: "learn from a previous task and then implement it with less approval cards since it has
been done (obviously this only applies for non high stakes workflows like practice quizzes)".

What a routine is: the owner's standing permission for ONE action on ONE kind of page of ONE website: this button (its label,
its kind, the class the broker gives it), on pages whose address has this shape, in a form that holds only these kinds of
fields. It is learned from approvals the owner already gave, offered only after a clean run, granted only by the owner with a
passkey, and matched in this file, in code. The model can neither create one nor decide that one applies.

The life of a routine
  learn    While Routines is on and the site is on the owner's list, each decision on a card (approved, declined) is kept as a
           trace: where, which control, which kinds of fields, how it ended. Never page text, a question, an answer or a typed value.
  offer    A browser that has gone quiet is looked at once: the same action approved `offer_after` times, unchanged, nothing
           declined, nothing unconfirmed, no bot check or sign-in on the way. The owner gets one message with a dashboard link.
  grant    On the dashboard, with a passkey. Level 1: the first matching action of a run still comes as a card, and approving it
           starts the run. Level 2: a run starts by itself, with a notice. Limits: presses per run, runs per day, machines, expiry.
  run      For each action that would get a card, decide() compares it with the grant (CHECKS below). All pass: it runs with no
           card and is written to the run's receipt. Anything else: the ordinary card. Two misses, a site error, a sign-in page
           or a bot check send the rest of the run back to cards. A declined routine card pauses the routine.
  receipt  The owner has one progress line, edited in place, and one receipt at the end that lists every press that ran without
           a card. Every such press is also in the activity log with the routine's version and the result of each check.

What can never be a routine is in NEVER below. It is code, not a setting.

Scope of this first version: actions in the owner's chat (not inside a /webtask, whose final step keeps its card; not for a
browser a background task holds), one step at a time: a click on a button or link, a click on a radio or tick box, or a choice
in a list. Typing is never part of a routine.
"""
import hashlib
import json
import re
import time
import urllib.parse
import uuid

DEFAULTS = {'enabled': False, 'offer_after': 3, 'default_level': 1, 'expiry_days': 30, 'presses_per_run': 40, 'runs_per_day': 5,
            'attended_only': True, 'machines': 'all', 'sites': []}
LIMITS = {'offer_after': (2, 20), 'default_level': (1, 2), 'expiry_days': (1, 90), 'presses_per_run': (1, 200), 'runs_per_day': (1, 50)}
ELIGIBLE = ('final', 'commit', 'neutral', 'navigate')
CARDED = ('final', 'commit')              # classes that always get a card without a routine
FIELD_CLICKS = ('radio', 'checkbox')
OFFER_IDLE_S = 120                        # a browser quiet for this long is looked at for an offer
RUN_IDLE_S = 600                          # a run with no press for this long is over
OFFER_AGAIN_DAYS = 30                     # a declined offer is not made again for this long
STEPS_KEPT_S = 48 * 3600
KEPT_DAYS = 400                           # traces, runs and receipts, as for task records
MISSES_TO_BRAKE = 2
DOMAIN = re.compile(r'^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$')
NAME = re.compile(r'^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$')
ID = re.compile(r'^[a-f0-9]{16}$')

# ------------------------------------------------------------------------------------------------ what can never be a routine
# By what the control says. Checked on the pressed control's label, its described-by text, the page title and the labels of
# the form's fields, when a routine is offered and again at every press. A word here keeps the ordinary card; it never blocks
# the action itself.
NEVER_WORDS = [
    ('money', r'\b(pay(?:ment|ments)?|purchase|buy(?: now)?|place (?:my |your )?order|check ?out|subscribe|subscription|start (?:my |your )?(?:free )?trial|free trial|upgrade|donate|donation|tip|bid|transfer|withdraw(?:al)?|deposit|refund|invoice|billing|add to (?:cart|bag|basket))\b'),
    ('sending to other people', r'\b(send|post|publish|reply|share|invite|message|e-?mail|tweet|comment|forward|submit (?:an? |my |your )?(?:application|request|claim|report|ticket|review|referral|order|payment)|apply(?: now)?)\b'),
    ('signing in', r'\b(sign ?in|log ?in|login|sign ?up|register|create (?:an? )?account|password|passcode|verify|verification|one-time code|authenticat\w*)\b'),
    ('deleting or cancelling', r'\b(delete|remove|cancel|close (?:my |your )?account|unsubscribe|deactivate|erase|discard|clear all|reset|withdraw)\b'),
    ('account and security settings', r'\b(settings|preferences|security|two-factor|2fa|recovery|change (?:my |your )?(?:e-?mail|phone|address|name)|profile)\b'),
    ('uploads', r'\b(upload|attach(?:ment)?|choose file|browse files?)\b'),
    ('signatures, attestations and credit', r'\b(sign(?:ature)?|e-?sign|attest\w*|certif\w*|i agree|agree (?:and|&)|accept (?:the )?terms|consent|authori[sz]e|acknowledge|claim|cme|moc|credits?|finish (?:the )?(?:quiz|exam|test|assessment)|(?:submit|end|finish|complete|grade) (?:the |my |your )?(?:quiz|exam|test|assessment|session|attempt)|final answer)\b'),
    ('legal and official filings', r'\b(file|filing|petition|affidavit|notari[sz]e|tax return|e-?file)\b'),
    ('records other people rely on', r'\b(time ?sheet|time ?card|duty hours?|clock (?:in|out)|punch (?:in|out)|attendance|log hours|approve|sign off|evaluation|grade(?:s|book)?)\b'),
]
NEVER_WORDS = [(why, re.compile(rx, re.I)) for why, rx in NEVER_WORDS]
SENSITIVE_FIELD = re.compile(r'(?i)\b(card ?(?:number|no)|cvv|cvc|security code|expir\w*|routing|account (?:number|no)|iban|ssn|social security|tax ?id|date of birth|dob|passport|driver.?s licen[sc]e|pin)\b')
SENSITIVE_TYPES = ('password', 'file')
SIGNIN_PATH = re.compile(r'(?i)/(?:log-?in|sign-?in|signon|auth(?:orize)?|sso|oauth2?|session/new|mfa|verify)\b')

# By the website. An owner cannot put these on the list.
NEVER_SITES = [
    ('a health portal', ('mychart', 'patientportal', 'patient-portal', 'followmyhealth', 'myhealth', 'healthelife', 'athenahealth.com', 'healow.com',
                         'nextmd.com', 'yourhealthfile.com', 'acmelab.example', 'questdiagnostics.com', 'cvs.com', 'walgreens.com')),
    ('timekeeping, payroll or a record your employer or school relies on', ('medhub.com', 'workday.com', 'myworkday.com', 'adp.com', 'ukg.com', 'kronos.com',
                         'paycom.com', 'paylocity.com', 'gusto.com', 'bamboohr.com', 'successfactors.com', 'canvas.instructure.com', 'blackboard.com')),
    ('signing documents', ('docusign.com', 'docusign.net', 'adobesign.com', 'echosign.com', 'hellosign.com', 'dropboxsign.com', 'pandadoc.com')),
    ('mail and messaging', ('mail.google.com', 'outlook.live.com', 'outlook.office.com', 'outlook.office365.com', 'mail.yahoo.com', 'mail.aol.com', 'icloud.com',
                            'slack.com', 'teams.microsoft.com', 'web.whatsapp.com', 'web.telegram.org', 'discord.com')),
    ('taxes', ('turbotax.intuit.com', 'hrblock.com', 'freetaxusa.com', 'taxact.com')),
]
NEVER_TLDS = ('.gov', '.mil', '.gov.uk', '.gc.ca', '.gov.au')

CHECKS = ('page', 'control', 'fields', 'form', 'protections', 'clean page', 'limits', 'sure')
CHECK_WORDS = {
    'page': 'the same website and the same kind of page',
    'control': 'the same control, with the class the broker gives it today',
    'fields': 'only the kinds of fields the routine was learned with',
    'form': 'no button in the form that was not there when it was learned',
    'protections': 'nothing on the never list (money, sending, sign-in, deleting, uploads, attestations and the rest)',
    'clean page': 'no error on the page and nothing addressed to an assistant',
    'limits': 'switched on, not expired, on an allowed machine and website, in a browser you are using',
    'sure': 'the assistant did not mark the step as unsure',
}


def space(v):
    return ' '.join(str(v or '').split())


def norm_label(v):
    return space(v).lower()[:80]


def short_hash(v):
    return hashlib.sha256(str(v).encode()).hexdigest()[:10]


def origin_of(u):
    try:
        x = urllib.parse.urlsplit(str(u or ''))
        if x.scheme not in ('http', 'https') or not x.hostname:
            return ''
        return (x.scheme + '://' + x.hostname + (':' + str(x.port) if x.port else '')).lower()
    except ValueError:
        return ''


def host_of(u):
    try:
        return (urllib.parse.urlsplit(str(u or '')).hostname or '').lower()
    except ValueError:
        return ''


_SEG_ID = re.compile(r'^(?:\d+|[0-9a-f]{8,}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|(?=[A-Za-z0-9_-]*\d)[A-Za-z0-9_-]{10,})$', re.I)


def path_pattern(u):
    """The shape of an address's path: numbers and ids become {n}. /quizzes/635085/questions/13 -> /quizzes/{n}/questions/{n}.
    The query string and the fragment are not part of it."""
    try:
        path = urllib.parse.urlsplit(str(u or '')).path or '/'
    except ValueError:
        return '/'
    out = ['{n}' if _SEG_ID.match(seg) else seg.lower()[:60] for seg in path.split('/')[:14]]
    return '/'.join(out).rstrip('/') or '/'


def never_word(*texts):
    """(category, the words found) for the first never-list hit in these texts, else None."""
    for t in texts:
        s = space(t)
        if not s:
            continue
        for why, rx in NEVER_WORDS:
            m = rx.search(s)
            if m:
                return why, m.group(0)
    return None


def never_site(domain, broker=None):
    """Why this website can never have a routine, or None."""
    d = str(domain or '').lower().strip('.')
    if not DOMAIN.fullmatch(d):
        return 'that is not a website name (for example: quiz.example.org)'
    if any(d.endswith(t) for t in NEVER_TLDS):
        return 'government and official sites never have routines'
    for why, names in NEVER_SITES:
        for n in names:
            if d == n or d.endswith('.' + n) or ('.' not in n and n in d):
                return 'it is %s' % why
    try:
        import site_policy
        if site_policy.match(d, site_policy.FINANCE):
            return 'it is a bank, a brokerage or a payment app'
    except Exception:
        pass
    if broker is not None:
        try:
            rule = broker.site_rule('https://' + d + '/')
            if rule and rule.get('mode') in ('never', 'read_only'):
                return 'the assistant %s on it (/sitepolicy)' % ('never browses' if rule['mode'] == 'never' else 'only reads')
        except Exception:
            pass
        try:
            if broker.health_site('https://' + d + '/'):
                return 'it is one of your health sites'
        except Exception:
            pass
    return None


def is_button(c):
    return (c.get('tag') == 'button' or (c.get('tag') == 'input' and (c.get('type') or '') in ('submit', 'button', 'image', 'reset'))
            or (c.get('role') or '') == 'button')


def field_kind(c):
    return (c.get('type') or c.get('tag') or '').lower()[:20]


def view(snap, prepared):
    """What a routine needs from the page read a plan was prepared on, with no page content in it: the kinds of fields on the
    page, the kinds that hold something, whether any field is one a routine never touches, and fingerprints of the labels of
    the buttons that share the pressed control's form. Stored on the plan as routine_view."""
    controls = [c for c in (snap.get('controls') or []) if isinstance(c, dict)]
    fields = [c for c in controls if c.get('tag') in ('input', 'textarea', 'select') and (c.get('type') or '') != 'hidden' and not is_button(c)]
    filled = [c for c in fields if (c.get('checked') if field_kind(c) in FIELD_CLICKS else space(c.get('value')))]
    # A radio's or a tick box's label is an option (content: an answer, a choice), not the name of a field: only the labels of
    # fields a person types into or picks from say what a form is about.
    named = [c for c in fields if field_kind(c) not in FIELD_CLICKS]
    sensitive = (any(field_kind(c) in SENSITIVE_TYPES or c.get('value') == '[manual entry only]' for c in fields)
                 or any(SENSITIVE_FIELD.search(space(c.get('label')) + ' ' + space(c.get('name'))) for c in named))
    step = next((e for e in prepared or [] if e.get('control')), None)
    form = (step or {}).get('control', {}).get('form_action') or ''
    buttons = sorted({short_hash(norm_label(c.get('label'))) for c in controls if form and is_button(c) and (c.get('form_action') or '') == form and norm_label(c.get('label'))})
    labels = ' '.join(space(c.get('label'))[:60] for c in named[:40])
    hit = never_word(labels)
    return {'fields': sorted({field_kind(c) for c in fields}), 'filled': sorted({field_kind(c) for c in filled}), 'sensitive': bool(sensitive),
            'buttons': buttons[:40], **({'field_words': hit[0]} if hit else {})}


def signature(plan):
    """(signature, key, None) for a plan a routine could cover, else (None, None, why not). The signature holds where and what:
    the website, the shape of the page's address, and the one control (its label, or for a radio, tick box or list only its
    kind). Nothing a person typed or chose is in it."""
    steps = plan.get('steps') or []
    if plan.get('purchase'):
        return None, None, 'a purchase'
    if plan.get('health'):
        return None, None, 'a health portal'
    if plan.get('repeat_of'):
        return None, None, 'a second press'
    if len(steps) != 1:
        return None, None, 'more than one step'
    st = steps[0]
    if st.get('at') or st.get('press') or st.get('to'):      # 0.60.0: a place on a picture is named by the assistant, not by the page; a double or right click is another act
        return None, None, 'a place on a picture or a gesture'
    kind, c = st.get('kind'), st.get('control') or {}
    cls = (st.get('target_class') or {}).get('class') or ('neutral' if kind == 'select' else None)
    if kind not in ('click', 'select') or not c:
        return None, None, 'not a press on a listed control'
    if cls not in ELIGIBLE:
        return None, None, 'a protected step'
    if not isinstance(plan.get('routine_view'), dict):
        return None, None, 'prepared before Routines'
    origin = origin_of(plan.get('url'))
    if not origin:
        return None, None, 'no website'
    fk = field_kind(c)
    as_field = (kind == 'select') or (c.get('tag') == 'input' and fk in FIELD_CLICKS)
    label = '' if as_field else norm_label(c.get('label'))
    if not as_field and not label:
        return None, None, 'a control with no label'
    form = c.get('form_action') or ''
    sig = {'origin': origin, 'path': path_pattern(plan.get('url')), 'kind': kind, 'label': label, 'field': ('select' if kind == 'select' else fk) if as_field else '',
           'tag': str(c.get('tag') or '')[:20], 'type': '' if as_field else fk, 'role': str(c.get('role') or '')[:20], 'class': cls,
           'form': (origin_of(form) + path_pattern(form)) if form else ''}
    key = hashlib.sha256(json.dumps(sig, sort_keys=True).encode()).hexdigest()[:16]
    return sig, key, None


def protections(plan, sig):
    """Never-list reasons for this action as it stands now (an empty list: none)."""
    out = []
    st = (plan.get('steps') or [{}])[0]
    c = st.get('control') or {}
    v = plan.get('routine_view') or {}
    if plan.get('purchase'):
        out.append('it is a purchase')
    if plan.get('health'):
        out.append('it is on a health portal')
    if v.get('sensitive'):
        out.append('the page has a password, upload or account-number field')
    if v.get('field_words'):
        out.append('a field on the page is about %s' % v['field_words'])
    # the label of a radio, a tick box or a list is content (an option), so only a button's or a link's own words are read
    hit = never_word('' if sig.get('field') else c.get('label'), '' if sig.get('field') else c.get('described'), plan.get('title'))
    if hit:
        out.append('"%s" is about %s' % (hit[1], hit[0]))
    form = c.get('form_action') or ''
    if form and origin_of(form) and origin_of(form) != sig['origin']:
        out.append('the form sends to another website')
    if c.get('href') and origin_of(c.get('href')) and origin_of(c.get('href')) != sig['origin']:
        out.append('the link leaves the website')
    if SIGNIN_PATH.search(urllib.parse.urlsplit(str(plan.get('url') or '')).path or ''):
        out.append('it is a sign-in page')
    return out


def describe(sig):
    """One line a person can check: what the routine presses and where."""
    what = ('choose in a list' if sig.get('field') == 'select' else 'tick a box' if sig.get('field') == 'checkbox' else 'pick an option (radio button)') if sig.get('field') \
        else 'press "%s"' % sig.get('label', '')
    return '%s on %s, on pages like %s' % (what, host_of(sig.get('origin')), sig.get('path') or '/')


def slug(sig):
    base = host_of(sig.get('origin')).split('.')
    site = base[-2] if len(base) >= 2 else (base[0] if base else 'site')
    if len(base) >= 3 and base[0] not in ('www', 'app', 'my'):
        site = base[0]
    what = re.sub(r'[^a-z0-9]+', '-', sig.get('label') or sig.get('field') or 'press').strip('-')[:24].strip('-') or 'press'
    return (re.sub(r'[^a-z0-9]+', '-', site).strip('-')[:14] + '-' + what)[:40].strip('-')


class RoutineError(ValueError):
    pass


class NeedsPasskey(RoutineError):
    pass


class Routines:
    def __init__(self, broker, now=time.time, public=None):
        self.b, self.now = broker, now
        self._public = public
        self._scanned = 0.0
        with self.b.db() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS routines(id TEXT PRIMARY KEY,name TEXT UNIQUE,sig_key TEXT,sig TEXT,fields TEXT,buttons TEXT,level INTEGER,presses_per_run INTEGER,
                runs_per_day INTEGER,machines TEXT,expires REAL,status TEXT,paused_reason TEXT,version INTEGER,created REAL,updated REAL,hints TEXT,offer_id TEXT);
            CREATE TABLE IF NOT EXISTS routine_versions(routine_id TEXT,version INTEGER,at REAL,change TEXT,by TEXT,state TEXT);
            CREATE TABLE IF NOT EXISTS routine_traces(id INTEGER PRIMARY KEY AUTOINCREMENT,session_id TEXT,at REAL,sig_key TEXT,sig TEXT,fields TEXT,buttons TEXT,decision TEXT,
                result TEXT,plan_id TEXT,lane TEXT,offered INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS routine_steps(id INTEGER PRIMARY KEY AUTOINCREMENT,session_id TEXT,at REAL,origin TEXT,path TEXT,page TEXT,kind TEXT,field TEXT,cls TEXT,label TEXT,carded INTEGER);
            CREATE TABLE IF NOT EXISTS routine_signals(id INTEGER PRIMARY KEY AUTOINCREMENT,session_id TEXT,at REAL,kind TEXT);
            CREATE TABLE IF NOT EXISTS routine_offers(id TEXT PRIMARY KEY,sig_key TEXT,sig TEXT,fields TEXT,buttons TEXT,session_id TEXT,count INTEGER,created REAL,status TEXT,lane TEXT,hints TEXT);
            CREATE TABLE IF NOT EXISTS routine_runs(id TEXT PRIMARY KEY,routine_id TEXT,version INTEGER,session_id TEXT,lane TEXT,started REAL,started_by TEXT,last_at REAL,presses INTEGER,
                misses INTEGER,status TEXT,ended REAL,end_reason TEXT,message_id TEXT,last_note TEXT,hinted INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS routine_actions(id INTEGER PRIMARY KEY AUTOINCREMENT,run_id TEXT,plan_id TEXT,plan_hash TEXT,at REAL,title TEXT,label TEXT,result TEXT,checks TEXT,
                page_fp TEXT,shown TEXT,note TEXT);
            CREATE TABLE IF NOT EXISTS routine_pending(plan_id TEXT PRIMARY KEY,routine_id TEXT,at REAL);
            CREATE TABLE IF NOT EXISTS routine_audit(id INTEGER PRIMARY KEY AUTOINCREMENT,at REAL,what TEXT,by TEXT,detail TEXT);
            CREATE INDEX IF NOT EXISTS routine_traces_session ON routine_traces(session_id,at);
            CREATE INDEX IF NOT EXISTS routine_runs_session ON routine_runs(session_id,status);''')

    # ------------------------------------------------------------------------------------------------ settings
    def settings(self):
        raw = self.b.owner_json('routines', {})
        out = dict(DEFAULTS)
        if isinstance(raw, dict):
            for k in DEFAULTS:
                if k in raw:
                    out[k] = raw[k]
        out['sites'] = [s for s in (out.get('sites') or []) if isinstance(s, dict) and DOMAIN.fullmatch(str(s.get('domain') or ''))]
        out['attended_only'] = True        # this version has no unattended runs
        return out

    def _save_settings(self, s):
        self.b.set_owner_json('routines', {k: s[k] for k in DEFAULTS})

    def public(self):
        if self._public:
            return self._public
        try:
            import owner_config
            return owner_config.public_base() + '/assistant/dashboard'
        except Exception:
            return ''

    def audit(self, what, by, detail=None):
        with self.b.db() as db:
            db.execute('INSERT INTO routine_audit(at,what,by,detail) VALUES(?,?,?,?)', (self.now(), str(what)[:60], str(by or 'owner')[:60], json.dumps(detail or {})[:2000]))

    def site_entry(self, url, st=None):
        """The owner's list entry covering this address (the same host or a sub-host, and one of its path prefixes when it names any)."""
        h = host_of(url)
        try:
            path = urllib.parse.urlsplit(str(url or '')).path or '/'
        except ValueError:
            return None
        for s in (st or self.settings())['sites']:
            d = s['domain']
            if h == d or h.endswith('.' + d):
                paths = [p for p in (s.get('paths') or []) if isinstance(p, str) and p.startswith('/')]
                if not paths or any(path.startswith(p) for p in paths):
                    return s
        return None

    def learning(self, url):
        st = self.settings()
        return bool(st['enabled'] and self.site_entry(url, st))

    # ------------------------------------------------------------------------------------------------ learning
    def lane(self, s):
        try:
            return self.b.lane_of_provider((s or {}).get('provider_id'))
        except Exception:
            return 'cloud'

    def trace(self, p, plan, decision, result=None, s=None):
        """A decision on a card: 'approved' (with how it ended) or 'declined'. Kept only while Routines is on and the website is on
        the owner's list, and only for an action a routine could cover."""
        try:
            if p.get('task_id') or not self.learning(plan.get('url')):
                return None
            sig, key, _ = signature(plan)
            if not sig:
                return None
            v = plan['routine_view']
            with self.b.db() as db:
                db.execute('INSERT INTO routine_traces(session_id,at,sig_key,sig,fields,buttons,decision,result,plan_id,lane) VALUES(?,?,?,?,?,?,?,?,?,?)',
                           (p['session_id'], self.now(), key, json.dumps(sig, sort_keys=True), json.dumps(v.get('fields') or []), json.dumps(v.get('buttons') or []),
                            decision, str(result or '')[:30], p['id'], self.lane(s) if s else ''))
            return key
        except Exception:
            return None

    def note_step(self, p, plan, carded):
        """Every step that ran in a browser on a listed website, by kind only: the route between two presses (path hints). A label is
        kept for buttons and links alone, never for a field, and all of it goes after two days unless a routine was granted from it."""
        try:
            if p.get('task_id') or not self.learning(plan.get('url')):
                return
            origin, path = origin_of(plan.get('url')), path_pattern(plan.get('url'))
            rows = []
            for st in plan.get('steps') or []:
                c = st.get('control') or {}
                kind = st.get('kind')
                if kind not in ('click', 'select', 'key', 'navigate'):
                    continue
                fk = field_kind(c)
                as_field = kind == 'select' or (c.get('tag') == 'input' and fk in FIELD_CLICKS)
                rows.append((p['session_id'], self.now(), origin, path, hashlib.sha256(str(plan.get('url')).encode()).hexdigest()[:12], kind,
                             ('select' if kind == 'select' else fk) if as_field else '', (st.get('target_class') or {}).get('class') or '',
                             '' if (as_field or kind in ('key', 'navigate')) else norm_label(c.get('label'))[:40], 1 if carded else 0))
            if rows:
                with self.b.db() as db:
                    db.executemany('INSERT INTO routine_steps(session_id,at,origin,path,page,kind,field,cls,label,carded) VALUES(?,?,?,?,?,?,?,?,?,?)', rows)
        except Exception:
            pass

    def signal(self, session_id, kind):
        """Something that makes a run unclean and stops a routine for the rest of a run: a bot check, a sign-in page, a site error."""
        try:
            with self.b.db() as db:
                db.execute('INSERT INTO routine_signals(session_id,at,kind) VALUES(?,?,?)', (str(session_id), self.now(), str(kind)[:30]))
            for run in self.runs_of_session(session_id):
                if run['status'] == 'active':
                    self.brake(run, {'bot_check': 'the site showed a human check', 'signin': 'the site asked to sign in', 'site_error': 'the site reported an error'}.get(kind, kind))
        except Exception:
            pass

    def hints_for(self, session_id, sig):
        """The route between two of the routine's presses, as kinds of steps: learned from the last full cycle in this browser."""
        with self.b.db() as db:
            rows = [dict(r) for r in db.execute('SELECT * FROM routine_steps WHERE session_id=? AND origin=? ORDER BY id', (session_id, sig['origin']))]
        is_press = lambda r: r['kind'] == sig['kind'] and r['path'] == sig['path'] and (r['field'] == sig['field'] if sig.get('field') else r['label'] == sig['label'][:40])
        at = [i for i, r in enumerate(rows) if is_press(r)]
        if len(at) < 2:
            return []
        cycle = rows[at[-2] + 1:at[-1] + 1]
        # a label is named only when it is page furniture: the same label on at least two different pages of this browser's run
        pages = {}
        for r in rows:
            if r['label']:
                pages.setdefault(r['label'], set()).add(r['page'])
        out = []
        for r in cycle[-8:]:
            if r['field']:
                what = {'radio': 'pick an option (a radio button)', 'checkbox': 'tick a box', 'select': 'choose in a list'}.get(r['field'], 'set a field')
            elif r['kind'] == 'navigate':
                what = 'open a page'
            elif r['kind'] == 'key':
                what = 'press a key'
            elif r['label'] and len(pages.get(r['label'], ())) >= 2:
                what = 'press "%s"' % r['label']
            else:
                what = 'press a button or link'
            if not out or out[-1] != what:
                out.append(what)
        return out if len(out) >= 2 else []      # the press alone is not a route

    # ------------------------------------------------------------------------------------------------ offers
    def scan_offers(self):
        """Looks once at each browser that has gone quiet since its last card decision. Returns the offers it made."""
        st = self.settings()
        if not st['enabled']:
            return []
        now = self.now()
        with self.b.db() as db:
            sessions = [r['session_id'] for r in db.execute('SELECT session_id,MAX(at) last FROM routine_traces WHERE offered=0 GROUP BY session_id HAVING last<=?', (now - OFFER_IDLE_S,))]
        made = []
        for sid in sessions:
            try:
                made += self._offers_for(sid, st)
            except Exception:
                pass
            with self.b.db() as db:
                db.execute('UPDATE routine_traces SET offered=1 WHERE session_id=?', (sid,))
        return made

    def _offers_for(self, sid, st):
        with self.b.db() as db:
            traces = [dict(r) for r in db.execute('SELECT * FROM routine_traces WHERE session_id=? AND offered=0 ORDER BY id', (sid,))]
            first = min((t['at'] for t in traces), default=self.now())
            signals = db.execute('SELECT COUNT(*) n FROM routine_signals WHERE session_id=? AND at>=?', (sid, first - 5)).fetchone()['n']
            try:
                unclean = db.execute("SELECT COUNT(*) n FROM plans WHERE session_id=? AND status IN ('uncertain','verification_pending','stale','not_dispatched','fields_incomplete','refused_duplicate','left_site','failed')",
                                     (sid,)).fetchone()['n']
            except Exception:
                unclean = 0
        if signals or unclean:
            return []
        groups = {}
        for t in traces:
            groups.setdefault(t['sig_key'], []).append(t)
        made = []
        for key, ts in groups.items():
            sig = json.loads(ts[0]['sig'])
            ok = [t for t in ts if t['decision'] == 'approved' and t['result'] == 'completed']
            if len(ok) < st['offer_after'] or len(ok) != len(ts):
                continue                              # too few, or one was declined or did not end confirmed
            if not self.site_entry(sig['origin'] + sig['path'].replace('{n}', '1'), st) or never_site(host_of(sig['origin']), self.b):
                continue
            if never_word(sig.get('label')):
                continue
            with self.b.db() as db:
                if db.execute("SELECT 1 FROM routines WHERE sig_key=?", (key,)).fetchone():
                    continue
                if db.execute("SELECT 1 FROM routine_offers WHERE sig_key=? AND (status='offered' OR (status='declined' AND created>?))", (key, self.now() - OFFER_AGAIN_DAYS * 86400)).fetchone():
                    continue
            fields = sorted({f for t in ts for f in json.loads(t['fields'] or '[]')})
            buttons = sorted({b for t in ts for b in json.loads(t['buttons'] or '[]')})
            oid = uuid.uuid4().hex[:16]
            hints = self.hints_for(sid, sig)
            with self.b.db() as db:
                db.execute('INSERT INTO routine_offers(id,sig_key,sig,fields,buttons,session_id,count,created,status,lane,hints) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                           (oid, key, json.dumps(sig, sort_keys=True), json.dumps(fields), json.dumps(buttons), sid, len(ok), self.now(), 'offered', ts[-1]['lane'] or '', json.dumps(hints)))
            self.audit('offer', 'PROCURATOR', {'offer': oid, 'what': describe(sig), 'approvals': len(ok)})
            made.append(oid)
            link = self.public() + '/routines/offer/' + oid
            try:
                self.b.telegram('ROUTINE OFFER\n\nThis run had %d approvals of one kind: %s.\n\nSave it as a routine? Next time those presses would come with %s instead of one card each. '
                                'Nothing else on the site is covered, it stops by itself on anything unexpected, and you get a receipt of every press.\n\n'
                                'Review and save (needs your passkey):\n%s\n\nNot now: /routine offer %s no' % (
                                    len(ok), describe(sig), 'one card per run' if st['default_level'] == 1 else 'no card', link, oid))
            except Exception:
                pass
        return made

    def offer(self, oid):
        if not isinstance(oid, str) or not ID.fullmatch(oid):
            raise RoutineError('Unknown offer.')
        with self.b.db() as db:
            r = db.execute('SELECT * FROM routine_offers WHERE id=?', (oid,)).fetchone()
        if not r:
            raise RoutineError('Unknown offer.')
        o = dict(r)
        o['sig'], o['fields'], o['buttons'], o['hints'] = json.loads(o['sig']), json.loads(o['fields'] or '[]'), json.loads(o['buttons'] or '[]'), json.loads(o['hints'] or '[]')
        o['what'] = describe(o['sig'])
        return o

    # ------------------------------------------------------------------------------------------------ the routines themselves
    def _row(self, r):
        d = dict(r)
        for k in ('sig', 'fields', 'buttons', 'hints'):
            d[k] = json.loads(d[k] or ('{}' if k == 'sig' else '[]'))
        m = d.get('machines')
        d['machines'] = 'all' if m in (None, '', 'all', '"all"') else json.loads(m)
        d['what'] = describe(d['sig'])
        d['expired'] = bool(d['expires'] and d['expires'] < self.now())
        return d

    def all(self):
        with self.b.db() as db:
            return [self._row(r) for r in db.execute('SELECT * FROM routines ORDER BY created')]

    def get(self, ref):
        ref = str(ref or '')
        with self.b.db() as db:
            r = db.execute('SELECT * FROM routines WHERE id=? OR name=?', (ref, ref.lower())).fetchone()
        if not r:
            raise RoutineError('No routine is called "%s". /routines lists them.' % ref[:40])
        return self._row(r)

    def _version(self, db, rid, change, by):
        r = db.execute('SELECT * FROM routines WHERE id=?', (rid,)).fetchone()
        db.execute('INSERT INTO routine_versions(routine_id,version,at,change,by,state) VALUES(?,?,?,?,?,?)',
                   (rid, r['version'], self.now(), str(change)[:200], str(by or 'owner')[:60],
                    json.dumps({k: r[k] for k in ('level', 'presses_per_run', 'runs_per_day', 'machines', 'expires', 'status', 'paused_reason')})))

    def _machines(self, value, st):
        if value in (None, '', 'all'):
            return 'all'
        if not isinstance(value, list) or not value or not all(isinstance(m, str) and re.fullmatch(r'[a-z0-9-]{1,20}', m) for m in value) or len(value) > 8:
            raise RoutineError('Machines is "all" or a list of machine names (mac, pc, cloud).')
        return sorted(set(value))

    @staticmethod
    def _num(change, key, default):
        v = change.get(key, default)
        lo, hi = LIMITS[{'level': 'default_level'}.get(key, key)]
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            raise RoutineError('%s is a whole number from %d to %d.' % (key.replace('_', ' '), lo, hi))
        return v

    # ------------------------------------------------------------------------------------------------ changes (settings page, Telegram)
    def loosens(self, change):
        """Does this change let more run without a card than now? Such a change needs a fresh passkey; one that only tightens does not."""
        kind = (change or {}).get('kind')
        st = self.settings()
        if kind == 'settings':
            s = change.get('set') or {}
            if s.get('enabled') is True and not st['enabled']:
                return True
            if 'attended_only' in s and s['attended_only'] is False:
                return True
            for k in ('default_level', 'expiry_days', 'presses_per_run', 'runs_per_day'):
                if k in s and isinstance(s[k], int) and not isinstance(s[k], bool) and s[k] > st[k]:
                    return True
            if 'offer_after' in s and isinstance(s['offer_after'], int) and s['offer_after'] < st['offer_after']:
                return True
            if 'machines' in s:
                return self._wider(st['machines'], s['machines'])
            return False
        if kind in ('site_add', 'grant', 'resume'):
            return True
        if kind == 'routine':
            r = self.get(change.get('id'))
            s = change.get('set') or {}
            if any(k in s and isinstance(s[k], int) and not isinstance(s[k], bool) and s[k] > r[k] for k in ('level', 'presses_per_run', 'runs_per_day')):
                return True
            if 'expiry_days' in s:
                return True                               # a renewal
            if 'machines' in s:
                return self._wider(r['machines'], s['machines'])
            return False
        return False                                      # site_remove, pause, delete, offer_decline

    @staticmethod
    def _wider(old, new):
        if new in (None, '', 'all'):
            return old != 'all'
        if old == 'all':
            return False
        return bool(set(new or []) - set(old or []))

    def change_digest(self, change):
        return hashlib.sha256(json.dumps(change, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def summary(self, change):
        """What the passkey prompt is for, in words."""
        kind = (change or {}).get('kind')
        if kind == 'settings':
            s = change.get('set') or {}
            return 'Routines: ' + ', '.join('%s = %s' % (k.replace('_', ' '), ('on' if v is True else 'off' if v is False else v)) for k, v in sorted(s.items()))
        if kind == 'site_add':
            return 'Allow routines on ' + str(change.get('domain'))
        if kind == 'site_remove':
            return 'No more routines on ' + str(change.get('domain'))
        if kind == 'grant':
            return 'Save the routine: ' + self.offer(change.get('offer'))['what']
        if kind == 'offer_decline':
            return 'Decline the offer'
        if kind in ('pause', 'resume', 'delete', 'routine'):
            r = self.get(change.get('id'))
            return {'pause': 'Pause', 'resume': 'Turn back on', 'delete': 'Delete', 'routine': 'Change'}[kind] + ' the routine "%s"' % r['name']
        raise RoutineError('Unknown change.')

    def change(self, change, passkey=False, by='owner'):
        """Applies one change. A change that loosens is refused without a passkey (the dashboard passes passkey=True only after a
        fresh passkey confirmation bound to this exact change; Telegram never can)."""
        if not isinstance(change, dict):
            raise RoutineError('Unknown change.')
        kind = change.get('kind')
        if kind not in ('settings', 'site_add', 'site_remove', 'grant', 'offer_decline', 'routine', 'pause', 'resume', 'delete'):
            raise RoutineError('Unknown change.')
        if self.loosens(change) and not passkey:
            raise NeedsPasskey('This lets more run without a card, so it needs your passkey: open Routines on the dashboard (%s/routines).' % self.public())
        st = self.settings()
        if kind == 'settings':
            s = change.get('set')
            if not isinstance(s, dict) or not s or set(s) - set(DEFAULTS) or 'sites' in s:
                raise RoutineError('Unknown setting.')
            if 'enabled' in s and not isinstance(s['enabled'], bool):
                raise RoutineError('enabled is on or off.')
            if s.get('attended_only') is False:
                raise RoutineError('Routines run only in a browser you are using in this version; runs with nobody there are not built.')
            for k in ('offer_after', 'default_level', 'expiry_days', 'presses_per_run', 'runs_per_day'):
                if k in s:
                    st[k] = self._num(s, k, st[k])
            if 'enabled' in s:
                st['enabled'] = s['enabled']
            if 'machines' in s:
                st['machines'] = self._machines(s['machines'], st)
            self._save_settings(st)
            if 'enabled' in s and not st['enabled']:
                for run in self.open_runs():
                    self.end_run(run, 'Routines was switched off')
            self.audit('settings', by, s)
            return {'ok': True, 'settings': self.settings()}
        if kind in ('site_add', 'site_remove'):
            d = str(change.get('domain') or '').lower().strip().strip('.')
            d = re.sub(r'^https?://', '', d).split('/')[0]
            d = d[4:] if d.startswith('www.') else d
            if kind == 'site_remove':
                st['sites'] = [s for s in st['sites'] if s['domain'] != d]
                self._save_settings(st)
                paused = 0
                for r in self.all():
                    if r['status'] == 'active' and not self.site_entry(r['sig']['origin'] + r['sig']['path'].replace('{n}', '1'), st):
                        self._set_status(r, 'paused', 'its website was taken off the list', by)
                        paused += 1
                self.audit('site_remove', by, {'domain': d, 'paused': paused})
                return {'ok': True, 'paused': paused}
            why = never_site(d, self.b)
            if why:
                raise RoutineError('%s cannot have routines: %s.' % (d or 'That', why))
            paths = change.get('paths') or []
            if not isinstance(paths, list) or len(paths) > 6 or not all(isinstance(p, str) and re.fullmatch(r'/[A-Za-z0-9._~/-]{0,80}', p) for p in paths):
                raise RoutineError('Page prefixes start with / (for example /app/question-bank/), six at most.')
            if len(st['sites']) >= 30 and not any(s['domain'] == d for s in st['sites']):
                raise RoutineError('The list holds 30 websites at most.')
            st['sites'] = [s for s in st['sites'] if s['domain'] != d] + [{'domain': d, 'paths': paths, 'added': self.now()}]
            self._save_settings(st)
            self.audit('site_add', by, {'domain': d, 'paths': paths})
            return {'ok': True}
        if kind == 'offer_decline':
            o = self.offer(change.get('offer'))
            with self.b.db() as db:
                db.execute("UPDATE routine_offers SET status='declined' WHERE id=? AND status='offered'", (o['id'],))
            self.audit('offer_decline', by, {'offer': o['id']})
            return {'ok': True}
        if kind == 'grant':
            return self._grant(change, st, by)
        r = self.get(change.get('id'))
        if kind == 'pause':
            self._set_status(r, 'paused', 'you paused it', by)
            return {'ok': True, 'name': r['name'], 'status': 'paused'}
        if kind == 'resume':
            if r['expired']:
                raise RoutineError('"%s" has expired. Renew it (a new expiry) to use it again.' % r['name'])
            self._set_status(r, 'active', None, by)
            return {'ok': True, 'name': r['name'], 'status': 'active'}
        if kind == 'delete':
            for run in self.open_runs(r['id']):
                self.end_run(run, 'the routine was deleted')
            with self.b.db() as db:
                self._version(db, r['id'], 'deleted', by)
                db.execute('DELETE FROM routines WHERE id=?', (r['id'],))
            self.audit('delete', by, {'name': r['name'], 'what': r['what']})
            return {'ok': True, 'name': r['name'], 'status': 'deleted'}
        s = change.get('set')
        if not isinstance(s, dict) or not s or set(s) - {'level', 'presses_per_run', 'runs_per_day', 'machines', 'expiry_days'}:
            raise RoutineError('Unknown routine setting.')
        new = {k: self._num(s, k, r[k]) for k in ('level', 'presses_per_run', 'runs_per_day') if k in s}
        if 'machines' in s:
            new['machines'] = json.dumps(self._machines(s['machines'], st))
        if 'expiry_days' in s:
            new['expires'] = self.now() + self._num(s, 'expiry_days', st['expiry_days']) * 86400
        with self.b.db() as db:
            self._version(db, r['id'], 'changed: ' + ', '.join(sorted(s)), by)
            db.execute('UPDATE routines SET %s,version=version+1,updated=? WHERE id=?' % ','.join(k + '=?' for k in new), (*new.values(), self.now(), r['id']))
        self.audit('routine', by, {'name': r['name'], 'set': s})
        return {'ok': True, 'name': r['name']}

    def _set_status(self, r, status, reason, by):
        with self.b.db() as db:
            self._version(db, r['id'], status + (': ' + reason if reason else ''), by)
            db.execute('UPDATE routines SET status=?,paused_reason=?,version=version+1,updated=? WHERE id=?', (status, reason, self.now(), r['id']))
        if status != 'active':
            for run in self.open_runs(r['id']):
                self.end_run(run, 'the routine was paused')
        self.audit(status, by, {'name': r['name'], 'reason': reason})

    def _grant(self, change, st, by):
        o = self.offer(change.get('offer'))
        if o['status'] != 'offered':
            raise RoutineError('This offer was already answered.')
        sig = o['sig']
        if not st['enabled']:
            raise RoutineError('Routines is switched off. Turn it on first.')
        why = never_site(host_of(sig['origin']), self.b)
        if why or not self.site_entry(sig['origin'] + sig['path'].replace('{n}', '1'), st):
            raise RoutineError('This website %s.' % ('cannot have routines: ' + why if why else 'is no longer on your list'))
        if never_word(sig.get('label')):
            raise RoutineError('That control is on the never list.')
        level = self._num(change, 'level', st['default_level'])
        presses = self._num(change, 'presses_per_run', st['presses_per_run'])
        per_day = self._num(change, 'runs_per_day', st['runs_per_day'])
        days = self._num(change, 'expiry_days', st['expiry_days'])
        machines = self._machines(change.get('machines', st['machines']), st)
        name = str(change.get('name') or '').strip().lower() or slug(sig)
        if not NAME.fullmatch(name):
            raise RoutineError('A routine name is lowercase letters, digits and - (up to 40).')
        rid = uuid.uuid4().hex[:16]
        with self.b.db() as db:
            n, base = 2, name
            while db.execute('SELECT 1 FROM routines WHERE name=?', (name,)).fetchone():
                name = (base[:36] + '-' + str(n))
                n += 1
            if db.execute('SELECT 1 FROM routines WHERE sig_key=?', (o['sig_key'],)).fetchone():
                raise RoutineError('A routine for this action already exists.')
            db.execute('INSERT INTO routines(id,name,sig_key,sig,fields,buttons,level,presses_per_run,runs_per_day,machines,expires,status,paused_reason,version,created,updated,hints,offer_id) '
                       'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (rid, name, o['sig_key'], json.dumps(sig, sort_keys=True), json.dumps(o['fields']), json.dumps(o['buttons']), level, presses, per_day,
                        json.dumps(machines), self.now() + days * 86400, 'active', None, 1, self.now(), self.now(), json.dumps(o['hints']), o['id']))
            db.execute("UPDATE routine_offers SET status='saved' WHERE id=?", (o['id'],))
            self._version(db, rid, 'granted', by)
        self.audit('grant', by, {'name': name, 'what': o['what'], 'level': level, 'presses_per_run': presses, 'runs_per_day': per_day, 'machines': machines, 'days': days})
        return {'ok': True, 'name': name, 'id': rid}

    # ------------------------------------------------------------------------------------------------ runs
    def _run(self, r):
        return dict(r)

    def open_runs(self, routine_id=None):
        with self.b.db() as db:
            q = "SELECT * FROM routine_runs WHERE status IN ('active','braked')" + (' AND routine_id=?' if routine_id else '')
            return [dict(r) for r in db.execute(q, (routine_id,) if routine_id else ())]

    def runs_of_session(self, session_id):
        with self.b.db() as db:
            return [dict(r) for r in db.execute("SELECT * FROM routine_runs WHERE session_id=? AND status IN ('active','braked')", (str(session_id),))]

    def run_for(self, routine_id, session_id):
        return next((r for r in self.runs_of_session(session_id) if r['routine_id'] == routine_id), None)

    def start_run(self, r, s, by):
        run = {'id': uuid.uuid4().hex[:16], 'routine_id': r['id'], 'version': r['version'], 'session_id': s['id'], 'lane': self.lane(s), 'started': self.now(),
               'started_by': str(by)[:40], 'last_at': self.now(), 'presses': 0, 'misses': 0, 'status': 'active', 'ended': None, 'end_reason': None, 'message_id': None,
               'last_note': None, 'hinted': 0}
        with self.b.db() as db:
            db.execute('INSERT INTO routine_runs(id,routine_id,version,session_id,lane,started,started_by,last_at,presses,misses,status) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                       (run['id'], run['routine_id'], run['version'], run['session_id'], run['lane'], run['started'], run['started_by'], run['last_at'], 0, 0, 'active'))
        self.audit('run_start', 'PROCURATOR', {'routine': r['name'], 'version': r['version'], 'run': run['id'], 'by': by})
        return run

    def runs_today(self, routine_id):
        lt = time.localtime(self.now())
        midnight = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
        with self.b.db() as db:
            return db.execute('SELECT COUNT(*) n FROM routine_runs WHERE routine_id=? AND started>=?', (routine_id, midnight)).fetchone()['n']

    def brake(self, run, reason):
        """The rest of this run goes back to cards."""
        with self.b.db() as db:
            n = db.execute("UPDATE routine_runs SET status='braked',end_reason=? WHERE id=? AND status='active'", (str(reason)[:160], run['id'])).rowcount
        if n:
            run['status'], run['end_reason'] = 'braked', str(reason)[:160]
            self.audit('run_braked', 'PROCURATOR', {'run': run['id'], 'reason': reason})
            self.progress(run)
        return n

    def miss(self, run, why):
        with self.b.db() as db:
            db.execute('UPDATE routine_runs SET misses=misses+1 WHERE id=?', (run['id'],))
        run['misses'] = (run.get('misses') or 0) + 1
        if run['misses'] >= MISSES_TO_BRAKE and run['status'] == 'active':
            self.brake(run, 'two steps in this run did not fit the routine (the last: %s)' % why)

    def machine_name(self, lane):
        try:
            return 'the cloud browser' if lane == 'cloud' else 'your ' + self.b.lanes.noun({'name': lane})
        except Exception:
            return 'the cloud browser' if lane == 'cloud' else 'your ' + str(lane)

    def checks(self, r, sig, plan, s, args, st):
        """The comparison of one action with a grant. Every check is listed with its result, pass or not: this list is what the
        activity log keeps for an action that ran without a card."""
        v = plan.get('routine_view') or {}
        out = []
        add = lambda name, ok, detail='': out.append({'name': name, 'ok': bool(ok), **({'detail': detail} if detail and not ok else {})})
        add('page', sig['origin'] == r['sig']['origin'] and sig['path'] == r['sig']['path'], 'another page')
        add('control', all(sig.get(k) == r['sig'].get(k) for k in ('kind', 'label', 'field', 'tag', 'type', 'role', 'class', 'form')), 'the control or its class differs from the one learned')
        extra = sorted(set(v.get('fields') or []) - set(r['fields']))
        add('fields', not extra, 'the page now has a field of a kind the routine was not learned with (%s)' % ', '.join(extra))
        new = sorted(set(v.get('buttons') or []) - set(r['buttons']))
        add('form', not new, 'the form has a button it did not have when the routine was learned')
        never = protections(plan, sig)
        add('protections', not never, '; '.join(never))
        dirty = ('the page shows an error' if (plan.get('page_errors') or plan.get('form_errors')) else
                 'the page has text addressed to an assistant' if plan.get('injection_flags') else
                 'the page shows a warning' if plan.get('page_warnings') else '')
        add('clean page', not dirty, dirty)
        lane = self.lane(s)
        limit = ''
        if not st['enabled']:
            limit = 'Routines is switched off'
        elif r['status'] != 'active':
            limit = 'the routine is ' + r['status']
        elif r['expired']:
            limit = 'the routine expired'
        elif r['machines'] != 'all' and lane not in r['machines']:
            limit = 'the routine is not allowed on ' + self.machine_name(lane)
        elif st['machines'] != 'all' and lane not in st['machines']:
            limit = 'routines are not allowed on ' + self.machine_name(lane)
        elif not self.site_entry(plan.get('url'), st):
            limit = 'the website or this part of it is not on your list'
        elif never_site(host_of(plan.get('url')), self.b):
            limit = 'the website is on the never list'
        elif self.unattended(s):
            limit = 'a background task holds this browser'
        add('limits', not limit, limit)
        unsure = bool(space((args or {}).get('not_seen'))) or (args or {}).get('unsure') is True
        add('sure', not unsure, 'the assistant marked this step as unsure')
        return out

    def unattended(self, s):
        try:
            return any(l.get('session_id') == s['id'] for l in self.b.work.locks())
        except Exception:
            return False

    def decide(self, p, plan, s, args=None):
        """For a chat action about to be reviewed: does a routine cover it?
          {'run': True, 'routine', 'run_row', 'checks', 'hint'}   run it now with no card
          {'run': False, 'card_note': '...'}                      send the ordinary card, with this line on it
          {'run': False}                                          nothing to do with any routine"""
        try:
            st = self.settings()
            if not st['enabled'] or p.get('task_id') or plan.get('not_listed'):      # 0.59.23: a page read only in part is always a card
                return {'run': False}
            sig, key, _ = signature(plan)
            if not sig:
                return {'run': False}
            routines = [r for r in self.all() if r['sig']['origin'] == sig['origin']]
            if not routines:
                return {'run': False}
            r = next((x for x in routines if x['sig_key'] == key), None)
            if r is None:
                # a carded action on a routine's own pages that is not the routine's press counts against the open run
                if sig['class'] in CARDED:
                    for run in self.runs_of_session(s['id']):
                        rr = next((x for x in routines if x['id'] == run['routine_id']), None)
                        if rr and run['status'] == 'active' and rr['sig']['path'] == sig['path'] and rr['sig']['class'] in CARDED:
                            self.miss(run, 'another button on the same page')
                return {'run': False}
            if r['status'] != 'active' or r['expired']:
                why = 'it has expired (renew it on the dashboard)' if r['expired'] and r['status'] == 'active' else 'it is ' + r['status'] + (' (' + r['paused_reason'] + ')' if r.get('paused_reason') else '')
                return {'run': False, 'routine': r, 'card_note': 'Routine "%s" did not run this: %s.' % (r['name'], why)}
            checks = self.checks(r, sig, plan, s, args, st)
            failed = [c for c in checks if not c['ok']]
            run = self.run_for(r['id'], s['id'])
            if failed:
                first = next((c for c in failed if c['name'] == 'protections'), failed[0])      # the never list is said first
                if run and run['status'] == 'active':
                    if first['name'] == 'clean page':
                        self.brake(run, first.get('detail') or 'the page was not clean')
                    elif first['name'] not in ('sure', 'limits'):
                        self.miss(run, first.get('detail') or first['name'])
                return {'run': False, 'routine': r, 'failed': failed,
                        'card_note': 'Routine "%s" did not run this one: %s.' % (r['name'], first.get('detail') or CHECK_WORDS[first['name']])}
            if run and run['status'] == 'braked':
                return {'run': False, 'routine': r, 'card_note': 'Routine "%s" is back to cards for this run: %s.' % (r['name'], run.get('end_reason') or 'it was stopped')}
            if not run:
                if self.runs_today(r['id']) >= r['runs_per_day']:
                    return {'run': False, 'routine': r, 'card_note': 'Routine "%s" has had its %d runs for today.' % (r['name'], r['runs_per_day'])}
                if r['level'] == 1:
                    with self.b.db() as db:
                        db.execute('INSERT OR REPLACE INTO routine_pending(plan_id,routine_id,at) VALUES(?,?,?)', (p['id'], r['id'], self.now()))
                    return {'run': False, 'routine': r, 'start': True,
                            'card_note': 'Routine "%s": approving this card starts a run. After it, the same step on up to %d more pages of this browser runs without a card, '
                                         'and you get a receipt. Stop it any time: /routine %s pause' % (r['name'], r['presses_per_run'], r['name'])}
                run = self.start_run(r, s, 'notice')
            if run['presses'] >= r['presses_per_run']:
                self.end_run(run, 'it reached its limit of %d presses for one run' % r['presses_per_run'])
                return {'run': False, 'routine': r, 'card_note': 'Routine "%s" reached its limit of %d presses for one run.' % (r['name'], r['presses_per_run'])}
            hint = ''
            if not run.get('hinted') and r['hints']:
                hint = 'Learned route on these pages: ' + ' → '.join(r['hints']) + '.'
            return {'run': True, 'routine': r, 'run_row': run, 'checks': checks, 'hint': hint}
        except Exception:
            return {'run': False}      # a fault here must never let anything run: the ordinary card is the fallback

    def shown(self, plan):
        """What the card would have listed as chosen (ticks, radio choices, list choices), for the receipt. At most six, cut short."""
        out = []
        for f in plan.get('visible_form_values') or []:
            t = f.get('type') or ''
            if t in FIELD_CLICKS and f.get('checked'):
                out.append(space(f.get('label'))[:80])
            elif t in ('select-one', 'select') and space(f.get('value')):
                out.append((space(f.get('label'))[:40] + ': ' + space(f.get('value'))[:40]).strip(': '))
        return out[:6]

    def ran(self, d, p, plan, result, args=None):
        """After a press that ran with no card: the receipt line, the progress line, and the brake when the site did not confirm it."""
        run, r = d['run_row'], d['routine']
        status = str((result or {}).get('status') or '')
        st = (plan.get('steps') or [{}])[0]
        label = space((st.get('control') or {}).get('label'))[:80]
        note = space((args or {}).get('why'))[:140]
        with self.b.db() as db:
            db.execute('INSERT INTO routine_actions(run_id,plan_id,plan_hash,at,title,label,result,checks,page_fp,shown,note) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                       (run['id'], p['id'], str(p.get('hash') or '')[:64], self.now(), space(plan.get('title'))[:120], '' if r['sig'].get('field') else label, status,
                        json.dumps(d['checks']), str(plan.get('page_sig') or '')[:64], json.dumps(self.shown(plan)), note))
            db.execute('UPDATE routine_runs SET presses=presses+1,last_at=?,last_note=?,hinted=1 WHERE id=?', (self.now(), note or run.get('last_note'), run['id']))
        run['presses'] = (run.get('presses') or 0) + 1
        run['last_note'] = note or run.get('last_note')
        if status not in ('completed', 'verification_pending'):
            self.brake(run, 'the site did not confirm a press (%s)' % (status or 'no answer'))
        elif r['sig']['class'] in CARDED:
            self.progress(run, r)
        return run

    def approved(self, p, plan, result, s=None):
        """The owner approved a card. A level-1 routine's start card starts its run here."""
        try:
            with self.b.db() as db:
                row = db.execute('SELECT * FROM routine_pending WHERE plan_id=?', (p['id'],)).fetchone()
                db.execute('DELETE FROM routine_pending WHERE plan_id=? OR at<?', (p['id'], self.now() - 3600))
            if not row or str((result or {}).get('status')) != 'completed':
                return None
            r = self.get(row['routine_id'])
            st = self.settings()
            s = s or self.b.session(p['session_id'])
            if not st['enabled'] or r['status'] != 'active' or r['expired'] or self.run_for(r['id'], s['id']):
                return None
            run = self.start_run(r, s, 'card ' + p['id'])
            self.progress(run, r)
            return run
        except Exception:
            return None

    def declined(self, p):
        """The owner cancelled a card. If it was a routine's start card, the routine is paused until the owner turns it back on."""
        try:
            with self.b.db() as db:
                row = db.execute('SELECT * FROM routine_pending WHERE plan_id=?', (p['id'],)).fetchone()
                db.execute('DELETE FROM routine_pending WHERE plan_id=?', (p['id'],))
            if not row:
                return None
            r = self.get(row['routine_id'])
            if r['status'] == 'active':
                self._set_status(r, 'paused', 'you declined its card on ' + time.strftime('%b %d', time.localtime(self.now())), 'owner (declined a card)')
                return r['name']
        except Exception:
            pass
        return None

    def session_closed(self, session_id):
        for run in self.runs_of_session(session_id):
            self.end_run(run, 'the browser was closed')

    def end_run(self, run, reason):
        with self.b.db() as db:
            n = db.execute("UPDATE routine_runs SET status='ended',ended=?,end_reason=COALESCE(end_reason,?) WHERE id=? AND status IN ('active','braked')",
                           (self.now(), str(reason)[:160], run['id'])).rowcount
        if not n:
            return None
        self.audit('run_end', 'PROCURATOR', {'run': run['id'], 'reason': reason})
        try:
            text = self.receipt(run['id'])
            if text:
                self.b.telegram(text)
        except Exception:
            pass
        return run['id']

    # ------------------------------------------------------------------------------------------------ what the owner sees
    def progress(self, run, r=None):
        """One line in the owner's chat for a run, edited in place where the chat allows it."""
        try:
            r = r or self.get(run['routine_id'])
            send = getattr(self.b.provider, 'telegram_status', None)
            if send is None and run.get('message_id'):
                return                                   # this chat cannot edit a message: the start line stays, the receipt follows
            where = self.machine_name(run.get('lane') or 'cloud')
            if run['status'] == 'braked':
                head = 'Routine "%s" is back to cards for this run: %s.' % (r['name'], run.get('end_reason') or 'stopped')
            else:
                head = 'Routine "%s" (v%d) on %s: %d of %d presses without a card.' % (r['name'], run['version'], where, run['presses'], r['presses_per_run'])
            text = head + ('\nAssistant\'s last note: ' + run['last_note'] if run.get('last_note') else '') + '\nStop it: /routine %s pause' % r['name']
            if send is None:
                self.b.telegram(text)
                mid = 'sent'
            else:
                mid = send(text, run.get('message_id') if run.get('message_id') not in (None, 'sent') else None)
            if mid and mid != run.get('message_id'):
                with self.b.db() as db:
                    db.execute('UPDATE routine_runs SET message_id=? WHERE id=?', (str(mid), run['id']))
                run['message_id'] = str(mid)
        except Exception:
            pass

    def run_detail(self, run_id):
        with self.b.db() as db:
            run = db.execute('SELECT * FROM routine_runs WHERE id=?', (str(run_id),)).fetchone()
            if not run:
                raise RoutineError('Unknown run.')
            run = dict(run)
            acts = [dict(a) for a in db.execute('SELECT * FROM routine_actions WHERE run_id=? ORDER BY id', (run['id'],))]
            ver = db.execute('SELECT * FROM routines WHERE id=?', (run['routine_id'],)).fetchone()
        for a in acts:
            a['checks'], a['shown'] = json.loads(a['checks'] or '[]'), json.loads(a['shown'] or '[]')
        run['actions'] = acts
        run['routine'] = self._row(ver) if ver else None
        return run

    def receipt(self, run_id):
        run = self.run_detail(run_id)
        acts, r = run['actions'], run['routine']
        if not acts:
            return ''
        name = r['name'] if r else 'a deleted routine'
        clock = lambda t: time.strftime('%-I:%M %p', time.localtime(t)) if t else '?'
        lines = ['ROUTINE RECEIPT — "%s" (v%d)' % (name, run['version']),
                 '%s to %s on %s · %d press%s ran without a card · ended: %s' % (clock(run['started']), clock(run['ended'] or self.now()), self.machine_name(run.get('lane') or 'cloud'),
                                                                               len(acts), '' if len(acts) == 1 else 'es', run.get('end_reason') or 'done'), '']
        quiet = bool(r and r['sig'].get('field'))
        if quiet:
            lines.append('%d choices of this kind: %s.' % (len(acts), r['what']))
        else:
            for i, a in enumerate(acts, 1):
                row = '%d. %s · %s · pressed "%s" · %s' % (i, clock(a['at']), a['title'] or 'page', a['label'], {'completed': 'done', 'verification_pending': 'done (page slow to confirm)'}.get(a['result'], a['result'] or '?'))
                if a['shown']:
                    row += ' · chosen: ' + '; '.join(a['shown'])
                lines.append(row)
        body = '\n'.join(lines)
        tail = '\n\nEvery press and its checks: %s/routines/run/%s' % (self.public(), run['id']) + ('\nPause this routine: /routine %s pause' % name if r else '')
        if len(body) + len(tail) > 3600:
            keep = body[:3600 - len(tail) - 80]
            body = keep[:keep.rfind('\n')] + '\n… (%d presses in all; the rest are on the dashboard)' % len(acts)
        return body + tail

    # ------------------------------------------------------------------------------------------------ upkeep
    def tick(self):
        """Every half minute: runs that went quiet end with their receipt, quiet browsers are looked at for an offer, old rows go."""
        now = self.now()
        out = {'ended': 0, 'offers': 0}
        try:
            for run in self.open_runs():
                if now - (run['last_at'] or run['started']) >= RUN_IDLE_S:
                    if self.end_run(run, 'no press for %d minutes' % (RUN_IDLE_S // 60)):
                        out['ended'] += 1
            out['offers'] = len(self.scan_offers())
            if now - self._scanned > 3600:
                self._scanned = now
                with self.b.db() as db:
                    db.execute('DELETE FROM routine_steps WHERE at<?', (now - STEPS_KEPT_S,))
                    db.execute('DELETE FROM routine_signals WHERE at<?', (now - 7 * 86400,))
                    db.execute('DELETE FROM routine_traces WHERE at<?', (now - KEPT_DAYS * 86400,))
                    db.execute('DELETE FROM routine_actions WHERE at<?', (now - KEPT_DAYS * 86400,))
                    db.execute("DELETE FROM routine_runs WHERE status='ended' AND ended<?", (now - KEPT_DAYS * 86400,))
                    db.execute("DELETE FROM routine_offers WHERE status<>'offered' AND created<?", (now - KEPT_DAYS * 86400,))
        except Exception:
            pass
        return out

    # ------------------------------------------------------------------------------------------------ the owner's view (dashboard, Telegram)
    def state(self):
        with self.b.db() as db:
            offers = [dict(r) for r in db.execute("SELECT id,sig,count,created,lane FROM routine_offers WHERE status='offered' ORDER BY created DESC LIMIT 20")]
            runs = [dict(r) for r in db.execute('SELECT id,routine_id,version,lane,started,ended,presses,status,end_reason FROM routine_runs ORDER BY started DESC LIMIT 30')]
            audit = [dict(r) for r in db.execute('SELECT at,what,by,detail FROM routine_audit ORDER BY id DESC LIMIT 40')]
        for o in offers:
            o['what'] = describe(json.loads(o.pop('sig')))
        names = {r['id']: r['name'] for r in self.all()}
        for run in runs:
            run['name'] = names.get(run['routine_id'], '(deleted)')
        for a in audit:
            try:
                a['detail'] = json.loads(a['detail'] or '{}')
            except ValueError:
                a['detail'] = {}
        routines = self.all()
        for r in routines:
            r['runs_today'] = self.runs_today(r['id'])
            for k in ('buttons', 'sig_key', 'offer_id'):
                r.pop(k, None)
        return {'settings': self.settings(), 'routines': routines, 'offers': offers, 'runs': runs, 'audit': audit, 'limits': LIMITS, 'dashboard': self.public() + '/routines',
                'never': [why for why, _ in NEVER_WORDS], 'never_sites': [why for why, _ in NEVER_SITES] + ['banks, brokerages and payment apps', 'government and official sites', 'your health sites'],
                'checks': [CHECK_WORDS[c] for c in CHECKS]}

    ACTIONS = ('routines_state', 'routines_change', 'routines_check', 'routines_offer', 'routines_run', 'routines_tick')

    def call(self, action, args, privileged=False):
        """Owner socket only: the dashboard and the Telegram commands. Nothing here is a tool."""
        if not privileged:
            raise ValueError('Routines are managed by the owner only.')
        a = args if isinstance(args, dict) else {}
        try:
            if action == 'routines_state':
                return self.state()
            if action == 'routines_check':
                ch = a.get('change')
                return {'loosens': self.loosens(ch), 'summary': self.summary(ch), 'digest': self.change_digest(ch)}
            if action == 'routines_change':
                return self.change(a.get('change'), passkey=a.get('passkey') is True, by=str(a.get('by') or 'owner'))
            if action == 'routines_offer':
                return self.offer(a.get('id'))
            if action == 'routines_run':
                return self.run_detail(a.get('id'))
            if action == 'routines_tick':
                return self.tick()
        except RoutineError as e:
            raise ValueError(str(e))
        raise ValueError('Unknown routines action.')
