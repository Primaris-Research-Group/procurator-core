"""Automatic tuning (web 0.49.0): the run setup of one task, from its agent and what selection learned about the task.

A table in code, no model call (design section 5). It never leaves the agent's ranges, never adds a tool, never puts a
non-Anthropic model on a health task (anthropic_for_health, after the owner's choices), and gives a one-line reason for every value it sets. The owner's choices for the task
(hints) come after it and win, except over the hard rules.
"""
import math

import work_shape

EFFORTS = ('low', 'medium', 'high', 'xhigh', 'max')
# 0.58.2 (Dec 3, owner): background tasks think at medium at most. A request that says "research this" (pick['research'],
# set from the owner's words in agent_profiles.plan) keeps the agent's own effort and its step-ups. An effort the owner names for the
# task ("at high effort", /job T-7 effort high, the dashboard) still wins: apply_hints runs after the cap.
TASK_EFFORT_CAP = 'medium'
# Connectors whose action tools a request has to call for; otherwise they are trimmed to draft for this task.
ACTION_CONNECTORS = {'gmail': 'mail', 'icloud-mail': 'mail', 'sms': 'sms', 'google-calendar': 'calendar', 'phone': 'phone', 'browser': 'browser',
                     'social': 'social', 'builds': 'build'}


def _step(effort, d, lo, hi):
    i = max(EFFORTS.index(lo), min(EFFORTS.index(hi), EFFORTS.index(effort) + d))
    return EFFORTS[i]


def _cap(effort, cap):
    return cap if cap and effort in EFFORTS and EFFORTS.index(effort) > EFFORTS.index(cap) else effort


def _clamp_effort(effort, accepted):
    if not accepted or effort in accepted:
        return effort
    i = EFFORTS.index(effort)
    for j in range(i, -1, -1):
        if EFFORTS[j] in accepted:
            return EFFORTS[j]
    return accepted[0]


class Tuner:
    def tune(self, a, pick, hints=None, health=False, models=None, free_helpers=4):
        hints = hints if isinstance(hints, dict) else {}
        models = models or {}
        cx, stakes = int(pick.get('complexity') or 2), pick.get('stakes') or 'low'
        sources = int(pick.get('sources') or 1)
        leaves = bool(pick.get('leaves_box'))
        acts = set(pick.get('actions') or [])
        tu = a['tuning']
        why = {}
        # Effort.
        eff = a['lead']['effort']
        lo, hi = tu['effort']
        eff = max(EFFORTS.index(lo), min(EFFORTS.index(hi), EFFORTS.index(eff)))
        eff = EFFORTS[eff]
        if cx >= 4 or stakes == 'high':
            new = _step(eff, 1, lo, hi)
            why['effort'] = ('one step up: ' + ('complexity %d' % cx if cx >= 4 else 'high stakes')) if new != eff else 'already the top of its range'
            eff = new
        elif cx <= 2 and stakes == 'low':
            new = _step(eff, -1, lo, hi)
            why['effort'] = 'one step down: a short, low-stakes task' if new != eff else 'the agent\'s default'
            eff = new
        else:
            why['effort'] = 'the agent\'s default'
        cap = None if pick.get('research') else TASK_EFFORT_CAP
        if _cap(eff, cap) != eff:
            eff, why['effort'] = cap, '%s at most for tasks (heavy work and a request that says "research this" run at high effort)' % cap
        elif not cap:
            why['effort'] += ' (you said "research this": no effort limit)'
        # Lead model.
        lead = a['lead']['model']
        autos = [m for m in tu['auto_models'] if not health or m == 'chat' or (models.get(m) or {}).get('provider') == 'anthropic']
        why['model'] = 'the agent\'s default'
        if stakes == 'high' and cx >= 5:
            later = [m for m in autos if m != lead]
            if later:
                lead, why['model'] = later[0], 'high stakes and complexity 5: the next model this agent allows automatically'
        elif cx <= 1 and stakes == 'low' and a.get('economy_model') and a['economy_model'] in autos:
            lead, why['model'] = a['economy_model'], 'a one-line, low-stakes task: the agent\'s economy model'
        # 0.57.3 (Dec 10 costs): research runs on the agent's lead model; drafting a filing or a demand runs on its draft model, and a
        # request for depth ("go deep", "in-depth") on the next model it allows. Never off the agent's lead_models, never off Anthropic
        # on a health task.
        allowed = [m for m in tu['lead_models'] if not health or m == 'chat' or (models.get(m) or {}).get('provider') == 'anthropic']
        drafting = bool(pick.get('drafting')) and a.get('draft_model') in allowed and a.get('draft_model') != lead
        if drafting:
            lead, why['model'] = a['draft_model'], 'drafting a filing or demand: the agent\'s draft model'
        elif pick.get('deep'):
            later = [m for m in allowed[allowed.index(lead) + 1:]] if lead in allowed else []
            if later:
                lead, why['model'] = later[0], 'you asked for depth: the next model this agent allows'
        # Helpers: a ceiling. The split itself comes from the parts the chat proposes; one per independent source.
        hlo, hhi = tu['helpers']
        helpers = max(hlo, min(hhi, a['helpers']['max'], free_helpers, sources if sources >= 2 else 0))
        why['helpers'] = ('up to %d, one per independent source' % helpers) if helpers else ('none: one source' if sources < 2 else 'none for this agent')
        # Verifier.
        mode = a['verifier']['mode']
        if mode == 'always':
            ver, why['verifier'] = True, 'this agent always verifies'
        elif mode == 'auto':
            ver = stakes in ('medium', 'high') or leaves
            why['verifier'] = ('on: %s' % ('the result leaves the box' if leaves else stakes + ' stakes')) if ver else 'off: a low-stakes answer for you'
        elif mode == 'code':
            ver, why['verifier'] = False, 'checked in code (read-back), not by a model'
        else:
            ver, why['verifier'] = False, 'this agent has no verifier'
        # Budget.
        base = a['limits']['budget_usd']
        blo, bhi = tu['budget_usd']
        # 0.56.3: a high-stakes check runs on Opus when the verifier is a Claude model (owner decision, Dec 6), so it costs more.
        mult = 1 + 0.25 * max(0, cx - 3) + 0.25 * helpers + ((0.4 if stakes == 'high' else 0.2) if ver else 0)
        budget = min(bhi, max(blo, math.ceil(base * mult * 2) / 2))
        why['budget'] = 'about %s for complexity %d%s%s' % ('$%.2f' % budget, cx, ', %d helper%s' % (helpers, '' if helpers == 1 else 's') if helpers else '', ', a verifier' if ver else '')
        if drafting or (pick.get('deep') and lead != a['lead']['model']):
            budget = bhi
            why['budget'] = 'the top of this agent\'s range ($%.2f): %s' % (budget, 'a draft on the draft model' if drafting else 'a deeper model')
        # 0.58.5 hotfix 12 (T-157, Dec 22): the shape of the task, read from the owner's words in code (work_shape.py).
        # TRANSFER (copy, transcribe, export, package the owner's own records; no reasoning asked): one session on the agent's
        # routine model at low effort finds and opens the records, code copies them, no helpers, no verifier, a small cap.
        # ANALYSIS with helpers: the helpers only gather, so they run on the routine model; the lead reasons on its own model.
        routine = a.get('routine_model') or a.get('economy_model') or 'haiku'
        routine_ok = (not models or routine in models) and (not health or not models or (models.get(routine) or {}).get('provider') == 'anthropic')
        hmodel, heffort = a['helpers']['model'], _cap(a['helpers']['effort'], cap)
        transfer = pick.get('shape') == 'transfer' and not health and not drafting and not pick.get('deep') and not pick.get('research')
        if transfer:
            if routine_ok:
                lead, why['model'] = routine, 'moving your records needs no reasoning: the routine model finds and opens them, code copies them'
            eff, why['effort'], cap = 'low', 'low: nothing is concluded', 'low'
            helpers, why['helpers'] = 0, 'none: one session opens the records'
            ver, why['verifier'] = False, 'off: your records are copied by code and nothing is concluded'
            budget = work_shape.TRANSFER_BUDGET
            why['budget'] = 'the cap for moving records ($%.2f)' % budget
        elif helpers and routine_ok and routine != hmodel and not pick.get('helpers_owner'):
            hmodel, heffort = routine, 'low'
            why['helpers'] += '; they gather on the routine model, the lead reasons'
            # helpers on the routine model cost about a twentieth of the lead's: the budget no longer grows a quarter for each
            mult = 1 + 0.25 * max(0, cx - 3) + 0.05 * helpers + ((0.4 if stakes == 'high' else 0.2) if ver else 0)
            if not (drafting or (pick.get('deep') and lead != a['lead']['model'])):
                budget = min(bhi, max(blo, math.ceil(base * mult * 2) / 2))
                why['budget'] = 'about %s for complexity %d, %d helper%s on the routine model%s' % ('$%.2f' % budget, cx, helpers, '' if helpers == 1 else 's', ', a verifier' if ver else '')
        # Tools: action connectors the request did not call for are trimmed to drafts for this task.
        trimmed = [c for c, lvl in a['tools']['connectors'].items() if lvl == 'act' and ACTION_CONNECTORS.get(c) and ACTION_CONNECTORS[c] not in acts]
        why['tools'] = ('action tools of %s left out (the request does not ask for them; /job ID tools full restores them)' % ', '.join(trimmed)) if trimmed else 'every tool of the agent'
        setup = {'lead': {'model': lead, 'effort': eff}, 'economy_model': a.get('economy_model'), 'routine_model': a.get('routine_model'),
                 'helpers': {'max': helpers, 'model': hmodel, 'effort': heffort}, 'effort_cap': cap, 'shape': 'transfer' if transfer else 'analysis',
                 'verifier': {'on': ver, 'model': a['verifier']['model'], 'checks': a['verifier']['checks'], 'mode': mode, 'stakes': stakes},
                 'budget_usd': budget, 'base_budget': base, 'max_legs': a['limits']['max_legs'], 'reasons': why, 'drafting': bool(pick.get('drafting')), '_removed_connectors': trimmed, 'owner': {}}
        apply_hints(setup, a, hints, models, health)
        if health:
            anthropic_for_health(setup, tu, models)
        return setup


def anthropic_for_health(setup, tu, models):
    """0.58.5 hotfix 9 (T-153, Dec 21): a health task runs on Anthropic models only. The tuner kept the agent's default lead model
    when it chose no other, so an agent whose default is an OpenAI model (Document analyst and Correspondence on Terra), or the
    chat's model, reached the hard check and the whole task was refused ("terra is not an Anthropic model"). Now each role is
    moved to an Anthropic model this agent allows (the first in its list, else Sonnet), with the reason, and the task runs."""
    anth = lambda m: (models.get(m) or {}).get('provider') == 'anthropic'
    allowed = [m for m in tu.get('lead_models', []) if anth(m)]
    first = allowed[0] if allowed else ('sonnet' if anth('sonnet') else next((m for m in models if anth(m)), None))
    if not first:
        return setup
    lead = setup['lead']['model']
    if not anth(lead):
        setup['lead']['model'] = first
        setup['reasons']['model'] = 'this task carries health data, so an Anthropic model: %s (instead of %s)' % (first, 'the chat\'s model' if lead == 'chat' else lead)
        if 'model' in setup.get('owner', {}):
            setup['owner']['model_replaced'] = setup['owner'].pop('model')
    helpers = setup['helpers'].get('model')
    if helpers and helpers != 'other-family' and not anth(helpers):
        setup['helpers']['model'] = 'sonnet' if anth('sonnet') else first
        setup['reasons']['helpers'] = setup['reasons'].get('helpers', '') + ' (on an Anthropic model: this task carries health data)'
    ver = setup['verifier'].get('model')
    if ver and ver != 'other-family' and not anth(ver):
        setup['verifier']['model'] = 'other-family'   # agent_profiles.setup_problems then picks Opus or Sonnet for a health task
        setup['reasons']['verifier'] = setup['reasons'].get('verifier', '') + ' (an Anthropic model checks it: health data)'
    return setup


def apply_hints(setup, a, hints, models, health):
    """The owner's choices for this task (in the request, by command or on the dashboard). Values are checked by the caller."""
    own = setup.setdefault('owner', {})
    if hints.get('model'):
        setup['lead']['model'] = hints['model']
        setup['reasons']['model'] = 'your choice for this task'
        own['model'] = hints['model']
    if hints.get('effort') in EFFORTS:
        setup['lead']['effort'] = hints['effort']
        setup['reasons']['effort'] = 'your choice for this task'
        own['effort'] = hints['effort']
    if hints.get('helpers') is not None and str(hints['helpers']).isdigit():
        setup['helpers']['max'] = max(0, min(4, int(hints['helpers'])))
        setup['reasons']['helpers'] = 'your choice for this task'
        own['helpers'] = setup['helpers']['max']
    v = hints.get('verifier')
    if v in ('on', True):
        setup['verifier']['on'] = True
        setup['reasons']['verifier'] = 'your choice for this task'
        own['verifier'] = 'on'
    elif v in ('off', False):
        setup['verifier']['on'] = False
        setup['reasons']['verifier'] = 'your choice for this task'
        own['verifier'] = 'off'
    elif isinstance(v, str) and v:
        setup['verifier'].update({'on': True, 'model': v})
        setup['reasons']['verifier'] = 'your choice for this task (%s)' % v
        own['verifier'] = v
    if hints.get('budget') is not None:
        try:
            setup['budget_usd'] = max(0.1, min(200.0, round(float(str(hints['budget']).lstrip('$')), 2)))
            setup['reasons']['budget'] = 'your choice for this task'
            own['budget'] = setup['budget_usd']
        except ValueError:
            pass
    if hints.get('tools') == 'full':
        setup['_removed_connectors'] = []
        setup['reasons']['tools'] = 'every tool of the agent (your choice)'
        own['tools'] = 'full'
    return setup
