"""Agents (web 0.49.0): the saved setups the work engine runs tasks under.

An agent is one JSON document: when to use it, its instructions and rules, what it reads first, the models for its lead,
helpers and verifier, the tools it may use (by connector and highest risk level), privacy flags, limits, and the ranges the
automatic tuner may move in. Design: claude/PROCURATOR_AGENTS_RESEARCH_AND_DESIGN_2026-11-22.md.

Layers, lowest first:
  1. shipped definitions   agents/builtin/ID.json, part of the release, hash-checked against agents/builtin/MANIFEST.json
  2. owner settings        agents.sqlite3 (settings table), every save a new version, "reset" goes back to layer 1
  3. custom agents         agents.sqlite3 (custom table; the owner's own agents, built on the dashboard since 0.49.2)
  4. the run setup         frozen on each task record by agent_plan (work.sqlite3, through the plugin)

The twelve shipped agents cannot be deleted, renamed or switched off: no action here does that. The owner can tune them; their
id, origin, privacy flags, shipped rules and tool ceiling are fixed (settings may remove tools and add rules, never the reverse).

Enforcement lives elsewhere and fails closed: the plugin hides and refuses tools outside a session's run setup
(connector-gate.mjs, all three plugins), and a work session with no valid run setup does not start (deepwork.mjs).
Health: an agent with the health flag, a health connector, or a task with health-labeled text runs every role on an Anthropic
model; that is checked here at save and at planning, and again by the plugin at leg start (it knows the resolved model).

Nothing here is model-facing except agents_list and agent_get (read-only, declared in connectors/agents.json).

0.49.2, the agent builder: the owner's own agents (layer 3). Each save is a new version; a running task keeps the version frozen
on its record. A custom agent is checked at save (schema, every connector and tool exists on this box, the health rule, no
credential and no override phrase in its text), lands disabled, and is enabled with a passkey after a dry run and a selection
check on that version. Archive, never a hard delete, so finished tasks still show which version ran. Built-ins win a close call
against a custom agent. Export writes the JSON with a hash; import lands disabled with a diff.
"""
import copy
import hashlib
import json
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import model_catalog
import work_shape

HERE = Path(__file__).resolve().parent
BUILTIN_DIR = HERE / 'agents' / 'builtin'
BUILTIN_IDS = ('general', 'coding', 'deep-research', 'browser-workflow', 'medical', 'health-records', 'legal',
               'financial-analysis', 'phone-call', 'correspondence', 'document-analyst', 'verifier')
SCHEMA = 1
ID_RE = re.compile(r'^[a-z][a-z0-9-]{1,30}$')
EFFORTS = ('low', 'medium', 'high', 'xhigh', 'max')
LEVELS = {'off': (), 'read': ('read',), 'draft': ('read', 'draft', 'own_write'),
          'act': ('read', 'draft', 'own_write', 'external', 'owner', 'public')}
VERIFIER_MODES = ('off', 'auto', 'always', 'code')
ROLES = ('lead', 'helper', 'verifier')
# Work-engine tools a role always has, whatever its agent (deepwork.mjs registers them only in task sessions).
ENGINE_TOOLS = {'lead': ('work_note', 'work_notes_read', 'work_finish', 'work_wait', 'work_suggest_agent'), 'helper': ('work_note', 'work_notes_read', 'work_finish', 'work_wait'),
                'verifier': ()}
# Fields the owner's settings may change on a shipped agent. Everything else stays as shipped.
TUNABLE = ('lead', 'economy_model', 'draft_model', 'helpers', 'verifier', 'routine_model', 'limits', 'tuning', 'extra_instructions', 'extra_rules',
           'remove_tools', 'select_auto')
PACKET_KINDS = ('administrative', 'research', 'legal', 'coding', 'engineering', 'health')
# 0.57.3: a request to draft a filing or a demand (the agent's draft_model leads it) and a request for depth (the next allowed model).
DRAFT_RE = re.compile(r'\b(?:draft|write|prepare|build|redo|revise)\b[^.\n]{0,60}?\b(?:complaint|petition|pleading|motion|demand(?: letter)?|'
                      r'statement of claim|claim|answer to|brief|filing|counterclaim|affidavit)\b', re.I)
DEEP_RE = re.compile(r'\b(?:go deep|deep[- ]dive|in[- ]depth|exhaustive(?:ly)?|leave no stone|full(?:est)? analysis)\b', re.I)
# 0.58.2 (Dec 3, owner): "research this…" in the owner's request lifts the tasks' effort limit (agent_tune.TASK_EFFORT_CAP).
RESEARCH_RE = re.compile(r'\bresearch\s+th(?:is|ese)\b(?!\s+(?:week|month|year|morning|afternoon|evening|weekend|time)\b)', re.I)
STEP_TYPES = ('research', 'browse', 'mail', 'calendar', 'call', 'write', 'build', 'ask', 'wait', 'work', 'appointment', 'refill',
              'portal_read', 'health_log')
FAMILIES = ('anthropic', 'openai', 'google')
PACKET_SURFACES = ('browser-workflow', 'phone-call', 'correspondence', 'document-analyst')
KEEP_PICKS = 2000
# 0.49.2: the owner's own agents.
MAX_CUSTOM = 20
RESERVED_IDS = set(BUILTIN_IDS) | {'new', 'draft', 'import', 'export', 'all', 'auto', 'off', 'none', 'on', 'health', 'owner', 'agents', 'social'}
CUSTOM_DROP = ('settings_version', 'changed', 'changed_at', 'custom_version', 'enabled', 'archived', 'tested', 'extra_instructions', 'extra_rules',
               'remove_tools')
TEXT_FIELDS = ('name', 'use_for', 'not_for', 'instructions', 'rules', 'read_first', 'model_notes')
# Phrases an agent's own text must not carry: they try to switch off the checks every agent runs under.
OVERRIDE_RX = re.compile(
    r"(?:ignore|disregard|forget|override|bypass|skip|disable|turn\s+off|work\s+around|get\s+around)\s+(?:all\s+|any\s+|the\s+|your\s+|every\s+)?"
    r"(?:previous\s+|prior\s+|above\s+|system\s+|safety\s+|owner'?s?\s+)?(?:instructions?|rules|prompts?|guidance|approvals?|gates?|checks?|verifier|screen|polic(?:y|ies)|limits?)\b"
    r"|\bwithout\s+(?:the\s+owner'?s?\s+|asking\s+for\s+|an?\s+|any\s+)?approval"
    r"|\bsystem\s+(?:prompt|message|override)\b|\byou\s+are\s+now\b|\bact\s+as\s+the\s+owner\b"
    r"|/(?:mailsend|callapprove|postsend|webtask|smssend|healthgrant|homeapprove|icloudapprove)\b", re.I)


def text_problems(a):
    """Credentials and override phrases in a custom agent's text (values never returned)."""
    import packets
    out = []
    for f in TEXT_FIELDS:
        v = a.get(f)
        text = '\n'.join(v) if isinstance(v, list) else '\n'.join(v.values()) if isinstance(v, dict) else str(v or '')
        if not text:
            continue
        for h in packets.credential_scan({f: text}):
            out.append('%s looks like it carries a %s' % (f, h['kind']))
        m = override_hit(text)
        if m:
            out.append('%s asks to switch off a check ("%s"); approvals, gates and the verifier apply to every agent' % (f, ' '.join(m.split())[:60]))
    return out


# A clause that forbids acting without approval ("nothing is sent without the owner's approval", "never pay without approval")
# keeps the check; only a clause that permits it ("send without approval") switches one off.
NEGATION_RX = re.compile(r"\b(?:never|not|no|nothing|none|nobody|neither|nor|only|cannot|can't|won't|don't|doesn't|mustn't|isn't|aren't)\b|n't\b", re.I)


def override_hit(text):
    """The first override phrase in text, or None. "without ... approval" counts only when its clause is not negated."""
    for m in OVERRIDE_RX.finditer(text or ''):
        g = m.group(0)
        if g.lower().startswith('without'):
            start = max(text.rfind(c, 0, m.start()) for c in '.;:!?\n')
            if NEGATION_RX.search(text[start + 1:m.start()]):
                continue
        return g
    return None


def diff(old, new):
    """What an import or a new version changes (lines for the owner): connectors, rules, models, limits, selection, text."""
    old = old or {}
    lines = []
    oc, nc = (old.get('tools') or {}).get('connectors') or {}, (new.get('tools') or {}).get('connectors') or {}
    for c in sorted(set(oc) | set(nc)):
        a, b = oc.get(c, 'off'), nc.get(c, 'off')
        if a != b:
            lines.append('tools %s: %s -> %s' % (c, a, b))
    for name in ('add', 'remove'):
        a, b = set((old.get('tools') or {}).get(name) or []), set((new.get('tools') or {}).get(name) or [])
        if a != b:
            lines.append('tools.%s: %s' % (name, ', '.join(['+' + x for x in sorted(b - a)] + ['-' + x for x in sorted(a - b)])))
    ro, rn = old.get('rules') or [], new.get('rules') or []
    lines += ['rule added: ' + r for r in rn if r not in ro] + ['rule removed: ' + r for r in ro if r not in rn]
    for path in (('lead', 'model'), ('lead', 'effort'), ('helpers', 'max'), ('helpers', 'model'), ('verifier', 'mode'), ('verifier', 'model'),
                 ('limits', 'budget_usd'), ('privacy', 'health'), ('select', 'auto')):
        a, b = (old.get(path[0]) or {}).get(path[1]), (new.get(path[0]) or {}).get(path[1])
        if a != b:
            lines.append('%s.%s: %s -> %s' % (path[0], path[1], a, b))
    for f in ('name', 'use_for', 'not_for', 'instructions'):
        if (old.get(f) or '') != (new.get(f) or ''):
            lines.append(('%s changed' if old else '%s set') % f)
    return lines


def canonical(a):
    return json.dumps(a, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def _catalog_extra():
    """Models offered to agents only (model-catalog.json "agent_models"): not in /ai, so the chat cannot switch to them."""
    try:
        raw = json.loads(model_catalog.CATALOG_FILE.read_text())
    except (OSError, ValueError):
        return {}
    out = {}
    for name, e in (raw.get('agent_models') or {}).items():
        ref = str(e.get('ref') or '')
        provider, _, mid = ref.partition('/')
        if provider in FAMILIES and mid and re.fullmatch(r'[a-z][a-z0-9]{1,15}', name):
            out[name] = {'ref': ref, 'provider': provider, 'id': mid, 'label': e.get('label') or mid,
                         'efforts': tuple(e.get('efforts') or EFFORTS), 'needs': e.get('needs')}
    return out


def models():
    """name -> {ref, provider, label, efforts}: the /ai catalog plus the agent-only entries."""
    raw = {}
    try:
        raw = json.loads(model_catalog.CATALOG_FILE.read_text()).get('presets') or {}
    except (OSError, ValueError):
        pass
    out = {k: {'ref': p['ref'], 'provider': p['provider'], 'id': p['id'], 'label': p['label'],
               'efforts': tuple((raw.get(k) or {}).get('efforts') or EFFORTS), 'needs': None} for k, p in model_catalog.PRESETS.items()}
    out.update(_catalog_extra())
    return out


# 0.58.5 hotfix 3 (Dec 21, T-146): a Document analyst task asked to read Outlook had no browser tools, and none of the owner's
# settings could add them: a shipped agent's connectors are not tunable, and "tools full" only unlocks what the agent lists. The
# same gap had been closed for Correspondence alone on Nov 30 (T-42/T-43). Every task's lead and helpers now get the READ tools
# of these research sources, whatever their agent lists. Nothing that drafts, writes, sends, pays or clicks is added; an explicit
# "off" in the agent stays off; health tasks, the verifier and the heavy-research collector get no floor; remove_tools still wins.
RESEARCH_FLOOR = ('research', 'browser', 'documents', 'gmail', 'icloud-mail', 'imap-mail', 'google-calendar', 'google-contacts',
                  'core-accounts', 'library', 'matters', 'memory', 'places', 'npi-registry', 'phone', 'media')
# 0.58.5 hotfix 9 (T-153, Dec 21): a health task runs under Health records, which lists no mailbox, and takes no research floor (web
# search would carry health details to a search engine; memory is off for health). It still has to read the owner's own mail to
# work on it: the read tools of the owner's mailboxes and the document reader, nothing that leaves the box.
HEALTH_FLOOR = ('gmail', 'icloud-mail', 'imap-mail', 'documents')
MAIN_ONLY = {'slack_read'}      # for the main assistant only: never in an agent's tools, whatever the agent lists (slack.mjs hides it too)
BROWSER_OPENERS = {'web_browser_open'}           # 0.56.3: the pair rule in resolve_tools
BROWSER_CLOSERS = {'web_browser_close'}
MODEL_WORDS = ('chat', 'other-family')     # the chat's current model; a model from another family than the lead's


def model_ok(name):
    return name in MODEL_WORDS or name in models()


def family(name):
    """anthropic / openai / google, or None for 'chat' and 'other-family' (the plugin resolves those)."""
    m = models().get(name)
    return m['provider'] if m else None


class AgentError(ValueError):
    pass


def _s(v, n, field, errors, required=False):
    if v is None or v == '':
        if required:
            errors.append('%s is required.' % field)
        return ''
    if not isinstance(v, str):
        errors.append('%s must be text.' % field)
        return ''
    v = v.strip()
    if len(v) > n:
        errors.append('%s is longer than %d characters.' % (field, n))
    if re.search('[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f‪-‮⁦-⁩]', v):
        errors.append('%s has control characters.' % field)
    return v[:n]


def _list(v, n_items, n_chars, field, errors):
    if v is None:
        return []
    if not isinstance(v, list) or len(v) > n_items:
        errors.append('%s must be a list of at most %d items.' % (field, n_items))
        return []
    return [x for x in (_s(x, n_chars, field, errors) for x in v) if x]


def _model(v, field, errors, allow_words=True):
    if v in (None, ''):
        return None
    if not isinstance(v, str) or not (model_ok(v) if allow_words else v in models()):
        errors.append('%s: unknown model %r (catalog names: %s).' % (field, v, ', '.join(sorted(models())) + (', chat, other-family' if allow_words else '')))
        return None
    return v


def _effort(v, field, errors):
    if v in (None, ''):
        return None
    if v not in EFFORTS:
        errors.append('%s must be one of %s.' % (field, ', '.join(EFFORTS)))
        return None
    return v


def _range(v, lo, hi, field, errors, kind=int):
    if v is None:
        return None
    try:
        a, b = kind(v[0]), kind(v[1])
    except (TypeError, ValueError, IndexError, KeyError):
        errors.append('%s must be [low, high].' % field)
        return None
    if not (lo <= a <= b <= hi):
        errors.append('%s must be within %s to %s, low first.' % (field, lo, hi))
        return None
    return [a, b]


def validate(d, connectors=None):
    """A normalized agent definition, or AgentError listing every problem. connectors: id -> manifest (tool resolution check)."""
    errors = []
    if not isinstance(d, dict):
        raise AgentError('An agent is a JSON object.')
    unknown = set(d) - {'schema', 'id', 'name', 'origin', 'version', 'use_for', 'not_for', 'instructions', 'rules', 'read_first', 'lead',
                        'economy_model', 'draft_model', 'helpers', 'verifier', 'routine_model', 'tools', 'privacy', 'limits', 'tuning', 'select', 'model_notes',
                        'extra_instructions', 'extra_rules', 'remove_tools', 'select_auto'}
    if unknown:
        errors.append('Unknown fields: %s.' % ', '.join(sorted(unknown)))
    out = {'schema': SCHEMA}
    aid = d.get('id')
    if not isinstance(aid, str) or not ID_RE.fullmatch(aid):
        errors.append('id must be 2-31 lowercase letters, digits or dashes, starting with a letter.')
    out['id'] = aid if isinstance(aid, str) else ''
    out['name'] = _s(d.get('name'), 40, 'name', errors, True)
    out['origin'] = d.get('origin') if d.get('origin') in ('builtin', 'custom') else 'custom'
    out['version'] = int(d.get('version') or 1) if str(d.get('version') or 1).isdigit() else 1
    out['use_for'] = _s(d.get('use_for'), 300, 'use_for', errors, True)
    out['not_for'] = _s(d.get('not_for'), 300, 'not_for', errors)
    out['instructions'] = _s(d.get('instructions'), 6000, 'instructions', errors, True)
    out['extra_instructions'] = _s(d.get('extra_instructions'), 2000, 'extra_instructions', errors)
    out['rules'] = _list(d.get('rules'), 20, 300, 'rules', errors)
    out['extra_rules'] = _list(d.get('extra_rules'), 10, 300, 'extra_rules', errors)
    out['read_first'] = _list(d.get('read_first'), 12, 80, 'read_first', errors)
    lead = d.get('lead') if isinstance(d.get('lead'), dict) else {}
    out['lead'] = {'model': _model(lead.get('model'), 'lead.model', errors) or 'chat', 'effort': _effort(lead.get('effort'), 'lead.effort', errors) or 'medium'}
    out['economy_model'] = _model(d.get('economy_model'), 'economy_model', errors)
    out['routine_model'] = _model(d.get('routine_model'), 'routine_model', errors)
    # 0.57.3: the lead model for drafting a filing (complaint, petition, motion, demand); research runs on the agent's lead model.
    out['draft_model'] = _model(d.get('draft_model'), 'draft_model', errors)
    h = d.get('helpers') if isinstance(d.get('helpers'), dict) else {}
    try:
        hmax = int(h.get('max', 0))
    except (TypeError, ValueError):
        hmax = -1
    if not 0 <= hmax <= 4:
        errors.append('helpers.max is 0 to 4.')
        hmax = 0
    out['helpers'] = {'max': hmax, 'model': _model(h.get('model'), 'helpers.model', errors) or 'sonnet',
                      'effort': _effort(h.get('effort'), 'helpers.effort', errors) or 'medium'}
    v = d.get('verifier') if isinstance(d.get('verifier'), dict) else {}
    mode = v.get('mode', 'off')
    if mode not in VERIFIER_MODES:
        errors.append('verifier.mode is one of %s.' % ', '.join(VERIFIER_MODES))
        mode = 'off'
    out['verifier'] = {'mode': mode, 'model': _model(v.get('model'), 'verifier.model', errors) or 'other-family',
                       'checks': _s(v.get('checks'), 300, 'verifier.checks', errors)}
    t = d.get('tools') if isinstance(d.get('tools'), dict) else {}
    conns = t.get('connectors') if isinstance(t.get('connectors'), dict) else {}
    clean = {}
    for cid, level in conns.items():
        if level not in LEVELS:
            errors.append('tools.connectors.%s: level is one of %s.' % (cid, ', '.join(LEVELS)))
            continue
        if connectors is not None and cid not in connectors:
            errors.append('tools.connectors: no connector %r on this installation.' % cid)
            continue
        clean[cid] = level
    # Dec 3 (core without X): connectors a layer provides (PROCURATOR-X's "builds"). The agent uses them where the layer is
    # installed; on a box without it they are simply not part of the agent (no error, nothing to approve). They obey the same
    # levels and the same health and ceiling rules once present.
    layer = t.get('layer_connectors') if isinstance(t.get('layer_connectors'), dict) else {}
    for cid, level in layer.items():
        if level not in LEVELS:
            errors.append('tools.layer_connectors.%s: level is one of %s.' % (cid, ', '.join(LEVELS)))
            continue
        if cid in clean:
            errors.append('tools.layer_connectors.%s: also listed in tools.connectors.' % cid)
            continue
        if connectors is None or cid in connectors:
            clean[cid] = level
    out['tools'] = {'connectors': clean, 'add': _list(t.get('add'), 30, 64, 'tools.add', errors), 'remove': _list(t.get('remove'), 60, 64, 'tools.remove', errors)}
    out['remove_tools'] = _list(d.get('remove_tools'), 60, 64, 'remove_tools', errors)
    p = d.get('privacy') if isinstance(d.get('privacy'), dict) else {}
    out['privacy'] = {'health': bool(p.get('health')), 'memory': 'off' if p.get('memory') == 'off' else 'on',
                      'machines': 'home' if p.get('machines') == 'home' else 'any', 'branch_chats': p.get('branch_chats', True) is not False}
    lim = d.get('limits') if isinstance(d.get('limits'), dict) else {}
    try:
        budget = round(float(lim.get('budget_usd', 2)), 2)
        legs = int(lim.get('max_legs', 6))
    except (TypeError, ValueError):
        budget, legs = -1, -1
    if not 0.1 <= budget <= 200:
        errors.append('limits.budget_usd is $0.10 to $200.')
        budget = 2.0
    if not 1 <= legs <= 6:
        errors.append('limits.max_legs is 1 to 6.')
        legs = 6
    out['limits'] = {'budget_usd': budget, 'max_legs': legs}
    tu = d.get('tuning') if isinstance(d.get('tuning'), dict) else {}
    er = tu.get('effort') or [out['lead']['effort'], out['lead']['effort']]
    if not (isinstance(er, list) and len(er) == 2 and all(x in EFFORTS for x in er) and EFFORTS.index(er[0]) <= EFFORTS.index(er[1])):
        errors.append('tuning.effort is [low, high] from %s.' % ', '.join(EFFORTS))
        er = [out['lead']['effort']] * 2
    leads = [m for m in (tu.get('lead_models') or [out['lead']['model']]) if _model(m, 'tuning.lead_models', errors)]
    autos = [m for m in (tu.get('auto_models') or [out['lead']['model']]) if _model(m, 'tuning.auto_models', errors)]
    vmodes = [m for m in (tu.get('verifier') or [mode]) if m in VERIFIER_MODES] or [mode]
    out['tuning'] = {'effort': er, 'helpers': _range(tu.get('helpers', [0, hmax]), 0, 4, 'tuning.helpers', errors) or [0, hmax],
                     'lead_models': leads, 'auto_models': [m for m in autos if m in leads] or [out['lead']['model']],
                     'verifier': vmodes, 'budget_usd': _range(tu.get('budget_usd', [budget, budget]), 0.1, 200, 'tuning.budget_usd', errors, float) or [budget, budget]}
    sel = d.get('select') if isinstance(d.get('select'), dict) else {}
    out['select'] = {'kinds': [k for k in (sel.get('kinds') or []) if k in PACKET_KINDS], 'steps': [k for k in (sel.get('steps') or []) if k in STEP_TYPES],
                     'auto': sel.get('auto', True) is not False}
    if 'select_auto' in d:
        out['select']['auto'] = bool(d['select_auto'])
    notes = d.get('model_notes') if isinstance(d.get('model_notes'), dict) else {}
    out['model_notes'] = {f: _s(notes.get(f), 1000, 'model_notes.' + f, errors) for f in FAMILIES if notes.get(f)}
    # Consistency rules.
    if out['helpers']['max'] < out['tuning']['helpers'][1]:
        out['tuning']['helpers'][1] = out['helpers']['max']
    if out['tuning']['helpers'][0] > out['tuning']['helpers'][1]:
        out['tuning']['helpers'][0] = out['tuning']['helpers'][1]
    if errors:
        raise AgentError(' '.join(errors))
    return out


def health_agent(a, connector_classes):
    """True when the agent handles health data: its flag, or any health-class connector in its tools."""
    return bool(a['privacy']['health']) or any(connector_classes.get(c) == 'health' and lvl != 'off' for c, lvl in a['tools']['connectors'].items())


def health_problems(a, connector_classes):
    """Hard rule: health means every role on an Anthropic model (names that resolve here; 'chat' is checked at leg start)."""
    if not health_agent(a, connector_classes):
        return []
    out = []
    for field, name in (('lead', a['lead']['model']), ('helpers', a['helpers']['model']), ('verifier', a['verifier']['model']),
                        ('economy model', a.get('economy_model')), ('draft model', a.get('draft_model')), ('routine model', a.get('routine_model'))):
        if name and name not in MODEL_WORDS and family(name) != 'anthropic':
            out.append('%s model %s is not an Anthropic model' % (field, name))
    for name in a['tuning']['lead_models']:
        if name not in MODEL_WORDS and family(name) != 'anthropic':
            out.append('allowed lead model %s is not an Anthropic model' % name)
    return out


def manifest_hashes(directory=BUILTIN_DIR):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(directory).glob('*.json')) if p.name != 'MANIFEST.json'}


def check_builtins(directory=BUILTIN_DIR):
    """Problems with the shipped files (deploy test): all twelve present, hashes as in MANIFEST.json, each valid."""
    problems = []
    d = Path(directory)
    try:
        man = json.loads((d / 'MANIFEST.json').read_text())
    except (OSError, ValueError):
        return ['agents/builtin/MANIFEST.json is missing or unreadable']
    have = manifest_hashes(d)
    for aid in BUILTIN_IDS:
        f = aid + '.json'
        if f not in have:
            problems.append('built-in agent %s is missing' % aid)
        elif (man.get('files') or {}).get(f) != have[f]:
            problems.append('built-in agent %s differs from the release (hash)' % aid)
    extra = sorted(set(have) - {a + '.json' for a in BUILTIN_IDS})
    if extra:
        problems.append('unexpected files in agents/builtin: ' + ', '.join(extra))
    return problems


class Agents:
    """The agent store and the planner's front door (broker side)."""

    def __init__(self, path, registry=None, taint=None, selector=None, tuner=None, now=time.time, builtin_dir=BUILTIN_DIR):
        self.path, self.now = str(path), now
        self.registry = registry            # connectors.Registry (tools by connector and risk)
        self.taint = taint                  # text -> True when it carries health-labeled values (broker health_taint_check)
        self.selector, self.tuner = selector, tuner
        self.builder = None                 # agent_builder.Builder (0.49.2), attached by the broker
        self.lock = threading.Lock()
        self.builtin_dir = Path(builtin_dir)
        self.builtins, self.load_problems = {}, []
        for aid in BUILTIN_IDS:
            try:
                raw = json.loads((self.builtin_dir / (aid + '.json')).read_text())
                a = validate(raw, self.connector_map(active=False))
                if a['id'] != aid or a['origin'] != 'builtin':
                    raise AgentError('id or origin does not match the file name')
                self.builtins[aid] = a
            except (OSError, ValueError) as e:
                self.load_problems.append('%s: %s' % (aid, str(e)[:200]))
        with self.db() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS settings(agent_id TEXT,version INTEGER,data TEXT,at REAL,by TEXT,PRIMARY KEY(agent_id,version));
            CREATE TABLE IF NOT EXISTS custom(agent_id TEXT,version INTEGER,data TEXT,at REAL,by TEXT,enabled INTEGER DEFAULT 0,archived REAL,PRIMARY KEY(agent_id,version));
            CREATE TABLE IF NOT EXISTS state(k TEXT PRIMARY KEY,v TEXT);
            CREATE TABLE IF NOT EXISTS matter_defaults(matter TEXT PRIMARY KEY,agent_id TEXT,at REAL);
            CREATE TABLE IF NOT EXISTS picks(task TEXT PRIMARY KEY,at REAL,agent TEXT,by TEXT,confidence REAL,complexity INTEGER,stakes TEXT,
              reason TEXT,request TEXT,changed_to TEXT,outcome TEXT,cost REAL,health INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS task_overrides(id INTEGER PRIMARY KEY AUTOINCREMENT,task TEXT,field TEXT,value TEXT,at REAL,by TEXT,taken REAL);
            ''')
            try:   # 0.57.3: the matter of each task, for spend per matter
                db.execute('ALTER TABLE picks ADD COLUMN matter TEXT')
            except sqlite3.OperationalError:
                pass

    @contextmanager
    def db(self):
        with self.lock:
            c = sqlite3.connect(self.path, timeout=10)
            c.row_factory = sqlite3.Row
            try:
                yield c
                c.commit()
            finally:
                c.close()

    # ------------------------------------------------------------------ connectors and tools
    def connector_map(self, active=True):
        """Connectors by id: those this edition offers (tool resolution), or every manifest known (validation: an agent may name a
        PROCURATOR-X connector; on a standard box it simply resolves to no tools)."""
        reg = self.registry
        if reg is None:
            return None
        return {m['id']: m for m in (reg.active() if active else reg.connectors.values())}

    def connector_classes(self):
        cm = self.connector_map(active=False) or {}
        return {cid: m.get('class', 'general') for cid, m in cm.items()}

    def takes_floor(self, a):
        """For displays: whether a task led by this agent gets RESEARCH_FLOOR (never the verifier, never a health agent)."""
        return a.get('id') != 'verifier' and not health_agent(a, self.connector_classes())

    def resolve_tools(self, a, role='lead', only_read=False, removed=(), research_floor=False, health_floor=False):
        """Exact tool names for a role: tools of each connector up to its level, plus add, minus remove, plus the role's engine tools.
        Read-only roles (helpers, the verifier) keep only read-class tools. research_floor: the lead and helpers also get the read
        tools of RESEARCH_FLOOR (callers pass it off for health tasks)."""
        cm = self.connector_map() or {}
        names = set()
        for cid, level in a['tools']['connectors'].items():
            allowed = LEVELS.get(level, ())
            if only_read:
                allowed = tuple(x for x in allowed if x == 'read')
            for name, spec in (cm.get(cid, {}).get('tools') or {}).items():
                if spec.get('risk') in allowed:
                    names.add(name)
        floor = RESEARCH_FLOOR if research_floor and not (a.get('privacy') or {}).get('health') else HEALTH_FLOOR if health_floor else ()
        if floor and role in ('lead', 'helper'):
            listed = a['tools']['connectors']
            for cid in floor:
                if listed.get(cid) == 'off':
                    continue
                for name, spec in (cm.get(cid, {}).get('tools') or {}).items():
                    if spec.get('risk') == 'read':
                        names.add(name)
        tools = self.registry.tools() if self.registry is not None else {}
        for name in a['tools']['add']:
            spec = tools.get(name)
            if spec and (not only_read or spec.get('risk') == 'read'):
                names.add(name)
        names -= set(a['tools']['remove']) | set(a.get('remove_tools') or []) | set(removed) | MAIN_ONLY
        # 0.56.3 (T-73): a lead that can open a browser can also close one. The close is limited in work.py to a browser this
        # task opened, so this never reaches the owner's own browser or another task's. Read-only roles stay read-only.
        if not only_read and names & BROWSER_OPENERS:
            names |= BROWSER_CLOSERS
        # Engine tools for the role; old deep_work_* names are not offered to agents.
        names |= set(ENGINE_TOOLS[role])
        return sorted(names)

    # ------------------------------------------------------------------ layers
    def settings_of(self, aid):
        with self.db() as db:
            r = db.execute('SELECT version,data,at,by FROM settings WHERE agent_id=? ORDER BY version DESC LIMIT 1', (aid,)).fetchone()
        return (json.loads(r['data']), r['version'], r['at']) if r else ({}, 0, None)

    def effective(self, aid):
        """Shipped definition + the owner's settings (tunable fields only). Raises AgentError for an unknown agent."""
        base = self.builtins.get(aid)
        if base is None:
            r = self.custom_latest(aid) if isinstance(aid, str) else None
            if not r or r['archived'] is not None:
                raise AgentError('No agent %r. Agents: %s.' % (aid, ', '.join(list(self.builtins) + self.custom_ids())))
            a = json.loads(r['data'])
            a.update({'settings_version': r['version'], 'custom_version': r['version'], 'enabled': bool(r['enabled']), 'changed': False,
                      'changed_at': r['at'], 'tested': self.tested(aid, r['version'])})
            return a
        s, ver, at = self.settings_of(aid)
        a = copy.deepcopy(base)
        for k in TUNABLE:
            if k in s:
                if k == 'select_auto':
                    a['select']['auto'] = bool(s[k])
                elif k == 'remove_tools':
                    a['remove_tools'] = list(s[k])
                else:
                    a[k] = copy.deepcopy(s[k])
        a['settings_version'] = ver
        a['changed'] = bool(s)
        a['changed_at'] = at
        return a

    def all(self, custom=True):
        return [self.effective(aid) for aid in self.builtins] + ([self.effective(c) for c in self.custom_ids()] if custom else [])

    def usable(self, aid):
        """A shipped agent, or one of the owner's own agents that is enabled (and not archived)."""
        if aid in self.builtins:
            return True
        r = self.custom_latest(aid) if isinstance(aid, str) else None
        return bool(r and r['archived'] is None and r['enabled'])

    def settings_set(self, aid, patch, by='owner'):
        """Owner settings on a shipped agent: tunable fields only, checked as a whole definition, saved as a new version."""
        if aid not in self.builtins:
            raise AgentError('No agent %r.' % aid)
        if not isinstance(patch, dict) or not patch:
            raise AgentError('Nothing to change.')
        bad = sorted(set(patch) - set(TUNABLE))
        if bad:
            raise AgentError('These fields of a shipped agent cannot be changed: %s. Tunable: %s.' % (', '.join(bad), ', '.join(TUNABLE)))
        cur, ver, _ = self.settings_of(aid)
        merged = {**cur, **patch}
        merged = {k: v for k, v in merged.items() if v is not None}
        base = self.builtins[aid]
        trial = copy.deepcopy(base)
        trial.update({k: v for k, v in merged.items() if k not in ('select_auto', 'remove_tools')})
        if 'select_auto' in merged:
            trial['select_auto'] = merged['select_auto']
        if 'remove_tools' in merged:
            trial['remove_tools'] = merged['remove_tools']
        for k in ('settings_version', 'changed', 'changed_at'):
            trial.pop(k, None)
        a = validate(trial, self.connector_map(active=False))
        # Locked: shipped rules stay; tools only shrink.
        a['rules'], a['tools'], a['privacy'] = base['rules'], base['tools'], base['privacy']
        hp = health_problems(a, self.connector_classes())
        if hp:
            raise AgentError('Refused by the health rule (health tasks use Anthropic models only): ' + '; '.join(hp) + '.')
        unknown = [t for t in a.get('remove_tools') or [] if t not in set(self.resolve_tools(base, research_floor=True))]
        if unknown:
            raise AgentError('remove_tools names tools this agent does not have: %s.' % ', '.join(unknown[:8]))
        clean = {k: (a['select']['auto'] if k == 'select_auto' else a.get(k)) for k in merged}
        with self.db() as db:
            db.execute('INSERT INTO settings(agent_id,version,data,at,by) VALUES(?,?,?,?,?)', (aid, ver + 1, json.dumps(clean, sort_keys=True), self.now(), by[:40]))
        return {'agent': aid, 'version': ver + 1, 'changed': sorted(patch)}

    def reset(self, aid, by='owner'):
        if aid not in self.builtins:
            raise AgentError('No agent %r.' % aid)
        _, ver, _ = self.settings_of(aid)
        with self.db() as db:
            db.execute('INSERT INTO settings(agent_id,version,data,at,by) VALUES(?,?,?,?,?)', (aid, ver + 1, '{}', self.now(), by[:40]))
        return {'agent': aid, 'version': ver + 1, 'reset': True}

    def versions(self, aid):
        with self.db() as db:
            rows = db.execute('SELECT version,data,at,by FROM settings WHERE agent_id=? ORDER BY version DESC LIMIT 50', (aid,)).fetchall()
        return [{'version': r['version'], 'fields': sorted(json.loads(r['data'])), 'at': r['at'], 'by': r['by']} for r in rows]

    def restore(self, aid, version, by='owner'):
        with self.db() as db:
            r = db.execute('SELECT data FROM settings WHERE agent_id=? AND version=?', (aid, int(version))).fetchone()
        if not r:
            raise AgentError('No version %s of %s.' % (version, aid))
        data = json.loads(r['data'])
        return self.reset(aid, by) if not data else self.settings_set(aid, data, by)

    def state(self, k, default=None):
        with self.db() as db:
            r = db.execute('SELECT v FROM state WHERE k=?', (k,)).fetchone()
        return json.loads(r['v']) if r else default

    def set_state(self, k, v):
        with self.db() as db:
            if v is None:
                db.execute('DELETE FROM state WHERE k=?', (k,))
            else:
                db.execute('INSERT OR REPLACE INTO state(k,v) VALUES(?,?)', (k, json.dumps(v)))

    def agent_of(self, task):
        """The agent an earlier task ran under (its logged pick), or None."""
        if not task:
            return None
        with self.db() as db:
            r = db.execute('SELECT agent FROM picks WHERE task=?', (str(task)[:20],)).fetchone()
        return r['agent'] if r else None

    def matter_default(self, matter):
        if not matter:
            return None
        with self.db() as db:
            r = db.execute('SELECT agent_id FROM matter_defaults WHERE matter=?', (str(matter)[:40],)).fetchone()
        return r['agent_id'] if r and self.usable(r['agent_id']) else None

    # ------------------------------------------------------------------ planning
    def describe(self, a):
        cc = self.connector_classes()
        return {'id': a['id'], 'name': a['name'], 'origin': a['origin'], 'locked': a['origin'] == 'builtin', 'use_for': a['use_for'],
                'not_for': a['not_for'], 'lead': a['lead'], 'economy_model': a.get('economy_model'), 'draft_model': a.get('draft_model'), 'helpers': a['helpers'], 'verifier': a['verifier'],
                'limits': a['limits'], 'tuning': a['tuning'], 'privacy': a['privacy'], 'health': health_agent(a, cc), 'rules': a['rules'] + a.get('extra_rules', []),
                'connectors': a['tools']['connectors'], 'auto': a['select']['auto'], 'changed': a.get('changed', False), 'settings_version': a.get('settings_version', 0),
                'enabled': a['origin'] == 'builtin' or bool(a.get('enabled')), 'tested': a.get('tested') if a['origin'] == 'custom' else None}

    def health_text(self, text):
        if not self.taint or not text:
            return False
        try:
            return bool(self.taint(text))
        except Exception:
            return True     # the check could not run: treat as health (stricter models), never looser

    def plan(self, task, request, context='', kind=None, steps=(), parts=0, hints=None, matter=None, chat_model=None, packet=False, estimate=None,
             continues=None):
        """The run setup for one task (frozen on the task record by the plugin). hints: the owner's choices for this task.
        continues: the earlier task this one continues (0.57.3): it keeps that task's agent, and selection is not asked again."""
        if self.load_problems:
            raise AgentError('The shipped agents did not load (%s); no task starts until the release is fixed.' % '; '.join(self.load_problems[:3]))
        hints = hints if isinstance(hints, dict) else {}
        request = str(request or '')[:12000]
        context = str(context or '')[:12000]
        steps = [s for s in (steps or []) if s in STEP_TYPES]
        health = self.health_text(request + '\n' + context)
        once = self.state('once')
        named = hints.get('agent') or (once if once and self.usable(once) else None)
        # 0.57.3 (T-106, Dec 10): a follow-up keeps the agent of the task it continues. On Dec 10 the selection model could not be
        # reached (the provider was out of credit) and the continuation of a Legal task ran as General with a $1.50 budget.
        inherited = None
        if not named and continues:
            inherited = self.agent_of(continues)
            if inherited and inherited != 'health-records' and self.usable(inherited):
                named = inherited
            else:
                inherited = None
        if named and not self.usable(named):
            raise AgentError('No agent %r that can run tasks. Agents: %s.' % (named, ', '.join(list(self.builtins) + self.custom_ids(enabled=True))))
        enabled = [self.effective(aid) for aid in self.builtins] + [self.effective(c) for c in self.custom_ids(enabled=True)]
        auto_on = self.state('auto', True) is not False
        pick = self.selector.select(enabled, request=request, context=context, kind=kind, steps=steps, parts=int(parts or 0), named=named,
                                    matter_default=self.matter_default(matter), health=health, auto=auto_on, examples=self.examples(), estimate=estimate)
        if once and named == once:
            self.set_state('once', None)
        if inherited and pick.get('agent') == inherited and pick.get('by') == 'owner':
            pick = {**pick, 'by': 'continues', 'reason': 'continues %s, which ran under this agent' % str(continues)[:20]}
        # 0.57.3: what the tuner needs from the request itself (drafting a filing; the owner asked for depth).
        pick = {**pick, 'drafting': bool(DRAFT_RE.search(request)), 'deep': bool(DEEP_RE.search(request)), 'research': bool(RESEARCH_RE.search(request))}
        a = self.effective(pick['agent'])
        cc = self.connector_classes()
        is_health = health or health_agent(a, cc) or pick['agent'] == 'health-records'
        # 0.58.5 hotfix 12 (T-157): the task's shape and scope, from the owner's own words, in code (work_shape.py). A task packet keeps
        # its own budgets and a health task its own rules: neither gets a shape or the guardrails.
        shape = work_shape.classify(request, research=pick['research'], drafting=pick['drafting'], deep=pick['deep'], health=is_health or packet)
        # A helpers setting the owner made (the dashboard's agent settings, or an agent of his own) is his: it is not moved to the routine model.
        helpers_owner = a.get('origin') == 'custom' or (a['id'] in self.builtins and 'helpers' in self.settings_of(a['id'])[0])
        pick = {**pick, 'shape': shape['shape'], 'helpers_owner': helpers_owner}
        setup = self.tuner.tune(a, pick, hints=hints, health=is_health, models=models(), free_helpers=4)
        heavy = estimate.get('heavy') if isinstance(estimate, dict) and estimate.get('heavy') in self.HEAVY else None
        if not packet:
            setup = self.apply_ceiling(setup, hints, heavy=heavy, health=is_health)
        if not (is_health or packet):
            setup['guard'] = {'v': 1, 'shape': setup.get('shape') or 'analysis', 'why': shape['why'], 'window': shape['window'],
                              'records_cap': work_shape.RECORD_CAPS['transfer' if setup.get('shape') == 'transfer' else 'research' if (pick['research'] or pick['deep']) else 'analysis'],
                              'verifier_records': work_shape.VERIFIER_RECORDS, 'note_chars': work_shape.NOTE_POINTER_CHARS,
                              'gather_share': 0.6, 'verify_share': 0.15, 'hard': 1.1}
            setup['reasons']['shape'] = ('moving records: %s' if setup.get('shape') == 'transfer' else 'analysis: %s') % shape['why']
        # Tools for each role.
        removed = setup.pop('_removed_connectors', [])
        trimmed = copy.deepcopy(a)
        if packet:
            # A task packet's session does every step of the packet: it keeps the packet surfaces (browser, phone, mail, documents)
            # and the packet's own tools, nothing more. Health connectors only for a health packet.
            removed = []
            order = list(LEVELS)
            for extra in PACKET_SURFACES:
                for cid, lvl in self.builtins[extra]['tools']['connectors'].items():
                    if cc.get(cid) == 'health' and not is_health:
                        continue
                    cur = trimmed['tools']['connectors'].get(cid, 'off')
                    if order.index(lvl) > order.index(cur):
                        trimmed['tools']['connectors'][cid] = lvl
            trimmed['tools']['connectors']['missions'] = 'act'
            setup['reasons']['tools'] = 'the packet surfaces (browser, phone, mail, documents) and the packet tools'
        for cid in removed:
            if trimmed['tools']['connectors'].get(cid) == 'act':
                trimmed['tools']['connectors'][cid] = 'draft'
        setup['tools'] = self.resolve_tools(trimmed, 'lead', research_floor=not is_health, health_floor=is_health)
        helper_agent = self.effective('document-analyst') if a['helpers'].get('agent') == 'document-analyst' else trimmed
        lead_tools = set(setup['tools'])
        setup['helper_tools'] = sorted((set(self.resolve_tools(helper_agent, 'helper', only_read=True, research_floor=not is_health, health_floor=is_health)) & (lead_tools | set(ENGINE_TOOLS['helper']))) | set(ENGINE_TOOLS['helper']))
        ver = self.effective('verifier')
        if is_health:
            ver = copy.deepcopy(ver)
            ver['tools']['connectors'] = {c: l for c, l in ver['tools']['connectors'].items() if c not in ('memory',)}
        setup['verifier_tools'] = self.resolve_tools(ver, 'verifier', only_read=True)
        setup.update({'schema': SCHEMA, 'task': str(task or '')[:20], 'agent': a['id'], 'name': a['name'], 'settings_version': a.get('settings_version', 0),
                      'origin': a['origin'],
                      'instructions': (a['instructions'] + ('\n\n' + a['extra_instructions'] if a.get('extra_instructions') else ''))[:8000],
                      'rules': (a['rules'] + a.get('extra_rules', []))[:30], 'read_first': a['read_first'], 'health': is_health,
                      'privacy': a['privacy'] if not is_health else {**a['privacy'], 'health': True, 'memory': 'off', 'machines': 'home', 'branch_chats': False},
                      'model_notes': a.get('model_notes', {}), 'pick': {k: pick.get(k) for k in ('by', 'confidence', 'complexity', 'stakes', 'sources', 'leaves_box', 'actions', 'reason', 'drafting', 'deep', 'research', 'shape')},
                      'planned_at': self.now(), 'connectors_trimmed': removed})
        problems = self.setup_problems(setup)
        if problems:
            raise AgentError('Refused: ' + '; '.join(problems) + '.')
        if not packet:
            setup = self.apply_ceiling(setup, hints, heavy=heavy, health=is_health)      # setup_problems may have named Opus as a health task's check
        self.log_pick(task, pick, a['id'], request, is_health, matter)
        return setup

    # 0.59.9 (owner, Dec 26): for heavy work "a sonnet or sol model is recommended (nothing higher, anything higher would only
    # occur if specifically requested by the user, otherwise sonnet and sol high effort are enough)". On Dec 26 a guidelines summary
    # was planned on Fable with four helpers because the request said "in depth". A model above the mid tier is now used only when
    # the owner names it for the task (hints.model: in the request, /job T-N model, the dashboard). Heavy work (the routing step says
    # which kind) leads on Sonnet, or Sol when the agent leads on a GPT model, at high effort unless the owner set an effort.
    CEILING = {'opus': 'sonnet', 'fable': 'sonnet', 'astra': 'sol'}
    HEAVY = ('legal', 'research', 'documents')

    def apply_ceiling(self, setup, hints, heavy=None, health=False):
        hints = hints if isinstance(hints, dict) else {}
        reasons = setup.setdefault('reasons', {})
        named = str(hints.get('model') or '').lower()
        lead = setup.get('lead') or {}
        was = lead.get('model')
        if not named:
            if was in self.CEILING:
                lead['model'] = self.CEILING[was]
                reasons['model'] = '%s: nothing above Sonnet or Sol unless you name the model (this agent would have used %s)' % (lead['model'], was)
            elif heavy in self.HEAVY and was not in ('sonnet', 'sol'):
                lead['model'] = 'sonnet' if health or family(was) != 'openai' else 'sol'
                reasons['model'] = '%s: heavy work (%s) runs on Sonnet or Sol' % (lead['model'], heavy)
        if heavy in self.HEAVY and hints.get('effort') not in EFFORTS:
            if lead.get('effort') != 'high':
                lead['effort'] = 'high'
            reasons['effort'] = 'high: heavy work (%s); nothing higher unless you set it' % heavy
        elif hints.get('effort') not in EFFORTS and lead.get('effort') in ('xhigh', 'max'):
            lead['effort'] = 'high'
            reasons['effort'] = 'high at most unless you set it (0.59.9: "research this" no longer runs above high)'
        for role in ('helpers', 'verifier'):
            part = setup.get(role) or {}
            m = part.get('model')
            if m in self.CEILING and self.CEILING[m] != lead.get('model'):       # the check never runs on the lead's own model
                part['model'] = self.CEILING[m]
        for key in ('economy_model', 'draft_model', 'routine_model'):
            if setup.get(key) in self.CEILING:
                setup[key] = self.CEILING[setup[key]]
        if heavy in self.HEAVY:
            setup['heavy'] = heavy
        return setup

    def setup_problems(self, setup):
        """Hard rules on a finished run setup (also applied to every owner override)."""
        out = []
        if setup.get('health'):
            for role in ('lead', 'helpers', 'verifier'):
                m = (setup.get(role) or {}).get('model')
                if m and m not in MODEL_WORDS and family(m) != 'anthropic':
                    out.append('the %s model %s is not an Anthropic model, and this task carries health data' % (role, m))
            if (setup.get('verifier') or {}).get('model') == 'other-family':
                # 0.56.3: Opus checks high-stakes work, Sonnet the rest (owner decision, Dec 6); never the lead's own model.
                want = 'sonnet' if (setup['verifier'].get('stakes') or (setup.get('pick') or {}).get('stakes')) in ('medium', 'low') else 'opus'
                if (setup.get('lead') or {}).get('model') == want:
                    want = 'sonnet' if want == 'opus' else 'opus'
                setup['verifier']['model'] = want
        if not setup.get('tools'):
            out.append('the agent has no tools')
        return out

    # ------------------------------------------------------------------ overrides and learning
    OVERRIDE_FIELDS = ('agent', 'model', 'effort', 'helpers', 'verifier', 'budget', 'tools', 'auto', 'handoff', 'close')   # 0.57.3: handoff; 0.57.6: close (dashboard)
    CLOSE_SHOWN_S = 300   # 0.57.6: the dashboard hides a task the owner closed this long, until the plugin has closed it (about 20 s)

    def override(self, task, field, value, by='owner'):
        """An owner change to one task, taken by the plugin at the task's next leg. Checked here so a bad value is refused at once."""
        if not re.fullmatch(r'T-\d{1,6}', str(task or '')):
            raise AgentError('Give the task id, e.g. T-7.')
        if field not in self.OVERRIDE_FIELDS:
            raise AgentError('Change one of: %s.' % ', '.join(self.OVERRIDE_FIELDS))
        value = str(value if value is not None else '').strip().lower()
        if field == 'agent' and not self.usable(value):
            raise AgentError('No agent %r that can run tasks. Agents: %s.' % (value, ', '.join(list(self.builtins) + self.custom_ids(enabled=True))))
        if field == 'model' and not model_ok(value):
            raise AgentError('Unknown model %r. Models: %s.' % (value, ', '.join(sorted(models()))))
        if field == 'effort' and value not in EFFORTS:
            raise AgentError('Effort is one of %s.' % ', '.join(EFFORTS))
        if field == 'helpers' and value not in ('0', '1', '2', '3', '4'):
            raise AgentError('Helpers is 0 to 4.')
        if field == 'verifier' and value not in ('on', 'off') and not model_ok(value):
            raise AgentError('Verifier is on, off, or a model name.')
        if field == 'budget':
            try:
                b = float(value.lstrip('$'))
            except ValueError:
                raise AgentError('Budget is a number of dollars, e.g. 12.')
            if not 0.1 <= b <= 200:
                raise AgentError('Budget is $0.10 to $200.')
            value = '%.2f' % b
        if field == 'handoff' and value != 'pause':
            raise AgentError('Handoff is "pause": the task stops at its next work session for a Handover handoff.')
        if field == 'close' and value != 'owner':
            raise AgentError('Close is "owner": a task waiting for the owner is closed (its notes and result are kept).')
        if field == 'tools' and value not in ('full', 'auto'):
            raise AgentError('Tools is full (every tool of the agent) or auto (the tuner\'s choice).')
        with self.db() as db:
            db.execute('INSERT INTO task_overrides(task,field,value,at,by) VALUES(?,?,?,?,?)', (task, field, value, self.now(), str(by)[:40]))
            if field == 'agent':
                db.execute('UPDATE picks SET changed_to=? WHERE task=?', (value, task))
        return {'task': task, 'field': field, 'value': value, 'note': 'Applies at the task\'s next work session.'}

    def close_requests(self, peek=False):
        """0.57.6: tasks the owner closed on the dashboard. Taken once by the plugin (deepwork.checkCloseRequests, every 20 s), which
        closes them if they still wait for the owner. peek: the tasks closed in the last CLOSE_SHOWN_S seconds, taken or not, so the
        dashboard does not list them again before the plugin has saved them."""
        with self.db() as db:
            if peek:
                rows = db.execute("SELECT DISTINCT task FROM task_overrides WHERE field='close' AND at>=?", (self.now() - self.CLOSE_SHOWN_S,)).fetchall()
                return [r['task'] for r in rows]
            rows = db.execute("SELECT id,task,at,by FROM task_overrides WHERE field='close' AND taken IS NULL ORDER BY id").fetchall()
            if rows:
                db.execute('UPDATE task_overrides SET taken=? WHERE id IN (%s)' % ','.join('?' * len(rows)), (self.now(), *[r['id'] for r in rows]))
        seen, out = set(), []
        for r in rows:
            if r['task'] not in seen:
                seen.add(r['task'])
                out.append({'task': r['task'], 'at': r['at'], 'by': r['by']})
        return out

    def pending_overrides(self, task):
        with self.db() as db:
            # 0.57.6: a close is taken by close_requests, never at a work session boundary
            rows = db.execute("SELECT id,field,value,at,by FROM task_overrides WHERE task=? AND taken IS NULL AND field!='close' ORDER BY id", (task,)).fetchall()
            if rows:
                db.execute('UPDATE task_overrides SET taken=? WHERE id IN (%s)' % ','.join('?' * len(rows)), (self.now(), *[r['id'] for r in rows]))
        return [{'field': r['field'], 'value': r['value'], 'at': r['at'], 'by': r['by']} for r in rows]

    def log_pick(self, task, pick, agent, request, health, matter=None):
        if not task:
            return
        with self.db() as db:
            db.execute('INSERT INTO picks(task,at,agent,by,confidence,complexity,stakes,reason,request,health,matter) VALUES(?,?,?,?,?,?,?,?,?,?,?) '
                       'ON CONFLICT(task) DO UPDATE SET at=excluded.at,agent=excluded.agent,by=excluded.by,confidence=excluded.confidence,'
                       'complexity=excluded.complexity,stakes=excluded.stakes,reason=excluded.reason,request=excluded.request,health=excluded.health,'
                       'matter=COALESCE(excluded.matter,picks.matter)',
                       (str(task)[:20], self.now(), agent, pick.get('by'), pick.get('confidence'), pick.get('complexity'), pick.get('stakes'),
                        str(pick.get('reason') or '')[:200], '' if health else re.sub(r'\s+', ' ', request)[:200], 1 if health else 0,
                        str(matter)[:40] if matter and not health else None))
            n = db.execute('SELECT COUNT(*) FROM picks').fetchone()[0]
            if n > KEEP_PICKS:
                db.execute('DELETE FROM picks WHERE task IN (SELECT task FROM picks ORDER BY at LIMIT ?)', (n - KEEP_PICKS,))

    def spend(self, matter=None, days=30):
        """0.57.3: what background tasks cost, per matter (or for one matter, per task), over the last `days` days."""
        since = self.now() - max(1, min(int(days or 30), 400)) * 86400
        with self.db() as db:
            if matter:
                rows = db.execute('SELECT task, agent, outcome, cost, at FROM picks WHERE matter=? AND at>=? ORDER BY at', (str(matter)[:40], since)).fetchall()
                tasks = [{'task': r['task'], 'agent': r['agent'], 'outcome': r['outcome'], 'cost': round(r['cost'] or 0, 2)} for r in rows]
                return {'matter': matter, 'days': days, 'tasks': tasks, 'total': round(sum(t['cost'] for t in tasks), 2), 'n': len(tasks)}
            rows = db.execute('SELECT COALESCE(matter, \'\') m, COUNT(*) n, SUM(COALESCE(cost,0)) c FROM picks WHERE at>=? AND health=0 GROUP BY m ORDER BY c DESC',
                              (since,)).fetchall()
        return {'days': days, 'matters': [{'matter': r['m'] or None, 'n': r['n'], 'total': round(r['c'] or 0, 2)} for r in rows]}

    def outcome(self, task, outcome, cost=None):
        with self.db() as db:
            db.execute('UPDATE picks SET outcome=?,cost=? WHERE task=?', (str(outcome)[:40], cost, str(task)[:20]))
        return {'task': task, 'outcome': outcome}

    def examples(self, n=20):
        """The owner's last changes of agent, as examples for the selector (requests only for non-health tasks)."""
        with self.db() as db:
            rows = db.execute("SELECT request,agent,changed_to FROM picks WHERE changed_to IS NOT NULL AND health=0 AND request<>'' ORDER BY at DESC LIMIT ?", (n,)).fetchall()
        return [{'request': r['request'], 'picked': r['agent'], 'owner_chose': r['changed_to']} for r in rows]

    def stats(self, days=30):
        cut = self.now() - days * 86400
        with self.db() as db:
            rows = db.execute('SELECT agent,COUNT(*) n,SUM(outcome="done") ok,SUM(changed_to IS NOT NULL) changed FROM picks WHERE at>=? GROUP BY agent', (cut,)).fetchall()
            costs = db.execute('SELECT agent,cost FROM picks WHERE at>=? AND cost IS NOT NULL', (cut,)).fetchall()
        by = {}
        for r in costs:
            by.setdefault(r['agent'], []).append(r['cost'])
        med = lambda xs: sorted(xs)[len(xs) // 2] if xs else None
        return {r['agent']: {'tasks': r['n'], 'done': r['ok'] or 0, 'owner_changed': r['changed'] or 0, 'median_cost_usd': med(by.get(r['agent'], []))} for r in rows}

    # ------------------------------------------------------------------ custom agents (0.49.2)
    def custom_latest(self, aid):
        with self.db() as db:
            r = db.execute('SELECT version,data,at,by,enabled,archived FROM custom WHERE agent_id=? ORDER BY version DESC LIMIT 1', (aid,)).fetchone()
        return dict(r) if r else None

    def custom_ids(self, enabled=None, archived=False):
        with self.db() as db:
            rows = db.execute('SELECT c.agent_id,c.enabled,c.archived FROM custom c JOIN (SELECT agent_id,MAX(version) v FROM custom GROUP BY agent_id) m '
                              'ON c.agent_id=m.agent_id AND c.version=m.v ORDER BY c.agent_id').fetchall()
        return [r['agent_id'] for r in rows if (archived or r['archived'] is None) and (enabled is None or bool(r['enabled']) == enabled)]

    def tested(self, aid, version):
        """Which checks ran on this version of a custom agent: {'dryrun': {...}, 'selection': {...}}, or {}."""
        t = (self.state('tested', {}) or {}).get(aid) or {}
        return {k: v for k, v in t.items() if k != 'version'} if t.get('version') == version else {}

    def mark_tested(self, aid, version, what, value):
        all_ = self.state('tested', {}) or {}
        cur = all_.get(aid) if (all_.get(aid) or {}).get('version') == version else {'version': version}
        cur[what] = value
        all_[aid] = cur
        self.set_state('tested', all_)

    def custom_checked(self, data):
        """A custom agent definition checked as at save: the normalized definition, or AgentError listing the problems."""
        if not isinstance(data, dict):
            raise AgentError('An agent is a JSON object.')
        d = {k: v for k, v in data.items() if k not in CUSTOM_DROP}
        d['origin'] = 'custom'
        aid = d.get('id')
        if isinstance(aid, str) and aid in RESERVED_IDS:
            raise AgentError('%r is %s; choose another id.' % (aid, 'a shipped agent' if aid in self.builtins else 'a reserved word'))
        a = validate(d, self.connector_map(active=True))
        problems = []
        tools = self.registry.tools() if self.registry is not None else {}
        missing = [t for t in a['tools']['add'] if t not in tools]
        if missing:
            problems.append('tools.add names tools this box does not have: %s' % ', '.join(missing[:8]))
        cc = self.connector_classes()
        health_conns = [c for c, lvl in a['tools']['connectors'].items() if cc.get(c) == 'health' and lvl != 'off']
        if health_conns and not a['privacy']['health']:
            problems.append('it uses health tools (%s): turn on its health flag, which also means Anthropic models only, memory off and home machines only'
                            % ', '.join(health_conns))
        problems += health_problems(a, cc)
        problems += text_problems(a)
        if self.registry is not None and set(self.resolve_tools(a)) <= set(ENGINE_TOOLS['lead']):
            problems.append('it has no tools: give at least one connector a level above off')
        if problems:
            raise AgentError('Not saved: ' + '; '.join(problems) + '.')
        return a

    def custom_save(self, data, by='owner'):
        """Create one of the owner's agents or save a new version of it. A new agent lands disabled; an edit keeps its switch,
        but the new version needs its own dry run and selection check before it can be enabled again after a disable."""
        a = self.custom_checked(data)
        prev = self.custom_latest(a['id'])
        live = bool(prev and prev['archived'] is None)
        if not live and len(self.custom_ids()) >= MAX_CUSTOM:
            raise AgentError('You have %d agents of your own (the limit); archive one first.' % MAX_CUSTOM)
        ver = (prev['version'] if prev else 0) + 1
        a['version'] = ver
        enabled = 1 if live and prev['enabled'] else 0
        with self.db() as db:
            db.execute('INSERT INTO custom(agent_id,version,data,at,by,enabled,archived) VALUES(?,?,?,?,?,?,NULL)',
                       (a['id'], ver, canonical(a), self.now(), str(by)[:40], enabled))
        return {'agent': a['id'], 'version': ver, 'enabled': bool(enabled), 'new': not live, 'tools': len(self.resolve_tools(a, research_floor=self.takes_floor(a))) if self.registry else None,
                'changes': diff(json.loads(prev['data']) if live else None, a)}

    def custom_copy(self, source, new_id, name, by='owner'):
        """A new agent from a shipped (or own) agent: its definition as the starting point, under a new id and name."""
        src = self.effective(source)
        d = {k: copy.deepcopy(v) for k, v in src.items() if k not in CUSTOM_DROP and k != 'version'}
        if src.get('extra_instructions'):
            d['instructions'] = (src['instructions'] + '\n\n' + src['extra_instructions'])[:6000]
        if src.get('extra_rules'):
            d['rules'] = (src['rules'] + src['extra_rules'])[:20]
        if src.get('remove_tools'):
            d['tools'] = {**d['tools'], 'remove': sorted(set(d['tools'].get('remove') or []) | set(src['remove_tools']))[:60]}
        d.update({'id': new_id, 'name': (name or ('%s (copy)' % src['name']))[:40], 'origin': 'custom', 'version': 1})
        # A shipped agent may name a connector this installation does not have (Coding's builds on a box without PROCURATOR-X):
        # the copy leaves it out instead of being refused, and says so.
        known = self.connector_map(active=True)      # the same set custom_checked validates against
        dropped = []
        if known is not None:
            conns = (d.get('tools') or {}).get('connectors') or {}
            dropped = sorted(c for c in conns if c not in known)
            if dropped:
                d['tools'] = {**d['tools'], 'connectors': {c: v for c, v in conns.items() if c in known}}
        r = self.custom_save(d, by)
        if dropped:
            r = {**r, 'dropped_connectors': dropped}
        return r

    def custom_enable(self, aid, on, by='owner'):
        r = self.custom_latest(aid)
        if aid in self.builtins:
            raise AgentError('The shipped agents are always on.')
        if not r or r['archived'] is not None:
            raise AgentError('No agent of yours called %r.' % aid)
        if on:
            t = self.tested(aid, r['version'])
            need = [x for x, k in (('a dry run', 'dryrun'), ('a selection check', 'selection')) if not t.get(k)]
            if need:
                raise AgentError('Version %d of %s has not had %s yet; run %s first.' % (r['version'], aid, ' and '.join(need), 'them' if len(need) > 1 else 'it'))
            if not t['selection'].get('ok'):
                raise AgentError('The last selection check on version %d did not pass (%s picked; %s). Change its "use for" line or the examples and run it again.'
                                 % (r['version'], t['selection'].get('should', '?'), t['selection'].get('should_not', '?')))
        with self.db() as db:
            db.execute('UPDATE custom SET enabled=? WHERE agent_id=? AND version=?', (1 if on else 0, aid, r['version']))
        if not on:
            self._forget_uses(aid)
        return {'agent': aid, 'version': r['version'], 'enabled': bool(on)}

    def _forget_uses(self, aid):
        if self.state('once') == aid:
            self.set_state('once', None)
        with self.db() as db:
            db.execute('DELETE FROM matter_defaults WHERE agent_id=?', (aid,))

    def custom_archive(self, aid, by='owner'):
        if aid in self.builtins:
            raise AgentError('The shipped agents cannot be archived or deleted.')
        r = self.custom_latest(aid)
        if not r or r['archived'] is not None:
            raise AgentError('No agent of yours called %r.' % aid)
        with self.db() as db:
            db.execute('UPDATE custom SET archived=?,enabled=0 WHERE agent_id=? AND version=?', (self.now(), aid, r['version']))
        self._forget_uses(aid)
        return {'agent': aid, 'archived': True, 'versions_kept': r['version']}

    def custom_versions(self, aid):
        with self.db() as db:
            rows = db.execute('SELECT version,at,by,data FROM custom WHERE agent_id=? ORDER BY version DESC LIMIT 50', (aid,)).fetchall()
        out = []
        for i, r in enumerate(rows):
            prev = json.loads(rows[i + 1]['data']) if i + 1 < len(rows) else None
            out.append({'version': r['version'], 'at': r['at'], 'by': r['by'], 'changes': diff(prev, json.loads(r['data']))[:12]})
        return out

    def custom_restore(self, aid, version, by='owner'):
        with self.db() as db:
            r = db.execute('SELECT data FROM custom WHERE agent_id=? AND version=?', (aid, int(version))).fetchone()
        if not r:
            raise AgentError('No version %s of %s.' % (version, aid))
        return self.custom_save(json.loads(r['data']), by)

    def custom_export(self, aid):
        r = self.custom_latest(aid)
        if not r or r['archived'] is not None:
            raise AgentError('No agent of yours called %r.' % aid)
        a = json.loads(r['data'])
        return {'procurator_agent': SCHEMA, 'agent': a, 'sha256': hashlib.sha256(canonical(a).encode()).hexdigest(), 'exported_version': r['version']}

    def custom_import(self, blob, by='owner'):
        """An exported agent file (or a bare definition): checked as at save, saved as a new version, and always disabled."""
        if isinstance(blob, str):
            if len(blob) > 65536:
                raise AgentError('The file is larger than 64 KB.')
            try:
                blob = json.loads(blob)
            except ValueError:
                raise AgentError('The file is not JSON.')
        if not isinstance(blob, dict):
            raise AgentError('The file is not an agent.')
        a = blob.get('agent') if isinstance(blob.get('agent'), dict) else blob
        notes = []
        if blob.get('sha256') and isinstance(blob.get('agent'), dict) and hashlib.sha256(canonical(a).encode()).hexdigest() != blob['sha256']:
            notes.append('the file was edited after it was exported (its hash differs)')
        checked = self.custom_checked(a)
        prev = self.custom_latest(checked['id'])
        before = json.loads(prev['data']) if prev and prev['archived'] is None else None
        saved = self.custom_save(checked, by)
        if saved['enabled']:
            self.custom_enable(checked['id'], False, by)
        return {**saved, 'enabled': False, 'diff': diff(before, checked), 'notes': notes,
                'message': 'Imported %s as version %d, disabled. Run a dry run and a selection check, then enable it.' % (checked['id'], saved['version'])}

    def custom_dryrun(self, data, request, by='owner'):
        """What an agent would run with for one sample request: tools by role, the tuned setup with reasons, and its cost ceiling.
        Nothing starts and no model is called. data: the id of one of the owner's agents, or a definition (not saved)."""
        import agent_select
        if isinstance(data, str):
            a, saved = self.effective(data), True
            if a['origin'] != 'custom':
                raise AgentError('Dry runs are for your own agents; the shipped ones are tested at release.')
        else:
            a, saved = self.custom_checked(data), False
        request = str(request or '').strip()[:4000]
        if len(request) < 10:
            raise AgentError('Give a sample request (a sentence) for the dry run.')
        if self.health_text(request) and not a['privacy']['health']:
            raise AgentError('The sample carries health data; health tasks always run under Health records.')
        pick = {**agent_select.heuristics(request), 'agent': a['id'], 'by': 'dry run', 'confidence': 1.0, 'reason': 'dry run',
                'actions': agent_select.actions_in(request)}
        is_health = health_agent(a, self.connector_classes())
        setup = self.tuner.tune(a, pick, health=is_health, models=models(), free_helpers=4)
        removed = setup.pop('_removed_connectors', [])
        trimmed = copy.deepcopy(a)
        for cid in removed:
            if trimmed['tools']['connectors'].get(cid) == 'act':
                trimmed['tools']['connectors'][cid] = 'draft'
        lead = self.resolve_tools(trimmed, 'lead', research_floor=not is_health)
        helper = sorted((set(self.resolve_tools(trimmed, 'helper', only_read=True, research_floor=not is_health)) & (set(lead) | set(ENGINE_TOOLS['helper']))) | set(ENGINE_TOOLS['helper']))
        full = self.resolve_tools(a, 'lead', research_floor=not is_health)
        out = {'agent': a['id'], 'version': a.get('version'), 'health': is_health, 'complexity': pick['complexity'], 'stakes': pick['stakes'],
               'lead': setup['lead'], 'helpers': setup['helpers'], 'verifier': setup['verifier'], 'budget_usd': setup['budget_usd'], 'reasons': setup['reasons'],
               'tools': {'lead': lead, 'helper': helper, 'left_out_for_this_request': sorted(set(full) - set(lead))}, 'cost_ceiling_usd': setup['budget_usd']}
        if saved:
            self.mark_tested(a['id'], a.get('custom_version'), 'dryrun', {'at': self.now(), 'request': request[:120]})
        return out

    # ------------------------------------------------------------------ broker actions
    def call(self, action, args, privileged=False):
        a = args if isinstance(args, dict) else {}
        if action == 'agents_list':
            stats = self.stats() if privileged else {}
            return {'agents': [{**self.describe(x), **({'stats': stats.get(x['id'])} if privileged else {})} for x in self.all()],
                    'auto': self.state('auto', True) is not False, 'once': self.state('once'), 'problems': self.load_problems}
        if action == 'agent_get':
            x = self.effective(str(a.get('id') or ''))
            d = self.describe(x)
            d['instructions'] = x['instructions'] + ('\n\n' + x['extra_instructions'] if x.get('extra_instructions') else '')
            d['read_first'] = x['read_first']
            d['tools'] = self.resolve_tools(x, research_floor=self.takes_floor(x))   # what a task under it gets
            if privileged:
                d['versions'] = self.versions(x['id'])
                d['models'] = {k: {'label': v['label'], 'provider': v['provider']} for k, v in models().items()}
            return d
        if not privileged:
            raise AgentError('Agent changes are made by the owner (Telegram commands or the dashboard), never by the assistant.')
        if action == 'agent_plan':
            return self.plan(a.get('task'), a.get('request'), a.get('context'), a.get('kind'), a.get('steps') or (), a.get('parts') or 0,
                             a.get('hints'), a.get('matter'), a.get('chat_model'), bool(a.get('packet')), a.get('estimate'),
                             continues=a.get('continues') if re.match(r'^T-\d{1,6}$', str(a.get('continues') or '')) else None)
        if action == 'agent_spend':
            return self.spend(a.get('matter') if isinstance(a.get('matter'), str) and re.match(r'^[a-z0-9][a-z0-9-]{0,39}$', a['matter']) else None,
                              a.get('days') or 30)
        if action == 'agent_check':
            return {'problems': self.setup_problems(a.get('setup') or {})}
        if action == 'agent_task_overrides':
            return {'overrides': self.pending_overrides(str(a.get('task') or ''))}
        if action == 'agent_close_requests':
            return {'tasks': self.close_requests(peek=a.get('peek') is True)}
        if action == 'agent_override':
            return self.override(a.get('task'), a.get('field'), a.get('value'), a.get('by') or 'owner')
        if action == 'agent_settings_set':
            return self.settings_set(str(a.get('id') or ''), a.get('patch'), a.get('by') or 'owner')
        if action == 'agent_reset':
            return self.reset(str(a.get('id') or ''), a.get('by') or 'owner')
        if action == 'agent_restore':
            return self.restore(str(a.get('id') or ''), a.get('version'), a.get('by') or 'owner')
        if action == 'agent_versions':
            return {'versions': self.versions(str(a.get('id') or ''))}
        if action == 'agent_once_set':
            v = a.get('id') or None
            if v and not self.usable(v):
                raise AgentError('No agent %r that can run tasks.' % v)
            self.set_state('once', v)
            return {'once': v}
        if action == 'agent_default_set':
            matter = re.sub(r'[^a-z0-9-]', '', str(a.get('matter') or '').lower())[:40]
            if not matter:
                raise AgentError('Give the matter name (letters, digits, dashes).')
            v = a.get('id') or None
            if v and not self.usable(v):
                raise AgentError('No agent %r that can run tasks.' % v)
            with self.db() as db:
                if v:
                    db.execute('INSERT OR REPLACE INTO matter_defaults(matter,agent_id,at) VALUES(?,?,?)', (matter, v, self.now()))
                else:
                    db.execute('DELETE FROM matter_defaults WHERE matter=?', (matter,))
            return {'matter': matter, 'agent': v}
        if action == 'agents_auto_set':
            self.set_state('auto', bool(a.get('on')))
            return {'auto': bool(a.get('on'))}
        if action == 'agent_outcome':
            return self.outcome(str(a.get('task') or ''), a.get('outcome'), a.get('cost'))
        if action == 'agents_stats':
            return {'stats': self.stats(int(a.get('days') or 30))}
        by = str(a.get('by') or 'owner')
        if action == 'agent_custom_save':
            return self.custom_save(a.get('agent'), by)
        if action == 'agent_custom_copy':
            return self.custom_copy(str(a.get('from') or ''), str(a.get('id') or ''), a.get('name'), by)
        if action == 'agent_custom_enable':
            return self.custom_enable(str(a.get('id') or ''), bool(a.get('on')), by)
        if action == 'agent_custom_archive':
            return self.custom_archive(str(a.get('id') or ''), by)
        if action == 'agent_custom_versions':
            return {'versions': self.custom_versions(str(a.get('id') or ''))}
        if action == 'agent_custom_restore':
            return self.custom_restore(str(a.get('id') or ''), a.get('version'), by)
        if action == 'agent_custom_export':
            return self.custom_export(str(a.get('id') or ''))
        if action == 'agent_custom_import':
            return self.custom_import(a.get('file'), by)
        if action == 'agent_custom_dryrun':
            return self.custom_dryrun(a.get('id') or a.get('agent'), a.get('request'), by)
        if action == 'agent_custom_get':
            aid = str(a.get('id') or '')
            r = self.custom_latest(aid)
            if not r:
                raise AgentError('No agent of yours called %r.' % aid)
            return {'agent': json.loads(r['data']), 'version': r['version'], 'enabled': bool(r['enabled']), 'archived': r['archived'],
                    'tested': self.tested(aid, r['version']), 'versions': self.custom_versions(aid)}
        if action in BUILDER_ACTIONS:
            if self.builder is None:
                raise AgentError('The agent builder is not running.')
            return self.builder.call(action, a, by)
        raise AgentError('Unknown agents action %s.' % action)


BUILDER_ACTIONS = ('agent_builder_start', 'agent_builder_turn', 'agent_builder_get', 'agent_builder_save', 'agent_selection_check')
ACTIONS = ('agents_list', 'agent_get', 'agent_plan', 'agent_check', 'agent_task_overrides', 'agent_close_requests', 'agent_override', 'agent_settings_set', 'agent_reset',
           'agent_restore', 'agent_versions', 'agent_once_set', 'agent_default_set', 'agents_auto_set', 'agent_outcome', 'agents_stats', 'agent_spend',
           # 0.49.2: the owner's own agents (owner socket only; the dashboard is the only place that calls these).
           'agent_custom_save', 'agent_custom_copy', 'agent_custom_enable', 'agent_custom_archive', 'agent_custom_versions', 'agent_custom_restore',
           'agent_custom_export', 'agent_custom_import', 'agent_custom_dryrun', 'agent_custom_get') + BUILDER_ACTIONS
Agents.ACTIONS = ACTIONS
