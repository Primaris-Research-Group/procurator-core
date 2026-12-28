#!/usr/bin/env python3
"""The gateway's model list and choices, moved to the newest release of each model the server already uses (web 0.59.17, Dec 27 2026).

    Claude Sonnet 5.5 -> 5.6 and Claude Opus 5.5 -> 5.6 (Anthropic, Dec 21), GPT-6.2 Astra -> 6.3 Astra (OpenAI, Dec 11): same prices.
    Claude Haiku 5.5, Claude Fable 5.2, GPT-6.2 Sol and GPT-6.1 Terra were the newest of their kind on Dec 27.

What it does to state/openclaw.json:
  - agents.defaults.models: the new model gets the old one's settings (its /effort too) and its short name; the old one stays listed
  - the chat's model and its fallbacks, and the gateway's default: old -> new; behind a new Claude stands the one before it, first, so a
    request the new one refuses is answered by the old one
  - every modelPolicy.allow list that names an old model names the new one too
  - call summaries: old -> new
  - the phone agent keeps its model: 5.6 always thinks before it speaks, and on a live call that is a pause
Each move is made ONCE per server (state/model-moves.json): an older model chosen later with /ai is not undone by the next update.

Why "thinking": the pinned gateway (2026.10.9) is older than 5.6 and would start it at high effort; Anthropic's own default is medium. The
rest of what 5.6 asks for the gateway already sends to Anthropic's API (checked Dec 27 on the real gateway against a stand-in that enforces
the migration guides): adaptive thinking, no forced tools, no sampling settings, and thinking blocks that no longer match are dropped.

Usage:  latest-models-config-update.py PATH            apply, in place (keeps the file's owner and mode)
        latest-models-config-update.py PATH --dry-run  print what would change, write nothing
        latest-models-config-update.py --self-test"""
import copy
import json
import os
import sys

MOVES = {'anthropic/claude-sonnet-5-5': 'anthropic/claude-sonnet-5-6', 'anthropic/claude-opus-5-5': 'anthropic/claude-opus-5-6',
         'openai/gpt-6.2-astra': 'openai/gpt-6.3-astra'}
CLAUDE = {'anthropic/claude-sonnet-5-6': {'alias': 'sonnet', 'params': {'cacheRetention': 'short', 'anthropicServerCompaction': True, 'anthropicCompactThreshold': 80000, 'thinking': 'medium'}},
          'anthropic/claude-opus-5-6': {'alias': 'opus', 'params': {'cacheRetention': 'short', 'anthropicServerCompaction': True, 'anthropicCompactThreshold': 60000, 'thinking': 'medium'}}}
KEEP_AGENTS = ('phone',)
DONE = 'model-moves.json'


def refs(model):
    """(primary, fallbacks) of a model setting, which is a name or {primary, fallbacks}."""
    if isinstance(model, str):
        return model, []
    if isinstance(model, dict):
        return model.get('primary') if isinstance(model.get('primary'), str) else None, [f for f in model.get('fallbacks') or [] if isinstance(f, str)]
    return None, []


def moved(model, moves):
    """The same setting with the new models; None when nothing in it moves."""
    primary, falls = refs(model)
    if not any(r in moves for r in [primary] + falls):
        return None
    out = []
    if primary in moves and primary.startswith('anthropic/'):
        out.append(primary)                                    # the one before it answers what the new one refuses
    for f in falls:
        out += [moves[f]] + ([f] if f.startswith('anthropic/') else []) if f in moves else [f]
    new = moves.get(primary, primary)
    seen, falls = {new}, []
    for f in out:
        if f not in seen:
            seen.add(f); falls.append(f)
    if isinstance(model, str) and not falls:
        return new
    made = {**(model if isinstance(model, dict) else {}), 'primary': new, 'fallbacks': falls}
    return None if made == model else made


def apply(c, moves=None):
    """Return (config, changes). moves: the ones to make (default: all)."""
    if not isinstance(c, dict):
        raise ValueError('The gateway config is not a JSON object.')
    moves = MOVES if moves is None else moves
    changes = []
    agents = c.setdefault('agents', {}); d = agents.setdefault('defaults', {}); entries = agents.get('entries') if isinstance(agents.get('entries'), dict) else {}
    shared = d.get('models') if isinstance(d.get('models'), dict) else d.setdefault('models', {})
    for old, new in moves.items():
        have = isinstance(shared.get(old), dict)
        if new not in shared and (have or new in CLAUDE):
            e = copy.deepcopy(shared[old]) if have else copy.deepcopy(CLAUDE[new])
            if new in CLAUDE:
                p = e.setdefault('params', {}) if isinstance(e.get('params', {}), dict) else {}
                if p.get('thinking') in (None, 'off', 'minimal', 'adaptive'):
                    p['thinking'] = 'medium'
                e['params'] = p
            taken = {v.get('alias') for k, v in shared.items() if isinstance(v, dict) and k != old}
            if e.get('alias') and e['alias'] in taken:
                e.pop('alias')
            if have and e.get('alias'):
                shared[old].pop('alias', None)
            shared[new] = e
            changes.append('agents.defaults.models.%s: added%s' % (new, ' with the settings of ' + old.split('/')[1] if have else ''))
    places = [('agents.defaults', d)] + [('agents.entries.' + n, e) for n, e in entries.items() if isinstance(e, dict)]
    for name, holder in places:
        if name.rsplit('.', 1)[-1] in KEEP_AGENTS:
            continue
        m = moved(holder.get('model'), moves)
        if m is not None:
            changes.append('%s.model: %s -> %s' % (name, json.dumps(holder['model']), json.dumps(m)))
            holder['model'] = m
        own = holder.get('models')
        if name != 'agents.defaults' and isinstance(own, dict):
            for old, new in moves.items():
                if isinstance(own.get(old), dict) and new not in own:
                    own[new] = copy.deepcopy(own[old]); changes.append('%s.models.%s: added with the settings of %s' % (name, new, old.split('/')[1]))
    for name, holder in places:
        allow = holder.get('modelPolicy', {}).get('allow') if isinstance(holder.get('modelPolicy'), dict) else None
        for old, new in moves.items():
            if isinstance(allow, list) and old in allow and new not in allow:
                allow.append(new); changes.append('%s.modelPolicy.allow: added %s' % (name, new))
    vc = ((c.get('plugins') or {}).get('entries') or {}).get('voice-call') if isinstance(c.get('plugins'), dict) else None
    reports = ((vc or {}).get('config') or {}).get('reports') if isinstance(vc, dict) else None
    if isinstance(reports, dict) and reports.get('summaryModel') in moves:         # written after a call has ended: nobody waits for it
        new = moves[reports['summaryModel']]; changes.append('call summaries: %s -> %s' % (reports['summaryModel'], new)); reports['summaryModel'] = new
        sub = vc.get('subagent')
        if isinstance(sub, dict) and isinstance(sub.get('allowedModels'), list) and new not in sub['allowedModels']:
            sub['allowedModels'] = sorted(set(sub['allowedModels'] + [new]))
    rows = (((c.get('models') or {}).get('providers') or {}).get('openai') or {}).get('models')
    for old, new in moves.items():
        if isinstance(rows, list) and new.startswith('openai/') and not any(isinstance(r, dict) and r.get('id') == new.split('/')[1] for r in rows):
            row = next((r for r in rows if isinstance(r, dict) and r.get('id') == old.split('/')[1]), None)
            if row:
                rows.append({**row, 'id': new.split('/')[1], 'name': new.split('/')[1]}); changes.append('models.providers.openai.models: added %s' % new.split('/')[1])
    return c, changes


def pending(state):
    """The moves this server has not made yet."""
    try:
        done = json.load(open(os.path.join(state, DONE)))
        done = {k: v for k, v in done.items() if isinstance(v, str)} if isinstance(done, dict) else {}
    except (OSError, ValueError):
        done = {}
    return {o: n for o, n in MOVES.items() if done.get(o) != n}, done


def mark(state, done, like=None):
    p = os.path.join(state, DONE)
    with open(p + '.tmp', 'w') as f:
        json.dump({**done, **MOVES}, f, indent=1)
    if like:
        st = os.stat(like); os.chown(p + '.tmp', st.st_uid, st.st_gid)
    os.chmod(p + '.tmp', 0o600); os.replace(p + '.tmp', p)


def self_test():
    box = {'agents': {'defaults': {'model': {'primary': 'anthropic/claude-sonnet-5-5'},
                                   'models': {'anthropic/claude-sonnet-5-5': {'alias': 'sonnet', 'params': {'cacheRetention': 'short', 'thinking': 'low'}},
                                              'anthropic/claude-opus-5-5': {'alias': 'opus', 'params': {'cacheRetention': 'long'}},
                                              'openai/gpt-6.2-astra': {'alias': 'astra', 'params': {'responsesServerCompaction': False}}, 'openai/gpt-6.1-terra': {}},
                                   'modelPolicy': {'allow': ['anthropic/claude-sonnet-5-5', 'openai/*']}},
                      'entries': {'main': {'model': {'primary': 'anthropic/claude-haiku-5-5', 'fallbacks': ['openai/gpt-6.1-terra', 'anthropic/claude-sonnet-5-5']}},
                                  'phone': {'model': 'anthropic/claude-sonnet-5-5'}}},
           'models': {'providers': {'openai': {'models': [{'id': 'gpt-6.2-astra', 'name': 'gpt-6.2-astra', 'contextTokens': 130000}]}}}}
    c, ch = apply(copy.deepcopy(box)); m = c['agents']['defaults']['models']
    assert m['anthropic/claude-sonnet-5-6'] == {'alias': 'sonnet', 'params': {'cacheRetention': 'short', 'thinking': 'low'}}, 'his effort goes along'
    assert m['anthropic/claude-opus-5-6'] == {'alias': 'opus', 'params': {'cacheRetention': 'long', 'thinking': 'medium'}}
    assert 'alias' not in m['anthropic/claude-sonnet-5-5'] and m['openai/gpt-6.3-astra']['alias'] == 'astra' and 'thinking' not in m['openai/gpt-6.3-astra']['params']
    assert c['agents']['defaults']['model'] == {'primary': 'anthropic/claude-sonnet-5-6', 'fallbacks': ['anthropic/claude-sonnet-5-5']}
    assert c['agents']['entries']['main']['model'] == {'primary': 'anthropic/claude-haiku-5-5', 'fallbacks': ['openai/gpt-6.1-terra', 'anthropic/claude-sonnet-5-6', 'anthropic/claude-sonnet-5-5']}
    assert c['agents']['entries']['phone'] == box['agents']['entries']['phone'], 'the phone agent is left alone'
    assert c['agents']['defaults']['modelPolicy']['allow'] == ['anthropic/claude-sonnet-5-5', 'openai/*', 'anthropic/claude-sonnet-5-6']
    assert [r['id'] for r in c['models']['providers']['openai']['models']] == ['gpt-6.2-astra', 'gpt-6.3-astra'] and c['models']['providers']['openai']['models'][1]['contextTokens'] == 130000
    again, none = apply(copy.deepcopy(c)); assert again == c and not none, none
    v = {'plugins': {'entries': {'voice-call': {'config': {'reports': {'summaryModel': 'anthropic/claude-sonnet-5-5'}}, 'subagent': {'allowedModels': ['anthropic/claude-sonnet-5-5']}}}}}
    e = apply(v)[0]['plugins']['entries']['voice-call']
    assert e['config']['reports']['summaryModel'] == 'anthropic/claude-sonnet-5-6' and e['subagent']['allowedModels'] == ['anthropic/claude-sonnet-5-5', 'anthropic/claude-sonnet-5-6']
    c2, _ = apply({'agents': {'entries': {'main': {'model': 'anthropic/claude-opus-5-5'}}}})
    assert c2['agents']['entries']['main']['model'] == {'primary': 'anthropic/claude-opus-5-6', 'fallbacks': ['anthropic/claude-opus-5-5']} and set(CLAUDE) <= set(c2['agents']['defaults']['models'])
    c3, ch3 = apply(copy.deepcopy(c2), {}); assert c3 == c2 and not ch3
    print('latest-models-config self-test OK')


def main(argv):
    if '--self-test' in argv:
        return self_test()
    path = next(a for a in argv if not a.startswith('--')); state = os.path.dirname(os.path.abspath(path))
    todo, done = pending(state)
    c, changes = apply(json.load(open(path)), todo)
    for line in changes or ['The newest models are set already.']:
        print(('would change: ' if '--dry-run' in argv and changes else '') + line)
    if '--dry-run' in argv:
        return
    if changes:
        st = os.stat(path); tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(c, f, indent=2, ensure_ascii=False)
        os.chown(tmp, st.st_uid, st.st_gid); os.chmod(tmp, st.st_mode & 0o777); os.replace(tmp, path)
    if todo:
        mark(state, done, path)


if __name__ == '__main__':
    main(sys.argv[1:])
