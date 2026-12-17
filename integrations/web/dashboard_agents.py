"""Dashboard: Agents (web 0.49.0). The twelve shipped agents, the owner's settings on them, and each running task's agent setup.

Pages:   /agents (list, running tasks with their setup and controls), /agents/ID (one agent: settings form, versions, tools).
API:     GET  /api/agents, /api/agents/ID
         POST /api/agents/ID/settings  (passkey)   POST /api/agents/ID/reset (passkey)   POST /api/agents/ID/restore (passkey)
         POST /api/tasks/T-N/agent     {field, value}   a change to one task, applied at its next work session
         POST /api/tasks/T-N/close     0.57.6: close a task waiting for the owner (the plugin closes it within about 20 s)
Shipped agents have no delete, rename or off control here or anywhere else. 0.49.2: the owner's own agents (the builder).
"""
import json
import os
import re
import time

import agent_builder
import agent_profiles as AP
import dashboard_assets as A

esc = A.esc


def D():
    import dashboard
    return dashboard


FIELDS = ('agent', 'model', 'effort', 'helpers', 'verifier', 'budget', 'tools', 'auto')
TASK_ROWS = 60            # 0.56.1 (D3): newest tasks read for both task lists (Overview read 60, Agents 30)
ARCHIVED_NOTE_DAYS = 30   # tasks archived unanswered are named for this long
EFFORTS = ('low', 'medium', 'high', 'xhigh', 'max')
# 0.57.6: why a task waits for the owner, in the words /jobs uses (deepwork.mjs BLOCKED_WORDS)
WAITING_WHY = {'missing_input': 'needs information from you', 'needs_decision': 'needs your decision', 'needs_signin': 'needs you to sign in',
               'needs_approval': 'needs your approval', 'source_unreachable': 'a source could not be reached', 'out_of_scope': 'needs to be done in the chat',
               'handed_off': 'handed off to your apps',
               # 0.58.0: the heavy-research gate (heavy.mjs)
               'cost_choice': 'heavy research: prepare it for your app (/handover prep ID), or run it here (/job ID run)',
               'outside_work': 'prepared for your app: waiting for its return file'}


def waiting_why(doc):
    doc = doc if isinstance(doc, dict) else {}
    return 'reached its budget' if doc.get('budget_stop') else WAITING_WHY.get(doc.get('blocked'), 'needs you')


class AgentViews:
    # ---------------------------------------------------------------- API
    def agents_api(self, method, parts, body, sid):
        if parts[:1] == ['tasks'] and len(parts) == 3 and parts[2] == 'close' and method == 'POST':
            # 0.57.6: a task waiting for the owner is closed from the dashboard (it was "answer it or /jobcancel", which refused it).
            # The request waits in the agents' override queue; the plugin, which owns the task record, closes it within about 20 s.
            tid = parts[1]
            if not re.fullmatch(r'T-\d{1,6}', tid):
                raise ValueError('Unknown task.')
            self.broker.call('agent_override', {'task': tid, 'field': 'close', 'value': 'owner', 'by': 'dashboard'}, True)
            return {'ok': True, 'message': '%s closed. Its notes and result are kept (/job %s in Telegram).' % (tid, tid), 'task': tid}
        if parts[:1] == ['tasks'] and len(parts) == 3 and parts[2] == 'agent' and method == 'POST':
            tid = parts[1]
            if not re.fullmatch(r'T-\d{1,6}', tid):
                raise ValueError('Unknown task.')
            field = str((body or {}).get('field') or '')
            value = 'on' if field == 'auto' else str((body or {}).get('value') or '')
            r = self.broker.call('agent_override', {'task': tid, 'field': field, 'value': value, 'by': 'dashboard'}, True)
            return {'ok': True, 'message': '%s: %s → %s. Applies at its next work session.' % (tid, field, r['value']), **r}
        if not parts or parts[0] != 'agents':
            return None
        own = self.own_agents_api(method, parts, body or {}, sid)    # 0.49.2
        if own is not None:
            return own
        if method == 'GET' and len(parts) == 1:
            return self.broker.call('agents_list', {}, True)
        if method == 'GET' and len(parts) == 2:
            return self.broker.call('agent_get', {'id': parts[1]}, True)
        if method == 'POST' and len(parts) == 3:
            self.need_passkey(sid)
            aid, verb = parts[1], parts[2]
            if verb == 'reset':
                r = self.broker.call('agent_reset', {'id': aid, 'by': 'dashboard'}, True)
                return {'ok': True, 'message': '%s reset to the shipped setup (version %d).' % (aid, r['version']), **r}
            if verb == 'restore':
                r = self.broker.call('agent_restore', {'id': aid, 'version': (body or {}).get('version'), 'by': 'dashboard'}, True)
                return {'ok': True, 'message': '%s restored as version %d.' % (aid, r['version']), **r}
            if verb == 'settings':
                cur = self.broker.call('agent_get', {'id': aid}, True)
                r = self.broker.call('agent_settings_set', {'id': aid, 'patch': self.agent_patch(cur, body or {}), 'by': 'dashboard'}, True)
                return {'ok': True, 'message': 'Saved %s, version %d.' % (cur['name'], r['version']), **r}
        raise ValueError('Not found.')

    def agent_patch(self, cur, body):
        """Form fields -> a settings patch. A chosen lead model or effort is added to the ranges the tuner may use, so the
        tuner does not move it straight back."""
        b = {k: (v.strip() if isinstance(v, str) else v) for k, v in body.items()}
        patch = {}
        tuning = json.loads(json.dumps(cur['tuning']))
        model, effort = b.get('lead_model') or cur['lead']['model'], b.get('lead_effort') or cur['lead']['effort']
        if effort not in EFFORTS:
            raise ValueError('Effort is one of %s.' % ', '.join(EFFORTS))
        if model != cur['lead']['model'] or effort != cur['lead']['effort']:
            patch['lead'] = {'model': model, 'effort': effort}
            if model not in tuning['lead_models']:
                tuning['lead_models'] = tuning['lead_models'] + [model]
            lo, hi = tuning['effort']
            i = EFFORTS.index(effort)
            tuning['effort'] = [EFFORTS[min(EFFORTS.index(lo), i)], EFFORTS[max(EFFORTS.index(hi), i)]]
            patch['tuning'] = tuning
        if b.get('helpers_max', '') != '':
            try:
                hm = int(b['helpers_max'])
            except ValueError:
                raise ValueError('Helpers is a number, 0 to 4.')
            if hm != cur['helpers']['max']:
                patch['helpers'] = {**cur['helpers'], 'max': hm}
                tuning = patch.get('tuning') or json.loads(json.dumps(cur['tuning']))
                tuning['helpers'] = [min(tuning['helpers'][0], hm), hm]
                patch['tuning'] = tuning
        if b.get('verifier_mode') and b['verifier_mode'] != cur['verifier']['mode']:
            patch['verifier'] = {**cur['verifier'], 'mode': b['verifier_mode']}
            tuning = patch.get('tuning') or json.loads(json.dumps(cur['tuning']))
            if b['verifier_mode'] not in tuning['verifier']:
                tuning['verifier'] = tuning['verifier'] + [b['verifier_mode']]
            patch['tuning'] = tuning
        if b.get('verifier_model') and b['verifier_model'] != cur['verifier']['model']:
            patch['verifier'] = {**(patch.get('verifier') or cur['verifier']), 'model': b['verifier_model']}
        if b.get('budget_usd', '') != '':
            try:
                budget = round(float(str(b['budget_usd']).lstrip('$')), 2)
            except ValueError:
                raise ValueError('Budget is a number of dollars.')
            if budget != cur['limits']['budget_usd']:
                patch['limits'] = {**cur['limits'], 'budget_usd': budget}
                tuning = patch.get('tuning') or json.loads(json.dumps(cur['tuning']))
                tuning['budget_usd'] = [min(tuning['budget_usd'][0], budget), max(tuning['budget_usd'][1], budget)]
                patch['tuning'] = tuning
        if 'extra_instructions' in b:
            patch['extra_instructions'] = b['extra_instructions'] or None
        if 'remove_tools' in b:
            patch['remove_tools'] = [t for t in re.split(r'[\s,]+', b['remove_tools'] or '') if t] or None
        if 'select_auto' in b:
            patch['select_auto'] = str(b['select_auto']).lower() in ('1', 'true', 'on', 'yes')
        if not patch:
            raise ValueError('Nothing to change.')
        return patch

    # ---------------------------------------------------------------- pages
    def page_agents(self, rest, query, sid):
        if rest == '/agents':
            return self.page_agent_list(), 'agents'
        if rest == '/agents/new':
            return self.page_agent_new(sid), 'agents'
        m = re.fullmatch(r'/agents/draft/(D-[0-9a-f]{8})', rest)
        if m:
            return self.page_agent_draft(m.group(1), sid), 'agents'
        m = re.fullmatch(r'/agents/([a-z][a-z0-9-]{1,30})', rest)
        if m:
            if m.group(1) not in self.broker.agents.builtins:
                return self.page_own_agent(m.group(1), sid), 'agents'
            return self.page_agent(m.group(1), sid), 'agents'
        return None

    def task_lists(self):
        """0.56.1 (D3): ONE rule for Overview's "Needs your attention" and Agents › Tasks now (they listed 4 and 9).
        Returns (live, archived_waiting): background tasks that are queued, running or need the owner and are not archived;
        and tasks archived in the last 30 days while still waiting for the owner. An archived task left the gateway's live
        list a week after it stopped (deepwork.mjs KEEP_DAYS): /job ID still shows what it left, but it can no longer be
        answered or cancelled, so neither list offers that."""
        try:
            rows = self.broker.work.summaries(TASK_ROWS)
        except Exception:
            return [], []
        live, archived, now = [], [], (getattr(self, 'now', None) or time.time)()
        try:   # 0.57.6: closed here a moment ago; the plugin saves it as closed within about 20 s
            closing = set(self.broker.call('agent_close_requests', {'peek': True}, True).get('tasks') or [])
        except Exception:
            closing = set()
        for r in rows:
            if r.get('status') == 'needs_owner' and r.get('id') in closing:
                continue
            if r.get('kind') != 'job':
                continue
            if r.get('archived'):
                at = r['archived'] / 1000.0 if r['archived'] > 1e11 else r['archived']
                if r.get('status') == 'needs_owner' and now - at <= ARCHIVED_NOTE_DAYS * 86400:
                    archived.append(r)
                continue
            if r.get('status') in ('queued', 'running', 'needs_owner'):
                live.append(r)
        return live, archived

    def archived_note(self, archived=None):
        """One line about tasks archived unanswered (empty when there are none)."""
        if archived is None:
            archived = self.task_lists()[1]
        if not archived:
            return ''
        ids = [str(t['id']) for t in archived]
        return ('%d task%s waited a week for you and %s archived unanswered: %s. %s no longer be answered; '
                '/job %s shows what it left, and asking again starts it afresh.') % (
            len(ids), '' if len(ids) == 1 else 's', 'was' if len(ids) == 1 else 'were', ', '.join(ids[:8]) + (' …' if len(ids) > 8 else ''),
            'It can' if len(ids) == 1 else 'They can', ids[0])

    def running_tasks(self):
        out = []
        for r in self.task_lists()[0]:
            try:
                doc = self.broker.work.get(r['id']) or {}
            except Exception:
                doc = {}
            out.append({**r, 'setup': doc.get('setup'), 'spent': doc.get('spent_usd'), 'verify': doc.get('verify')})
        return out[:12]

    @staticmethod
    def close_button(tid):
        """0.57.6: Close for a task waiting for the owner (Overview's "Needs your attention" and Agents › Tasks now)."""
        return ('<button class="small" data-post="/tasks/%s/close" data-body="{}" data-confirm="Close %s? Do this once it is handled. '
                'It leaves this list; its notes and result are kept.">Close</button>') % (esc(tid), esc(tid))

    def models_missing_keys(self, models):
        """{model name: key name} for catalog models whose 'needs' key is not set in the server's .env (read for presence only)."""
        need = {k: m['needs'] for k, m in models.items() if m.get('needs')}
        if not need:
            return {}
        try:
            import setup_core
            env = setup_core.read_env(setup_core.INSTALL_DIR / '.env')
        except Exception:
            env = {}
        return {k: key for k, key in need.items() if not str(env.get(key) or os.environ.get(key) or '').strip()}

    def task_age(self, t):
        """0.56.0: how long a task has waited, so a task left 'needs owner' for weeks stands out (/jobcancel or answer it)."""
        t0 = t.get('updated') or t.get('created')
        if not t0:
            return ''
        t0 = t0 / 1000.0 if t0 > 1e11 else t0
        days = (self.now() - t0) / 86400
        if days < 1:
            return ''
        return ' · %s %d day%s ago%s' % ('waiting since' if t.get('status') == 'needs_owner' else 'last change', days, '' if int(days) == 1 else 's',
                                         ': answer it, or close it once it is handled' if t.get('status') == 'needs_owner' and days >= 7 else '')   # 0.57.6

    def page_agent_list(self):
        r = self.broker.call('agents_list', {}, True)
        rows = ''.join('<tr><td><a href="%s/agents/%s"><b>%s</b></a>%s</td><td class="small">%s</td><td>%s, %s</td><td>%d</td><td>%s</td><td>$%.2f</td><td class="small">%s</td></tr>' % (
            D().ROOT, esc(a['id']), esc(a['name']), (' <span class="chip">yours%s</span>' % ('' if a.get('enabled') else ', off')) if a.get('origin') == 'custom' else
            ' <span class="chip">your settings</span>' if a.get('changed') else ' <span class="chip">shipped</span>', esc(a['use_for']),
            esc(a['lead']['model']), esc(a['lead']['effort']), a['helpers']['max'], esc(a['verifier']['mode']), a['limits']['budget_usd'],
            ('%d tasks · %d done · %d changed by you' % (a['stats']['tasks'], a['stats']['done'], a['stats']['owner_changed'])) if a.get('stats') else '—')
            for a in r.get('agents', []))
        tasks = self.running_tasks()
        note = self.archived_note()
        opts = ''.join('<option value="%s">%s</option>' % (f, f) for f in FIELDS)
        trows = ''.join(
            '<li><b>%s</b> %s %s<div class="sub">%s%s</div>'
            '<form class="inline" data-post="/tasks/%s/agent" data-msg="#msg"><select name="field" aria-label="What to change">%s</select>'
            '<input type="text" name="value" aria-label="New value" placeholder="legal · opus · high · 2 · off · 12 · full" style="width:16em"><button class="small">Change</button></form>'
            '<button class="small" data-post="/tasks/%s/agent" data-body=\'{"field":"auto"}\'>Reset to automatic</button>%s</li>' % (
                esc(t['id']), esc(t['title'] or ''), A.chip(t['status']),
                esc(self.setup_line(t['setup'])) if t.get('setup') else 'agent setup not prepared yet',
                ((' · spent about $%.2f' % t['spent']) if t.get('spent') else '') + esc(self.task_age(t)), esc(t['id']), opts, esc(t['id']),
                (' ' + self.close_button(t['id'])) if t.get('status') == 'needs_owner' else '') for t in tasks) or '<li class="empty">No background task is queued or running.</li>'
        return ('<div class="grid"><section class="card wide"><h2>Agents</h2><p class="sub">Every background task runs under one of these. PROCURATOR picks the agent and tunes it for the task; '
                'you can name one in a request ("use the legal agent"), or in Telegram: <span class="tg">/agentonce NAME</span> · <span class="tg">/job ID agent NAME</span>. '
                'The twelve shipped agents cannot be deleted; tune them here and reset them at any time. Selection: %s.</p>'
                '<div class="actions"><a class="btn" href="' + D().ROOT + '/agents/new">New agent</a></div>'
                '<table><thead><tr><th>Agent</th><th>Use for</th><th>Lead</th><th>Helpers</th><th>Verifier</th><th>Budget</th><th>Last 30 days</th></tr></thead><tbody>%s</tbody></table></section>'
                '<section class="card wide"><h2>Tasks now</h2><p class="sub">Change a task\'s agent, model, effort, helpers, verifier, budget or tools. It applies at the task\'s next work session.</p>'
                '<ul class="plain">%s</ul>%s</section></div>') % ('automatic' if r.get('auto') else 'off (<span class="tg">/agents auto on</span>)', rows, trows,
                                                               ('<p class="sub" id="tasks-archived">%s</p>' % esc(note)) if note else '')

    # ---------------------------------------------------------------- 0.49.2: the owner's own agents
    def own_agents_api(self, method, parts, b, sid):
        """None when the path is not one of the builder's routes."""
        call = lambda action, args: self.broker.call(action, {**args, 'by': 'dashboard'}, True)
        builtins = self.broker.agents.builtins
        if method == 'POST' and parts == ['agents', 'new']:
            self.need_passkey(sid)
            if b.get('mode') == 'copy':
                r = call('agent_custom_copy', {'from': str(b.get('from') or ''), 'id': str(b.get('id') or '').strip().lower(), 'name': (b.get('name') or '').strip() or None})
            else:
                r = call('agent_custom_save', {'agent': self.own_from_form(b)})
            return {'ok': True, **r, 'message': 'Created %s (version %d, off). Open it under Your agents: run a dry run and a selection check, then enable it.' % (r['agent'], r['version'])}
        if method == 'POST' and parts == ['agents', 'import']:
            self.need_passkey(sid)
            r = call('agent_custom_import', {'file': b.get('file') or ''})
            return {'ok': True, **r, 'message': r['message'] + (' Changes: ' + '; '.join(r['diff'][:12]) if r.get('diff') else '') +
                    (' Note: ' + '; '.join(r['notes']) if r.get('notes') else '')}
        if parts[:2] == ['agents', 'draft']:
            if method == 'POST' and len(parts) == 2:
                self.need_passkey(sid)
                r = call('agent_builder_start', {'description': b.get('description') or ''})
                return {'ok': True, **r, 'message': 'Draft %s started. Open it under Drafts below.' % r['id']}
            if len(parts) >= 3 and not re.fullmatch(r'D-[0-9a-f]{8}', parts[2]):
                raise ValueError('Unknown draft.')
            if method == 'GET' and len(parts) == 3:
                return call('agent_builder_get', {'draft': parts[2]})
            if method == 'POST' and len(parts) == 3:
                self.need_passkey(sid)
                r = call('agent_builder_turn', {'draft': parts[2], 'message': b.get('message') or ''})
                return {'ok': True, **r, 'message': r.get('question') or r.get('summary') or 'Draft updated.'}
            if method == 'POST' and len(parts) == 4 and parts[3] == 'save':
                self.need_passkey(sid)
                r = call('agent_builder_save', {'draft': parts[2]})
                return {'ok': True, **r}
            raise ValueError('Not found.')
        if len(parts) == 3 and parts[1] not in builtins and re.fullmatch(r'[a-z][a-z0-9-]{1,30}', parts[1]):
            aid, verb = parts[1], parts[2]
            if method == 'GET' and verb == 'export':
                return call('agent_custom_export', {'id': aid})
            if method != 'POST':
                return None
            self.need_passkey(sid)
            if verb == 'save':
                cur = call('agent_custom_get', {'id': aid})['agent']
                r = call('agent_custom_save', {'agent': self.own_from_form(b, cur)})
                return {'ok': True, **r, 'message': 'Saved %s as version %d%s.%s' % (aid, r['version'], '' if r['enabled'] else ' (off)',
                                                                                   (' Changes: ' + '; '.join(r['changes'][:10])) if r.get('changes') else ' No changes.')}
            if verb == 'dryrun':
                r = call('agent_custom_dryrun', {'id': aid, 'request': b.get('request') or ''})
                t = r['tools']
                msg = ('Dry run (version %s): lead %s, %s · helpers up to %d · verifier %s · budget up to $%.2f · %d lead tools%s. Why: %s.' % (
                    r.get('version'), r['lead']['model'], r['lead']['effort'], r['helpers']['max'], 'on' if r['verifier']['on'] else 'off', r['budget_usd'],
                    len(t['lead']), ('; left out for this request: ' + ', '.join(t['left_out_for_this_request'][:12])) if t['left_out_for_this_request'] else '',
                    '; '.join('%s: %s' % kv for kv in r['reasons'].items())))
                return {'ok': True, **r, 'message': msg}
            if verb == 'selcheck':
                lines = lambda v: [x.strip(' -•') for x in str(v or '').splitlines() if x.strip()]
                r = call('agent_selection_check', {'id': aid, 'should': lines(b.get('should')), 'should_not': lines(b.get('should_not'))})
                extra = ''
                if r['took_builtin_cases']:
                    extra += ' Took: ' + '; '.join('"%s" (belongs to %s)' % (x['request'][:60], x['belongs_to']) for x in r['took_builtin_cases'][:5]) + '.'
                if r['should']['missed']:
                    extra += ' Missed: ' + '; '.join('"%s" went to %s' % (x['request'][:60], x['got']) for x in r['should']['missed'][:5]) + '.'
                if r['should_not']['wrongly_picked']:
                    extra += ' Wrongly picked: ' + '; '.join('"%s"' % x[:60] for x in r['should_not']['wrongly_picked'][:5]) + '.'
                return {'ok': True, **r, 'message': r['message'] + extra}
            if verb == 'enable':
                on = str(b.get('on')).lower() in ('1', 'true', 'on', 'yes')
                r = call('agent_custom_enable', {'id': aid, 'on': on})
                return {'ok': True, **r, 'message': ('Enabled %s (version %d): it can now run tasks%s.' % (aid, r['version'], '') if on else 'Turned %s off.' % aid)}
            if verb == 'archive':
                r = call('agent_custom_archive', {'id': aid})
                return {'ok': True, **r, 'message': 'Archived %s; its versions are kept for the tasks that ran under it.' % aid}
            if verb == 'restore':
                r = call('agent_custom_restore', {'id': aid, 'version': b.get('version')})
                return {'ok': True, **r, 'message': 'Restored as version %d of %s.' % (r['version'], aid)}
            raise ValueError('Not found.')
        return None

    def own_from_form(self, b, cur=None):
        """Form fields -> an agent definition. Fields the form does not show (read_first, tools.add/remove, model notes) are kept;
        a chosen model, effort, helpers, verifier or budget is added to the ranges the tuner may use."""
        b = {k: (v.strip() if isinstance(v, str) else v) for k, v in b.items()}
        a = json.loads(json.dumps(cur)) if cur else agent_builder.agent_from_draft({})
        if not cur:
            a['id'] = str(b.get('id') or '').lower()
        for f in ('name', 'use_for', 'not_for', 'instructions'):
            if f in b:
                a[f] = b[f]
        if 'rules' in b:
            a['rules'] = [x.strip(' -•') for x in str(b['rules']).splitlines() if x.strip()][:20]
        if any(k.startswith('conn_') for k in b):
            a['tools'] = {**a.get('tools', {}), 'connectors': {k[5:]: v for k, v in b.items() if k.startswith('conn_') and v in AP.LEVELS and v != 'off'}}
        tu = a.setdefault('tuning', {})
        if b.get('lead_model'):
            a['lead'] = {**a.get('lead', {}), 'model': b['lead_model']}
            tu['lead_models'] = sorted(set(tu.get('lead_models') or []) | {b['lead_model']})
            tu['auto_models'] = sorted(set(tu.get('auto_models') or []) | {b['lead_model']})
        if b.get('lead_effort') in AP.EFFORTS:
            e = b['lead_effort']
            a['lead'] = {**a.get('lead', {}), 'effort': e}
            lo, hi = tu.get('effort') or [e, e]
            tu['effort'] = [AP.EFFORTS[min(AP.EFFORTS.index(lo), AP.EFFORTS.index(e))], AP.EFFORTS[max(AP.EFFORTS.index(hi), AP.EFFORTS.index(e))]]
        if str(b.get('helpers_max', '')) != '':
            try:
                hm = max(0, min(4, int(b['helpers_max'])))
            except ValueError:
                raise ValueError('Helpers is a number, 0 to 4.')
            a['helpers'] = {**a.get('helpers', {}), 'max': hm}
            tu['helpers'] = [0, hm]
        if b.get('verifier_mode') in AP.VERIFIER_MODES:
            a['verifier'] = {**a.get('verifier', {}), 'mode': b['verifier_mode']}
            tu['verifier'] = sorted(set(tu.get('verifier') or []) | {b['verifier_mode']})
        if str(b.get('budget_usd', '')) != '':
            try:
                budget = round(float(str(b['budget_usd']).lstrip('$')), 2)
            except ValueError:
                raise ValueError('Budget is a number of dollars.')
            a['limits'] = {**a.get('limits', {}), 'budget_usd': budget}
            lo, hi = tu.get('budget_usd') or [budget, budget]
            tu['budget_usd'] = [min(lo, budget), max(hi, budget)]
        if 'health' in b:
            h = str(b['health']).lower() in ('1', 'true', 'on', 'yes')
            a['privacy'] = {**a.get('privacy', {}), 'health': h, **({'memory': 'off', 'machines': 'home'} if h else {})}
        if 'auto' in b:
            a['select'] = {**a.get('select', {}), 'auto': str(b['auto']).lower() in ('1', 'true', 'on', 'yes')}
        return a

    def own_form_html(self, post, cur=None, can=True):
        """The fields of one of the owner's agents (a new one when cur is None)."""
        a = cur or agent_builder.agent_from_draft({})
        models = AP.models()
        # 0.56.0: a model that needs a key this server does not have (Gemini: GEMINI_API_KEY in .env) is shown, marked and not
        # selectable, instead of failing when a task starts. The current choice stays selectable so an existing agent still saves.
        missing = self.models_missing_keys(models)
        mopts = lambda c: ''.join('<option value="%s"%s%s>%s</option>' % (k, ' selected' if k == c else '', ' disabled' if k in missing and k != c else '',
                                                                         esc('%s (%s)%s' % (m['label'], m['provider'], (' · needs ' + missing[k]) if k in missing else ''))) for k, m in sorted(models.items()))
        eopts = lambda c: ''.join('<option%s>%s</option>' % (' selected' if e == c else '', e) for e in AP.EFFORTS)
        vopts = ''.join('<option%s>%s</option>' % (' selected' if v == a['verifier']['mode'] else '', v) for v in AP.VERIFIER_MODES)
        cm = self.broker.agents.connector_map() or {}
        lv = lambda c: ''.join('<option%s>%s</option>' % (' selected' if l == a['tools']['connectors'].get(c, 'off') else '', l) for l in AP.LEVELS)
        conns = ''.join('<b>%s</b><span><select name="conn_%s" aria-label="%s level">%s</select> <span class="small">%s · %s</span></span>' % (
            esc(c), esc(c), esc(c), lv(c), esc((m.get('title') or '')[:60]), esc(m.get('class', 'general'))) for c, m in sorted(cm.items()))
        idrow = '' if cur else '<b>Id</b><span><input type="text" name="id" required pattern="[a-z][a-z0-9-]{1,30}" placeholder="credentialing" aria-label="Id"></span>'
        return ('<form data-post="%s" data-msg="#msg"><div class="kv">%s'
                '<b>Name</b><span><input type="text" name="name" value="%s" maxlength="40" aria-label="Name"></span>'
                '<b>Use for</b><span><input type="text" class="grow" name="use_for" value="%s" maxlength="300" aria-label="Use for"></span>'
                '<b>Not for</b><span><input type="text" class="grow" name="not_for" value="%s" maxlength="300" aria-label="Not for"></span>'
                '<b>Lead model</b><span><select name="lead_model" aria-label="Lead model">%s</select> effort <select name="lead_effort" aria-label="Lead effort">%s</select></span>'
                '<b>Helpers (at most)</b><span><input type="number" min="0" max="4" name="helpers_max" value="%d" aria-label="Helpers"></span>'
                '<b>Verifier</b><span><select name="verifier_mode" aria-label="Verifier">%s</select></span>'
                '<b>Budget per task ($)</b><span><input type="text" name="budget_usd" value="%g" style="width:6em" aria-label="Budget"></span>'
                '<b>Health data</b><span><select name="health" aria-label="Health data"><option value="no"%s>no</option><option value="yes"%s>yes: Anthropic models only, memory off, home machines</option></select></span>'
                '<b>Automatic selection</b><span><select name="auto" aria-label="Automatic selection"><option value="on"%s>picked when a request fits</option><option value="off"%s>only when I name it</option></select></span>'
                '</div><label>Instructions (written to the agent)</label><textarea class="full" name="instructions" rows="8" aria-label="Instructions">%s</textarea>'
                '<label>Rules (one per line)</label><textarea class="full" name="rules" rows="4" aria-label="Rules">%s</textarea>'
                '<h3>Tools by connector</h3><p class="sub">off · read · draft (drafts and its own notes) · act (actions; every one is still approved by you)</p><div class="kv">%s</div>'
                '<div class="actions"><button class="primary"%s>%s</button></div></form>') % (
            esc(post), idrow, esc(a.get('name', '')), esc(a.get('use_for', '')), esc(a.get('not_for', '')), mopts(a['lead']['model']), eopts(a['lead']['effort']),
            a['helpers']['max'], vopts, a['limits']['budget_usd'], '' if a['privacy']['health'] else ' selected', ' selected' if a['privacy']['health'] else '',
            ' selected' if a['select'].get('auto', True) else '', '' if a['select'].get('auto', True) else ' selected',
            esc(a.get('instructions', '')), esc('\n'.join(a.get('rules') or [])), conns, '' if can else ' disabled', 'Save as a new version' if cur else 'Create (it starts off)')

    def page_agent_new(self, sid):
        self.broker.call('agents_list', {}, True)        # the connector registry is attached on the first agents call
        can = self.vault_can_act(sid)
        lock = '' if can else '<p class="sub"><b>Sign in with a passkey to build agents.</b></p>'
        dis = '' if can else ' disabled'
        b = self.broker.agents.builder
        drafts = b.drafts() if b else []
        dl = ''.join('<li><a href="%s/agents/draft/%s"><b>%s</b></a> %s · %s</li>' % (D().ROOT, esc(d['id']), esc(d['name'] or d['id']), A.chip(d['status']),
                                                                                   esc(d['summary'] or 'in progress')) for d in drafts) or '<li class="empty">No drafts in progress.</li>'
        src = ''.join('<option value="%s">%s</option>' % (esc(a['id']), esc(a['name'])) for a in self.broker.agents.all())
        return ('<div class="grid"><section class="card wide"><h2>New agent</h2>%s<p class="sub">Your agent runs tasks like the shipped ones: the same approvals, gates and '
                'verifier. It starts off; you enable it with your passkey after a dry run and a selection check.</p></section>'
                '<section class="card"><h2>Describe it</h2><p class="sub">A guided session fills the draft; you review every field before saving.</p>'
                '<form data-post="/agents/draft" data-msg="#msg"><textarea class="full" name="description" rows="5" required aria-label="Description" '
                'placeholder="An agent that keeps my medical license, DEA registration, board certification and CAQH profile current: it tracks expiry dates, '
                'drafts renewals and calls the boards for status."></textarea><div class="actions"><button class="primary"%s>Start</button></div></form>'
                '<h3>Drafts</h3><ul class="plain">%s</ul></section>'
                '<section class="card"><h2>Copy an agent</h2><form data-post="/agents/new" data-msg="#msg"><input type="hidden" name="mode" value="copy"><div class="kv">'
                '<b>From</b><span><select name="from" aria-label="Copy from">%s</select></span>'
                '<b>New id</b><span><input type="text" name="id" required pattern="[a-z][a-z0-9-]{1,30}" aria-label="New id"></span>'
                '<b>Name</b><span><input type="text" name="name" maxlength="40" aria-label="Name"></span></div>'
                '<div class="actions"><button class="primary"%s>Copy</button></div></form>'
                '<h3>Import</h3><form data-post="/agents/import" data-msg="#msg"><textarea class="full" name="file" rows="4" aria-label="Agent file (JSON)" '
                'placeholder="Paste an exported agent file"></textarea><div class="actions"><button%s>Import (it lands off)</button></div></form></section>'
                '<section class="card wide"><h2>Fill in a form</h2>%s</section></div>') % (lock, dis, dl, src, dis, dis, self.own_form_html('/agents/new', None, can))

    def page_agent_draft(self, did, sid):
        can = self.vault_can_act(sid)
        d = self.broker.call('agent_builder_get', {'draft': did}, True)
        conv = ''.join('<li><b>%s:</b> %s</li>' % ('You' if m['who'] == 'you' else 'Builder', esc(m['text'])) for m in d['messages']) or '<li class="empty">—</li>'
        ag = d['agent']
        rows = ''.join('<b>%s</b><span>%s</span>' % (esc(k), esc(v)) for k, v in (
            ('Id', ag['id'] or '—'), ('Name', ag['name'] or '—'), ('Use for', ag['use_for'] or '—'), ('Not for', ag['not_for'] or '—'),
            ('Lead', '%s, %s' % (ag['lead']['model'], ag['lead']['effort'])), ('Helpers', ag['helpers']['max']), ('Verifier', ag['verifier']['mode']),
            ('Budget', '$%g' % ag['limits']['budget_usd']), ('Health', 'yes' if ag['privacy']['health'] else 'no'), ('Automatic', 'yes' if ag['select']['auto'] else 'no'),
            ('Tools', ', '.join('%s %s' % kv for kv in sorted(ag['tools']['connectors'].items())) or '—'), ('Rules', ' · '.join(ag['rules']) or '—')))
        probs = ''.join('<li>%s</li>' % esc(p) for p in d['problems'])
        dis = '' if can and d['status'] != 'saved' else ' disabled'
        return ('<div class="grid"><section class="card wide"><h2>Draft %s %s</h2>%s%s'
                '<div class="kv">%s</div><h3>Instructions</h3><pre class="small" style="white-space:pre-wrap">%s</pre>%s'
                '<div class="actions"><button class="primary" data-post="/agents/draft/%s/save"%s>Save as an agent (it starts off)</button></div></section>'
                '<section class="card"><h2>Conversation</h2><ul class="plain">%s</ul>'
                '<form data-post="/agents/draft/%s" data-msg="#msg"><textarea class="full" name="message" rows="3" required aria-label="Your answer or change"></textarea>'
                '<div class="actions"><button%s>Send</button></div></form></section></div>') % (
            esc(did), A.chip(d['status']), ('<p><b>Question:</b> %s</p>' % esc(d['question'])) if d.get('question') else '',
            ('<p class="sub">%s</p>' % esc(d['summary'])) if d.get('summary') else '', rows, esc(ag['instructions'] or '—'),
            ('<h3>Not ready to save</h3><ul class="plain">%s</ul>' % probs) if probs else '', esc(did), dis, conv, esc(did), dis)

    def page_own_agent(self, aid, sid):
        can = self.vault_can_act(sid)
        g = self.broker.call('agent_custom_get', {'id': aid}, True)
        if g.get('archived'):
            return '<div class="grid"><section class="card wide"><h2>%s <span class="chip">archived</span></h2><p class="sub">Its versions are kept for the tasks that ran under it.</p></section></div>' % esc(aid)
        a, t = g['agent'], g.get('tested') or {}
        d = self.broker.call('agent_get', {'id': aid}, True)
        sel = t.get('selection') or {}
        tests = 'dry run %s · selection check %s' % ('done' if t.get('dryrun') else 'not run',
                                                     ('passed (%s; %s)' % (sel.get('should'), sel.get('should_not')) if sel.get('ok') else 'failed') if sel else 'not run')
        dis = '' if can else ' disabled'
        vers = ''.join('<li>v%d · %s · %s %s</li>' % (v['version'], esc('; '.join(v['changes'][:4]) or 'no changes'), esc(v['by'] or ''),
                                                       ('<button class="small" data-post="/agents/%s/restore" data-body=\'{"version":%d}\'%s>Restore</button>' % (esc(aid), v['version'], dis)) if v['version'] != g['version'] else '<span class="chip">current</span>')
                       for v in g.get('versions') or [])
        switch = ('<button class="small" data-post="/agents/%s/enable" data-body=\'{"on":false}\'%s>Turn off</button>' % (esc(aid), dis)) if g['enabled'] else \
                 ('<button class="primary" data-post="/agents/%s/enable" data-body=\'{"on":true}\'%s>Enable</button>' % (esc(aid), dis))
        return ('<div class="grid"><section class="card wide"><h2>%s <span class="chip">yours · version %d · %s</span></h2><p>%s</p><p class="sub">Tests on this version: %s.</p>%s'
                '<div class="actions">%s<a class="btn small" href="%s/api/agents/%s/export">Export</a>'
                '<button class="small" data-post="/agents/%s/archive" data-confirm="Archive %s? It stops running tasks; its versions are kept."%s>Archive</button></div></section>'
                '<section class="card"><h2>Test before enabling</h2>'
                '<form data-post="/agents/%s/dryrun" data-msg="#msg" data-reload="no"><label>Dry run: a sample request (no task starts, no model call)</label>'
                '<input type="text" class="grow" name="request" required aria-label="Sample request"><div class="actions"><button%s>Dry run</button></div></form>'
                '<form data-post="/agents/%s/selcheck" data-msg="#msg"><label>Selection check: requests it should take (one per line)</label>'
                '<textarea class="full" name="should" rows="3" required aria-label="Should take"></textarea>'
                '<label>Requests it should not take (one per line)</label><textarea class="full" name="should_not" rows="3" required aria-label="Should not take"></textarea>'
                '<p class="sub">Runs the 24 shipped selection cases with this agent present, plus yours: about 30 small-model calls (roughly $0.35).</p>'
                '<div class="actions"><button%s>Run the selection check</button></div></form></section>'
                '<section class="card"><h2>Versions</h2><ul class="plain">%s</ul><h3>Tools now (%d)</h3><p class="small">%s</p></section>'
                '<section class="card wide"><h2>Edit</h2>%s</section></div>') % (
            esc(a['name']), g['version'], 'on' if g['enabled'] else 'off', esc(a['use_for']), esc(tests),
            '<p class="sub"><b>Health:</b> Anthropic models only, memory off, home machines only.</p>' if d.get('health') else '',
            switch, D().ROOT, esc(aid), esc(aid), esc(a['name']), dis, esc(aid), dis, esc(aid), dis, vers, len(d.get('tools') or []), esc(', '.join(d.get('tools') or [])),
            self.own_form_html('/agents/%s/save' % aid, a, can))

    @staticmethod
    def setup_line(s):
        if not s:
            return ''
        parts = ['%s · %s, %s' % (s.get('name'), s.get('lead', {}).get('model'), s.get('lead', {}).get('effort'))]
        if (s.get('helpers') or {}).get('max'):
            parts.append('up to %d helpers' % s['helpers']['max'])
        if (s.get('verifier') or {}).get('on'):
            parts.append('verifier %s' % s['verifier'].get('model'))
        if s.get('budget_usd'):
            parts.append('up to $%.2f' % s['budget_usd'])
        return ' · '.join(parts)

    def page_agent(self, aid, sid):
        d = self.broker.call('agent_get', {'id': aid}, True)
        models = d.get('models') or {}
        mopts = lambda cur, extra=(): ''.join('<option value="%s"%s>%s</option>' % (k, ' selected' if k == cur else '', esc(v)) for k, v in
                                              list(extra) + [(k, '%s (%s)' % (m['label'], m['provider'])) for k, m in sorted(models.items())])
        eopts = lambda cur: ''.join('<option%s>%s</option>' % (' selected' if e == cur else '', e) for e in EFFORTS)
        vopts = ''.join('<option%s>%s</option>' % (' selected' if v == d['verifier']['mode'] else '', v) for v in ('off', 'auto', 'always', 'code'))
        can = self.vault_can_act(sid)
        lock = '' if can else '<p class="sub"><b>Sign in with a passkey to change agents.</b></p>'
        form = ('<form data-post="/agents/%s/settings" data-msg="#msg">%s'
                '<div class="kv"><b>Lead model</b><span><select name="lead_model" aria-label="Lead model">%s</select></span>'
                '<b>Lead effort</b><span><select name="lead_effort" aria-label="Lead effort">%s</select></span>'
                '<b>Helpers (at most)</b><span><input type="number" min="0" max="4" name="helpers_max" value="%d" aria-label="Helpers"></span>'
                '<b>Verifier</b><span><select name="verifier_mode" aria-label="Verifier">%s</select> on <select name="verifier_model" aria-label="Verifier model">%s</select></span>'
                '<b>Budget per task ($)</b><span><input type="text" name="budget_usd" value="%g" aria-label="Budget" style="width:6em"></span>'
                '<b>Automatic selection</b><span><select name="select_auto" aria-label="Automatic selection"><option value="on"%s>picked automatically</option><option value="off"%s>only when named</option></select></span></div>'
                '<label>Added instructions (yours, after the shipped ones)</label><textarea name="extra_instructions" rows="4" aria-label="Added instructions">%s</textarea>'
                '<label>Tools to leave out (names, comma-separated; tools can be removed, never added)</label><input type="text" name="remove_tools" value="%s" aria-label="Tools to leave out">'
                '<div class="actions"><button class="primary"%s>Save as a new version</button></div></form>') % (
            esc(d['id']), lock, mopts(d['lead']['model'], [('chat', 'Your chat model (/ai)'), ('other-family', 'Another family than the lead')]), eopts(d['lead']['effort']), d['helpers']['max'],
            vopts, mopts(d['verifier']['model'], [('other-family', 'Another family than the lead')]), d['limits']['budget_usd'],
            ' selected' if d['auto'] else '', '' if d['auto'] else ' selected', esc(''), esc(''), '' if can else ' disabled')
        versions = ''.join('<li>v%d · %s · %s %s</li>' % (v['version'], esc(', '.join(v['fields']) or 'reset to shipped'), esc(v['by'] or ''),
                                                            ('<button class="small" data-post="/agents/%s/restore" data-body=\'{"version":%d}\'>Restore</button>' % (esc(d['id']), v['version'])) if can else '')
                           for v in d.get('versions') or []) or '<li class="empty">As shipped; no changes yet.</li>'
        conns = ''.join('<li>%s <span class="chip">%s</span></li>' % (esc(c), esc(l)) for c, l in sorted(d['connectors'].items()) if l != 'off')
        return ('<div class="grid"><section class="card wide"><h2>%s <span class="chip">shipped · cannot be deleted</span></h2><p>%s</p><p class="sub">Not for: %s</p>%s</section>'
                '<section class="card"><h2>Settings</h2>%s<div class="actions"><button class="small" data-post="/agents/%s/reset" data-confirm="Reset %s to the shipped setup?"%s>Reset to shipped</button></div></section>'
                '<section class="card"><h2>Rules (shipped ones are locked)</h2><ul class="plain">%s</ul><h3>Instructions</h3><pre class="small" style="white-space:pre-wrap">%s</pre></section>'
                '<section class="card"><h2>Tools (%d)</h2><ul class="plain">%s</ul><p class="sub">%s</p></section>'
                '<section class="card"><h2>Versions</h2><ul class="plain">%s</ul></section></div>') % (
            esc(d['name']), esc(d['use_for']), esc(d['not_for'] or '—'),
            '<p class="sub"><b>Health:</b> Anthropic models only, memory off, home machines only.</p>' if d.get('health') else '',
            form, esc(d['id']), esc(d['name']), '' if can else ' disabled', ''.join('<li>%s</li>' % esc(x) for x in d['rules']), esc(d['instructions']),
            len(d.get('tools') or []), conns, esc(', '.join(d.get('tools') or [])), versions)
