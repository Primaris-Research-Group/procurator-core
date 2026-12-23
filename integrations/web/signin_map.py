"""PROCURATOR sign-in maps, droplet side (0.51.6, browser worker 1.7.0, Nov 23 2026).

A sign-in map says how a website's sign-in works: the presses that reach the form (a pop-up's "Login now", the "Welcome back"
tab, the site's Sign in button), which box takes the user ID, which takes the password, which other boxes the site requires (an
Institution list, a company ID, a PIN), the button that submits, and whether an "I am human" box holds that button.

Maps are built here from the sign-in agent's answer (it points at controls of a page OUTLINE by ref; this file turns each ref
into a locator: tag, type, role, a stable id or name, the label) or from the home machine's own draft. They are data, never
code. The machine checks every item again on the live page (browser-worker/signin_map.cjs) and never trusts this copy.

Extra fields: PLAIN ones (an institution, a company code) are kept here and may be given in chat; SECRET-LIKE ones (a PIN, a date
of birth, the last digits of an SSN, a security answer, an account or member number) are never kept here: the owner seals them
with the login on the dashboard.
"""
import hashlib
import json
import re

import signin_words as W      # 0.59.0: every word rule below reads Spanish too, from the same table as the computer's

V = 1
PATH_KINDS = ('press_entry', 'press_tab', 'dismiss_popup')
SCREEN_KINDS = ('identify', 'identify_password', 'password')
HUMAN = ('none', 'box_a_person_ticks', 'background', 'challenge')
ROLES = ('user_id', 'password', 'extra')
STOPS = ('site_blocks_automation', 'already_signed_in', 'sign_up_only', 'no_password_way', 'not_a_sign_in_page')
SECRET_LIKE = W.strict(r'\b(pin|passcode|pass ?word|password|ssn|social security|date of birth|birth ?date|dob|birthday|security (question|answer|code)|'
                         r'answer|mother\'?s?|maiden|account (number|no|#)|routing|member (id|number|no)|card|cvv|cvc|tax id|ein|tin|last ?(4|four)|'
                         r'zip|postal|verification)\b', box=True)
DENY = W.strict(r'\b(create( an| your| a| my| new)? account|join|register|sign ?up|buy|purchase|pay|checkout|check out|place order|subscribe|delete|remove|'
              r'cancel (my )?account|accept( all)?|agree|i am human|not a robot|verify (that )?you are (a )?human|book now|reserve)\b')
SIGNIN_WORDS = W.bi(r'\b(sign ?in|log ?in|login|welcome back|returning|existing (customer|member|user))\b')   # 0.59.0: no longer "account": it is in the very labels DENY names ("Delete account")
SOCIAL = W.strict(r'\b(with|via|using) (apple|google|facebook|microsoft|amazon|paypal|twitter|x|linkedin|github|yahoo)\b|'
                    r'^(apple|google|facebook|microsoft|amazon|paypal|twitter|linkedin|github|yahoo)$')
PRESSABLE_TAGS, PRESSABLE_ROLES = ('button', 'a', 'summary'), ('button', 'tab', 'link', 'menuitem')
LOC_KEYS = ('tag', 'type', 'role', 'id', 'name', 'label', 'placeholder', 'in_dialog')


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()


def sha(obj):
    return hashlib.sha256(canon(obj)).hexdigest()


def stable(v):
    """An id or name that will be the same next time: short, no long numbers or colons (React and Salesforce make those up)."""
    v = str(v or '')
    return v if v and len(v) <= 60 and not re.search(r'\d{4,}|:|^(ember|ext-gen|react-|mui-|radix-)', v, re.I) else ''


def slug(text):
    s = re.sub(r'[^a-z0-9]+', '_', str(text or '').lower()).strip('_')[:30]
    return s or 'field'


def loc_of(c):
    """A locator for one outline control: enough for the machine to find the same element again, nothing more."""
    loc = {'tag': str(c.get('tag') or '')[:20]}
    if c.get('tag') == 'input' and c.get('type'):
        loc['type'] = str(c['type'])[:20]
    if c.get('role'):
        loc['role'] = str(c['role'])[:20]
    for k in ('id', 'name'):
        if stable(c.get(k)):
            loc[k] = stable(c.get(k))
    for k in ('label', 'placeholder'):
        if c.get(k):
            loc[k] = str(c[k])[:80]
    if c.get('in_dialog'):
        loc['in_dialog'] = True
    return loc


def ok_loc(loc):
    return (isinstance(loc, dict) and set(loc) <= set(LOC_KEYS) and any(loc.get(k) for k in ('id', 'name', 'label', 'placeholder'))
            and all((isinstance(v, bool) if k == 'in_dialog' else isinstance(v, str) and len(v) <= 80) for k, v in loc.items()))


def control(outline, ref):
    for c in (outline or {}).get('controls') or []:
        if c.get('ref') == ref:
            return c
    return None


def pressable(c):
    return bool(c) and (c.get('tag') in PRESSABLE_TAGS or c.get('role') in PRESSABLE_ROLES or (c.get('tag') == 'input' and c.get('type') in ('submit', 'button')))


def press_problem(c):
    """Why a control may not be pressed on the way to a sign-in form, or None. The machine applies the same rule."""
    if not c:
        return 'no such control'
    if not c.get('visible') or not c.get('enabled', True):
        return 'not visible or not enabled'
    if not pressable(c):
        return 'not a button, link or tab'
    label = str(c.get('label') or '')
    if not label:
        return 'no label'
    if SOCIAL.search(label):
        return 'another company\'s sign-in'
    if DENY.search(label) and not SIGNIN_WORDS.search(label):
        return 'a create-account, buy, pay, accept or human-check control'
    return None


def field_problem(c, role):
    if not c:
        return 'no such control'
    tag, typ = c.get('tag'), c.get('type') or ''
    if role == 'password':
        return None if tag == 'input' and typ == 'password' and c.get('visible') else 'not a visible password box'
    if role == 'user_id':
        return None if tag == 'input' and typ in ('text', 'email', 'tel', '') and c.get('visible') else 'not a visible text box'
    if role == 'extra':
        if typ == 'password':
            return 'a password box'
        if not (tag in ('input', 'select', 'textarea') or c.get('role') == 'combobox'):
            return 'not a field'
        if tag != 'select' and not c.get('visible'):
            return 'not visible'
        return None
    return 'unknown role'


def build_from_agent(answer, outline, presses, start):
    """(map, problems). answer: the agent's {"action":"map", ...}; presses: the survey presses already made, each {kind, loc, label}."""
    problems = []
    scr = answer.get('screen') if isinstance(answer.get('screen'), dict) else {}
    kind = scr.get('kind') if scr.get('kind') in SCREEN_KINDS else None
    if not kind:
        problems.append('screen.kind must be one of %s' % ', '.join(SCREEN_KINDS))
    fields, seen = [], set()
    for f in (scr.get('fields') if isinstance(scr.get('fields'), list) else [])[:8]:
        if not isinstance(f, dict) or f.get('role') not in ROLES:
            problems.append('a field without a valid role')
            continue
        c = control(outline, f.get('ref'))
        why = field_problem(c, f['role'])
        if why:
            problems.append('%s %s: %s' % (f['role'], f.get('ref'), why))
            continue
        if f.get('ref') in seen:
            problems.append('%s is used twice' % f.get('ref'))
            continue
        seen.add(f.get('ref'))
        item = {'role': f['role'], 'label': str(c.get('label') or '')[:80], 'loc': loc_of(c)}
        if f['role'] == 'extra':
            label = str(f.get('label') or c.get('label') or c.get('name') or '')[:80]
            item.update(name=slug(f.get('name') or label), label=label, required=f.get('required') is not False,
                        secret=bool(f.get('secret')) or bool(SECRET_LIKE.search(label + ' ' + str(c.get('name') or '') + ' ' + str(c.get('id') or ''))),
                        control='select' if c.get('tag') == 'select' else 'combobox' if c.get('role') == 'combobox' else 'checkbox' if c.get('type') == 'checkbox' else 'text')
            if c.get('tag') == 'select':
                item['options_count'] = int(c.get('options_count') or 0)
                item['sample'] = [str(x)[:60] for x in (c.get('options') or [])[1:9]]
        fields.append(item)
    roles = [f['role'] for f in fields]
    if roles.count('user_id') > 1 or roles.count('password') > 1 or roles.count('extra') > 4:
        problems.append('too many fields of one kind (one user ID, one password, four extra fields)')
    if kind in ('identify', 'identify_password') and 'user_id' not in roles:
        problems.append('this screen kind needs the user ID box')
    if kind in ('identify_password', 'password') and 'password' not in roles:
        problems.append('this screen kind needs the password box')
    names = [f['name'] for f in fields if f['role'] == 'extra']
    if len(set(names)) != len(names):
        problems.append('two extra fields with the same name')
    submit = None
    sub = scr.get('submit')
    if isinstance(sub, dict) and sub.get('ref'):
        c = control(outline, sub.get('ref'))
        why = 'no such control' if not c else None if pressable(c) else 'not a button'
        if not why and SOCIAL.search(str(c.get('label') or '')):
            why = 'another company\'s sign-in'
        if why:
            problems.append('submit %s: %s' % (sub.get('ref'), why))
        else:
            submit = {'label': str(c.get('label') or '')[:80], 'loc': loc_of(c)}
    engine = 'okta' if answer.get('engine') == 'okta' or 'okta' in ((outline or {}).get('widgets') or []) else 'form'
    human = scr.get('human_check') if scr.get('human_check') in HUMAN else 'none'
    try:
        conf = max(0.0, min(1.0, float(answer.get('confidence'))))
    except (TypeError, ValueError):
        conf = 0.0
    m = {'v': V, 'engine': engine, 'start': str(start or '')[:500], 'path': [{'kind': p['kind'], 'loc': p['loc'], 'label': p.get('label', '')[:80]} for p in presses][:5],
         'screen': {'kind': kind or 'identify_password', 'fields': fields, 'submit': submit, 'human_check': human},
         'notes': re.sub(r'[\x00-\x1f\x7f<>]', ' ', str(answer.get('notes_for_owner') or ''))[:240], 'confidence': round(conf, 2), 'source': 'agent'}
    if not problems:
        why = validate(m)
        if why:
            problems.append(why)
    return m, problems


def build_from_draft(draft, start):
    """The machine's own reading (vault_driver.cjs DRAFT): the boxes it found and other empty boxes the form holds."""
    d = draft if isinstance(draft, dict) else {}
    fields = []
    for f in (d.get('fields') or [])[:2]:
        if isinstance(f, dict) and f.get('role') in ('user_id', 'password') and ok_loc(f.get('loc')):
            fields.append({'role': f['role'], 'label': str(f.get('label') or '')[:80], 'loc': {k: v for k, v in f['loc'].items() if k in LOC_KEYS}})
    names = set()
    for x in (d.get('extras') or [])[:4]:
        if not isinstance(x, dict) or not ok_loc(x.get('loc')):
            continue
        label = str(x.get('label') or '')[:80]
        name = slug(label)
        while name in names:
            name = (name + '_2')[:30]
        names.add(name)
        fields.append({'role': 'extra', 'name': name, 'label': label, 'required': True, 'secret': bool(SECRET_LIKE.search(label)),
                       'control': 'select' if x.get('control') == 'select' else 'text', 'options_count': int(x.get('options_count') or 0),
                       'sample': [str(s)[:60] for s in (x.get('sample') or [])[:8]], 'loc': {k: v for k, v in x['loc'].items() if k in LOC_KEYS}})
    sub = d.get('submit') if isinstance(d.get('submit'), dict) and ok_loc((d.get('submit') or {}).get('loc')) else None
    roles = [f['role'] for f in fields]
    kind = 'identify_password' if 'password' in roles and 'user_id' in roles else 'password' if 'password' in roles else 'identify'
    m = {'v': V, 'engine': 'form', 'start': str(start or '')[:500], 'path': [], 'screen': {'kind': kind, 'fields': fields,
         'submit': {'label': str(sub.get('label') or '')[:80], 'loc': sub['loc']} if sub else None, 'human_check': 'none'}, 'notes': '', 'confidence': 0.6, 'source': 'machine'}
    return m if not validate(m) and fields else None


def validate(m):
    """The shape check the machine also makes (signin_map.cjs validateMap). None when fine."""
    if not isinstance(m, dict) or m.get('v') != V or m.get('engine') not in ('form', 'okta'):
        return 'map: bad version or engine'
    if not isinstance(m.get('path'), list) or len(m['path']) > 5 or not all(isinstance(p, dict) and p.get('kind') in PATH_KINDS and ok_loc(p.get('loc')) for p in m['path']):
        return 'map: bad path'
    s = m.get('screen')
    if not isinstance(s, dict) or not isinstance(s.get('fields'), list) or len(s['fields']) > 6:
        return 'map: bad screen'
    for f in s['fields']:
        if not isinstance(f, dict) or f.get('role') not in ROLES or not ok_loc(f.get('loc')):
            return 'map: bad field'
        if f['role'] == 'extra' and not re.fullmatch(r'[a-z0-9_]{1,30}', str(f.get('name') or '')):
            return 'map: bad extra field name'
    if s.get('submit') is not None and not ok_loc((s.get('submit') or {}).get('loc')):
        return 'map: bad submit'
    if len(json.dumps(m)) > 12000:
        return 'map: too large'
    return None


def extras_of(m):
    return [f for f in ((m or {}).get('screen') or {}).get('fields') or [] if f.get('role') == 'extra']


def missing(m, plain, secret_names):
    """Required extra fields with no value yet: (plain ones, secret ones)."""
    p, s = [], []
    for f in extras_of(m):
        if not f.get('required', True):
            continue
        if f.get('secret'):
            if f['name'] not in (secret_names or ()):
                s.append(f)
        elif not (plain or {}).get(f['name']):
            p.append(f)
    return p, s


def describe(m):
    """The map in plain words, for the owner (dashboard and messages)."""
    if not m:
        return ''
    bits = []
    for p in m.get('path') or []:
        bits.append({'press_entry': 'press "%s"', 'press_tab': 'open the "%s" tab', 'dismiss_popup': 'close the pop-up with "%s"'}[p['kind']] % (p.get('label') or '?')[:40])
    names = {'user_id': 'your user ID', 'password': 'your password'}
    boxes = [names.get(f['role']) or ('%s (%s)' % (f.get('label') or f['name'], 'sealed' if f.get('secret') else 'kept as you gave it'))
             for f in m['screen']['fields']]
    kind = m['screen']['kind']
    bits.append(('type ' + ', '.join(boxes)) if boxes else 'find the form')
    if kind == 'identify':
        bits.append('then the password on the next page')
    if (m['screen'].get('submit') or {}).get('label'):
        bits.append('press "%s"' % m['screen']['submit']['label'][:40])
    if m['screen'].get('human_check') == 'box_a_person_ticks':
        bits.append('(an "I am human" box must be ticked by you)')
    if m.get('engine') == 'okta':
        bits.append('(an Okta sign-in: its own steps follow)')
    return '; '.join(bits)
