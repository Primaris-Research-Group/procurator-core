"""The agent builder (web 0.49.2): a guided session that drafts one of the owner's own agents from a description, and the
selection check every custom agent passes before it can be enabled.

Design: claude/PROCURATOR_AGENTS_RESEARCH_AND_DESIGN_2026-11-22.md, section 7; build plan
claude/PROCURATOR_0.49.2_AGENT_BUILDER_BUILD_PLAN_2026-11-22.md.

The session works like the Packet Composer: the model fills a structured draft only through tools (set_fields, ask_owner,
done); it never writes the agent file as text. The server checks every field the way a save does (agent_profiles.custom_checked)
and shows the owner the whole draft; nothing is saved until the owner presses Save, and a saved agent lands disabled.

The selection check runs the shipped selection bench (agent_bench.CASES, 24 requests) through the real selector with the new
agent present, plus the owner's own examples: requests it should take and requests it should not. It warns when the new agent
would take a request that belongs to a shipped agent, and it passes only when every "should" request picks the new agent and no
"should not" request does. About 30 small-model calls (Haiku 5.5, roughly $0.35), six at a time.

Everything here is owner-only: the broker routes these actions only through the owner socket (agent_profiles.Agents.call).
"""
import copy
import json
import re
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
import claude_api

import agent_profiles as ap

SESSION_MODEL = 'sonnet'          # catalog name; the guided session's model (build plan default 2)
MAX_TURNS = 12
MAX_STEPS_PER_TURN = 4
MAX_QUESTIONS = 3
DEFAULT_TUNING = {'helpers': [0, 2], 'verifier': ['auto']}

FIELDS = {
    'id': {'type': 'string', 'description': 'Short id: 2-31 lowercase letters, digits or dashes, starting with a letter (e.g. "credentialing").'},
    'name': {'type': 'string', 'description': 'Display name, up to 40 characters.'},
    'use_for': {'type': 'string', 'description': 'One specific sentence: the requests this agent should take. Never "everything".'},
    'not_for': {'type': 'string', 'description': 'One sentence: what it must not be used for.'},
    'instructions': {'type': 'string', 'description': 'Its role and method, written to the agent, up to 6000 characters.'},
    'rules': {'type': 'array', 'items': {'type': 'string'}, 'description': 'Up to 20 short rules it keeps.'},
    'connectors': {'type': 'object', 'additionalProperties': {'type': 'string', 'enum': list(ap.LEVELS)},
                   'description': 'Tool access by connector id: off, read, draft (drafts and own notes), act (actions, each still approved by the owner).'},
    'lead_model': {'type': 'string', 'description': 'Lead model, a catalog name.'},
    'lead_effort': {'type': 'string', 'enum': list(ap.EFFORTS)},
    'helpers_max': {'type': 'integer', 'description': 'Helpers at most, 0 to 4.'},
    'verifier_mode': {'type': 'string', 'enum': list(ap.VERIFIER_MODES)},
    'budget_usd': {'type': 'number', 'description': 'Budget per task in dollars, 0.10 to 200.'},
    'health': {'type': 'boolean', 'description': 'True only if it handles the owner\'s own health data (then Anthropic models only, memory off, home machines).'},
    'auto': {'type': 'boolean', 'description': 'Picked automatically when a request fits (true), or only when the owner names it (false).'},
}
TOOLS = [
    {'name': 'set_fields', 'description': 'Set or change fields of the draft agent. Only the fields you pass change.',
     'input_schema': {'type': 'object', 'properties': FIELDS, 'additionalProperties': False}},
    {'name': 'ask_owner', 'description': 'Ask the owner one short question you need answered to finish the draft.',
     'input_schema': {'type': 'object', 'properties': {'question': {'type': 'string'}}, 'required': ['question']}},
    {'name': 'done', 'description': 'The draft is complete; summarize it in one or two sentences for the owner.',
     'input_schema': {'type': 'object', 'properties': {'summary': {'type': 'string'}}, 'required': ['summary']}},
]


def agent_from_draft(d):
    """The draft's fields -> an agent definition for agent_profiles (defaults for what the draft leaves out)."""
    d = d or {}
    lead_model = d.get('lead_model') or 'sonnet'
    effort = d.get('lead_effort') or 'medium'
    hmax = d.get('helpers_max') if isinstance(d.get('helpers_max'), int) else 0
    budget = d.get('budget_usd') if isinstance(d.get('budget_usd'), (int, float)) else 3
    mode = d.get('verifier_mode') or 'auto'
    health = bool(d.get('health'))
    vmodel = 'other-family' if not health else ('opus' if lead_model != 'opus' else 'sonnet')
    return {
        'id': d.get('id') or '', 'name': d.get('name') or '', 'origin': 'custom', 'use_for': d.get('use_for') or '', 'not_for': d.get('not_for') or '',
        'instructions': d.get('instructions') or '', 'rules': list(d.get('rules') or [])[:20], 'read_first': [],
        'lead': {'model': lead_model, 'effort': effort},
        'helpers': {'max': hmax, 'model': 'sonnet', 'effort': 'medium'},
        'verifier': {'mode': mode, 'model': vmodel, 'checks': ''},
        'routine_model': 'haiku',
        'tools': {'connectors': dict(d.get('connectors') or {}), 'add': [], 'remove': []},
        'privacy': {'health': health, 'memory': 'off' if health else 'on', 'machines': 'home' if health else 'any'},
        'limits': {'budget_usd': budget, 'max_legs': 6},
        'tuning': {'effort': [effort, effort], 'helpers': [0, max(0, min(4, hmax))], 'lead_models': [lead_model], 'auto_models': [lead_model],
                   'verifier': [mode], 'budget_usd': [min(budget, max(0.1, budget / 2)), max(budget, min(200, budget * 2))]},
        'select': {'auto': d.get('auto', True) is not False},
    }


def connectors_text(agents):
    cm = agents.connector_map() or {}
    lines = []
    for cid, m in sorted(cm.items()):
        risks = {}
        for spec in (m.get('tools') or {}).values():
            risks[spec.get('risk')] = risks.get(spec.get('risk'), 0) + 1
        lines.append('- %s (%s, class %s): %s' % (cid, (m.get('title') or cid)[:60], m.get('class', 'general'),
                                                 ', '.join('%d %s' % (n, r) for r, n in sorted(risks.items(), key=lambda x: str(x[0])))))
    return '\n'.join(lines)


def system_text(agents):
    models = ap.models()
    return ('You help the owner of PROCURATOR, a personal administrative agent, build one agent of their own: a saved setup that '
            'background tasks run under. Work through tools only: set_fields to fill or change the draft, ask_owner for one short '
            'question when you truly need it (at most %d in the whole session), done when the draft is complete. Never write the '
            'agent as text in your reply.\n\n'
            'Rules you keep:\n'
            '- use_for is one specific sentence. An agent that claims everything is refused at the selection check.\n'
            '- Give each connector the lowest level that does the job: read, then draft, then act. Every action at the act level is still '
            'approved by the owner; nothing an agent says changes that, and its text must not ask to skip approvals, gates or checks.\n'
            '- No passwords, codes, keys or account numbers anywhere in the agent.\n'
            '- Health: only an agent for the owner\'s own health data sets health true, and then every model is an Anthropic model.\n'
            '- Instructions are written to the agent: its role, its method, what to deliver, what to leave as a [blank] for the owner.\n\n'
            'Connectors on this box:\n%s\n\nModels (catalog names): %s.\n'
            'Shipped agents already cover: %s. The owner\'s agent should fill a gap, or specialize one of these.' % (
                MAX_QUESTIONS, connectors_text(agents), ', '.join('%s (%s)' % (k, v['provider']) for k, v in sorted(models.items())),
                '; '.join('%s: %s' % (a['id'], a['use_for']) for a in agents.all(custom=False))))


class Builder:
    def __init__(self, agents, key_reader=None, caller=None, now=time.time, select_caller=None):
        self.agents, self.key_reader, self.now = agents, key_reader, now
        self.caller = caller          # (key, system, messages, tools, model=...) -> Messages API JSON (composer.anthropic_call)
        self.select_caller = select_caller
        agents.builder = self
        with agents.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS drafts(id TEXT PRIMARY KEY,at REAL,updated REAL,messages TEXT,draft TEXT,status TEXT,question TEXT,'
                       'summary TEXT,questions INTEGER DEFAULT 0,turns INTEGER DEFAULT 0)')

    # ---------------------------------------------------------------- store
    def _get(self, did):
        with self.agents.db() as db:
            r = db.execute('SELECT * FROM drafts WHERE id=?', (did,)).fetchone()
        if not r:
            raise ap.AgentError('No draft %r.' % did)
        return dict(r)

    def _put(self, did, **kw):
        cols = ','.join('%s=?' % k for k in kw)
        with self.agents.db() as db:
            db.execute('UPDATE drafts SET %s,updated=? WHERE id=?' % cols, (*kw.values(), self.now(), did))

    def drafts(self, n=10):
        """Drafts not yet saved, newest first (the New agent page)."""
        with self.agents.db() as db:
            rows = db.execute("SELECT id,status,updated,summary,draft FROM drafts WHERE status<>'saved' ORDER BY updated DESC LIMIT ?", (n,)).fetchall()
        return [{'id': r['id'], 'status': r['status'], 'updated': r['updated'], 'summary': r['summary'],
                 'name': json.loads(r['draft'] or '{}').get('name') or ''} for r in rows]

    def view(self, did):
        r = self._get(did)
        draft = json.loads(r['draft'] or '{}')
        agent = agent_from_draft(draft)
        try:
            self.agents.custom_checked(agent)
            problems = []
        except ap.AgentError as e:
            problems = [str(e)]
        msgs = []
        for m in json.loads(r['messages'] or '[]'):
            if m['role'] == 'user' and isinstance(m['content'], str):
                msgs.append({'who': 'you', 'text': m['content']})
            elif m['role'] == 'assistant':
                t = ' '.join(c.get('text', '') for c in m['content'] if c.get('type') == 'text').strip()
                if t:
                    msgs.append({'who': 'builder', 'text': t})
        return {'id': did, 'status': r['status'], 'question': r['question'], 'summary': r['summary'], 'draft': draft, 'agent': agent,
                'problems': problems, 'messages': msgs[-20:], 'turns': r['turns']}

    # ---------------------------------------------------------------- the guided session
    def start(self, description, by='owner'):
        description = str(description or '').strip()
        if len(description) < 20:
            raise ap.AgentError('Describe the agent in a sentence or two: what it is for and what it should do.')
        if len(description) > 4000:
            raise ap.AgentError('Keep the description under 4,000 characters.')
        if self.agents.health_text(description):
            raise ap.AgentError('The description carries your health details. Describe the agent without them.')
        did = 'D-' + secrets.token_hex(4)
        with self.agents.db() as db:
            db.execute('INSERT INTO drafts(id,at,updated,messages,draft,status) VALUES(?,?,?,?,?,?)', (did, self.now(), self.now(), '[]', '{}', 'open'))
        return self.turn(did, 'Build this agent for me: ' + description, by)

    def turn(self, did, message, by='owner'):
        r = self._get(did)
        if r['status'] == 'saved':
            raise ap.AgentError('This draft was saved as an agent; open the agent to change it.')
        if r['turns'] >= MAX_TURNS:
            raise ap.AgentError('This draft has had %d turns; save it and edit the agent on its page.' % MAX_TURNS)
        message = str(message or '').strip()[:4000]
        if not message:
            raise ap.AgentError('Write an answer or a change.')
        if self.agents.health_text(message):
            raise ap.AgentError('That message carries your health details; leave them out.')
        key = self.key_reader() if self.key_reader else None
        if not key or not self.caller:
            raise ap.AgentError('No Anthropic key on this box: use the form or a copy of a shipped agent instead.')
        msgs = json.loads(r['messages'] or '[]')
        draft = json.loads(r['draft'] or '{}')
        msgs.append({'role': 'user', 'content': message})
        model = (ap.models().get(SESSION_MODEL) or {}).get('id') or claude_api.SONNET
        question, summary, status, asked = None, None, 'open', r['questions']
        for _ in range(MAX_STEPS_PER_TURN):
            out = self.caller(key, system_text(self.agents) + '\n\nThe draft so far:\n' + json.dumps(draft, sort_keys=True)[:6000], msgs, TOOLS, model=model)
            content = out.get('content') or []
            msgs.append({'role': 'assistant', 'content': content})
            calls = [c for c in content if c.get('type') == 'tool_use']
            if not calls:
                break
            results, stop = [], False
            for c in calls:
                name, inp = c.get('name'), c.get('input') or {}
                if name == 'set_fields':
                    draft, note = self.apply(draft, inp)
                    results.append({'type': 'tool_result', 'tool_use_id': c['id'], 'content': note})
                elif name == 'ask_owner':
                    if asked >= MAX_QUESTIONS:
                        results.append({'type': 'tool_result', 'tool_use_id': c['id'], 'content': 'No more questions: finish the draft with sensible defaults and call done.'})
                        continue
                    question, asked, stop = str(inp.get('question') or '')[:400], asked + 1, True
                    results.append({'type': 'tool_result', 'tool_use_id': c['id'], 'content': 'Asked; the owner\'s answer comes in the next message.'})
                elif name == 'done':
                    summary, status, stop = str(inp.get('summary') or '')[:600], 'ready', True
                    results.append({'type': 'tool_result', 'tool_use_id': c['id'], 'content': 'Shown to the owner for review.'})
                else:
                    results.append({'type': 'tool_result', 'tool_use_id': c['id'], 'content': 'Unknown tool.', 'is_error': True})
            msgs.append({'role': 'user', 'content': results})
            if stop:
                break
        self._put(did, messages=json.dumps(msgs)[:400000], draft=json.dumps(draft), status=status, question=question, summary=summary,
                  questions=asked, turns=r['turns'] + 1)
        return self.view(did)

    @staticmethod
    def apply(draft, inp):
        """Merge set_fields input into the draft, keeping only known fields of the right type; the note lists what was refused."""
        d, refused = dict(draft), []
        for k, v in (inp or {}).items():
            spec = FIELDS.get(k)
            if not spec:
                refused.append(k)
                continue
            t = spec['type']
            ok = (t == 'string' and isinstance(v, str)) or (t == 'integer' and isinstance(v, int) and not isinstance(v, bool)) or \
                 (t == 'number' and isinstance(v, (int, float)) and not isinstance(v, bool)) or (t == 'boolean' and isinstance(v, bool)) or \
                 (t == 'array' and isinstance(v, list) and all(isinstance(x, str) for x in v)) or \
                 (t == 'object' and isinstance(v, dict) and all(isinstance(x, str) and x in ap.LEVELS for x in v.values()))
            if not ok or ('enum' in spec and v not in spec['enum']):
                refused.append(k)
                continue
            d[k] = v
        problems = []
        try:
            ap.validate(agent_from_draft(d))
        except ap.AgentError as e:
            problems.append(str(e)[:600])
        return d, ('Saved.' if not refused else 'Saved, except these fields with a wrong type or value: %s.' % ', '.join(refused)) + \
            (' The draft does not pass the checks yet: %s' % problems[0] if problems else ' The draft passes the schema checks.')

    def save(self, did, by='owner'):
        r = self._get(did)
        agent = agent_from_draft(json.loads(r['draft'] or '{}'))
        out = self.agents.custom_save(agent, by)
        self._put(did, status='saved')
        return {**out, 'message': 'Saved %s as version %d, disabled. Run a dry run and a selection check, then enable it.' % (out['agent'], out['version'])}

    # ---------------------------------------------------------------- the selection check
    def selection_check(self, aid, should=(), should_not=(), by='owner'):
        import agent_bench
        cand = self.agents.effective(aid)
        if cand['origin'] != 'custom':
            raise ap.AgentError('The selection check is for your own agents.')
        should = [str(x).strip()[:600] for x in (should or []) if str(x).strip()][:5]
        should_not = [str(x).strip()[:600] for x in (should_not or []) if str(x).strip()][:5]
        if not should or not should_not:
            raise ap.AgentError('Give at least one request this agent should take and one it should not.')
        if any(self.agents.health_text(x) for x in should + should_not):
            raise ap.AgentError('Leave your health details out of the examples.')
        trial = copy.deepcopy(cand)
        trial['enabled'] = True
        trial['select'] = {**trial['select'], 'auto': True}
        pool = [self.agents.effective(x) for x in self.agents.builtins] + \
               [self.agents.effective(x) for x in self.agents.custom_ids(enabled=True) if x != aid] + [trial]
        sel = self.agents.selector

        def one(req):
            try:
                p = sel.select(pool, request=req, health=self.agents.health_text(req), auto=True, examples=())
                return p['agent'], p.get('by'), p.get('confidence')
            except Exception as e:
                return None, 'error', str(e)[:80]

        bench = [(want, req) for want, req, kw in agent_bench.CASES if not kw]
        reqs = [r for _, r in bench] + should + should_not
        with ThreadPoolExecutor(6) as ex:
            got = list(ex.map(one, reqs))
        bench_got, should_got, not_got = got[:len(bench)], got[len(bench):len(bench) + len(should)], got[len(bench) + len(should):]
        taken = [{'request': req, 'belongs_to': want} for (want, req), g in zip(bench, bench_got) if g[0] == aid]
        moved = [{'request': req, 'expected': want, 'got': g[0]} for (want, req), g in zip(bench, bench_got) if g[0] not in (want, aid)]
        should_miss = [{'request': r, 'got': g[0]} for r, g in zip(should, should_got) if g[0] != aid]
        not_hit = [r for r, g in zip(should_not, not_got) if g[0] == aid]
        ok = not should_miss and not not_hit
        result = {'at': self.now(), 'ok': ok, 'version': cand.get('custom_version'), 'bench_cases': len(bench), 'took_builtin_cases': taken,
                  'other_misses': moved, 'should': {'asked': len(should), 'picked': len(should) - len(should_miss), 'missed': should_miss},
                  'should_not': {'asked': len(should_not), 'wrongly_picked': not_hit}, 'calls': len(reqs)}
        self.agents.mark_tested(aid, cand.get('custom_version'), 'selection', {k: result[k] for k in ('at', 'ok')} |
                                {'warnings': len(taken), 'should': '%d/%d' % (result['should']['picked'], len(should)),
                                 'should_not': '%d/%d kept off' % (len(should_not) - len(not_hit), len(should_not))})
        msg = ('Selection check passed' if ok else 'Selection check failed') + ': %d of %d "should" requests picked it; %d of %d "should not" kept off.' % (
            result['should']['picked'], len(should), len(should_not) - len(not_hit), len(should_not))
        if taken:
            msg += ' Warning: it took %d request%s that belong%s to shipped agents.' % (len(taken), '' if len(taken) == 1 else 's', 's' if len(taken) == 1 else '')
        result['message'] = msg
        return result

    # ---------------------------------------------------------------- broker actions (owner socket only; see Agents.call)
    def call(self, action, a, by='owner'):
        if action == 'agent_builder_start':
            return self.start(a.get('description'), by)
        if action == 'agent_builder_turn':
            return self.turn(str(a.get('draft') or ''), a.get('message'), by)
        if action == 'agent_builder_get':
            return self.view(str(a.get('draft') or ''))
        if action == 'agent_builder_save':
            return self.save(str(a.get('draft') or ''), by)
        if action == 'agent_selection_check':
            return self.selection_check(str(a.get('id') or ''), a.get('should') or [], a.get('should_not') or [], by)
        raise ap.AgentError('Unknown builder action %s.' % action)
