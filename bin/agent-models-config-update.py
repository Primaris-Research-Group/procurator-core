#!/usr/bin/env python3
"""The gateway's model list for background-task verifiers (0.56.3, Dec 6 2026). Idempotent; run during a deploy or upgrade.

Why: OpenClaw's agents.defaults.models is also its allowlist. A session can only switch to a model listed there, and a box
configured before 0.56.3 lists only Sonnet (plus the owner's /ai choices). A background task led by a GPT model has a Claude
verifier, and since 0.56.3 that verifier runs on Opus for high-stakes work and on Sonnet otherwise (owner decision, Dec 6).
With Opus missing, the check was refused ("model not allowed") and the answer went out unverified (task T-72, Dec 6).

Correction (Dec 8): on OpenClaw 2026.8.1 and later the list above is only the catalog. What a session may switch to is
modelPolicy.allow, and an agent's own agents.entries.<id>.modelPolicy.allow replaces the default one. The owner's box had
agents.entries.main.modelPolicy.allow with five OpenAI models only (not written by PROCURATOR), so every background task
(sessions of the main agent) was refused Sonnet and Opus ("model not allowed") and ran on the chat's model instead:
T-82 to T-84, Dec 8. This script now also adds the MODELS refs to a non-empty allow list of the defaults and of the main
agent. An empty or missing policy allows every model and is left alone.

What it does: adds any model in MODELS that the list lacks, with the same parameters a fresh install gets
(bin/configure-gateway.py). It never removes a model, never changes an entry that exists and never changes the main model.
A changed file is backed up first. The gateway picks the list up when it restarts (the deploy restarts it).

Also (Dec 7): the chat's fallbacks. On Dec 6 the Anthropic account ran out of credit and the chat, on Sonnet with Opus as its
only fallback, could not answer at all. When the main model and all its fallbacks are on one provider and the list holds a
model of another provider (so that provider's key works on this box), one such model is added as the last fallback. /ai does
the same from 0.56.3 on.

    sudo python3 bin/agent-models-config-update.py [/opt/procurator/state/openclaw.json]
    python3 bin/agent-models-config-update.py --self-test
"""
import json
import os
import shutil
import sys
import time

MODELS = {       # 0.59.17: Sonnet 5.6 and Opus 5.6; the 5.5 ones stay listed behind them (bin/latest-models-config-update.py moves the choices)
    'anthropic/claude-sonnet-5-6': {'alias': 'sonnet', 'params': {'cacheRetention': 'short', 'anthropicServerCompaction': True, 'anthropicCompactThreshold': 80000, 'thinking': 'medium'}},
    'anthropic/claude-opus-5-6': {'alias': 'opus', 'params': {'cacheRetention': 'short', 'anthropicServerCompaction': True, 'anthropicCompactThreshold': 60000, 'thinking': 'medium'}},
    'anthropic/claude-sonnet-5-5': {'params': {'cacheRetention': 'short', 'anthropicServerCompaction': True, 'anthropicCompactThreshold': 80000}},
    'anthropic/claude-opus-5-5': {'params': {'cacheRetention': 'short', 'anthropicServerCompaction': True, 'anthropicCompactThreshold': 60000}},
}
# 0.57.8 (the server's record of browser task 4b2df8d2, Dec 13: "worker on claude-haiku-5-5 failed: model not allowed"): the
# routine-step worker of a browser task (/webspeed, on by default) is a session of the main agent too, on Haiku unless the owner
# chose another model. The Dec 8 correction added only the verifier models to the allow list, so on a box whose main agent has
# its own list the worker was refused in its first second and every approved errand ran on the chat's model. These refs are added
# to a non-empty allow list like MODELS; they are not added to the catalog (a fresh install's list stays MODELS).
ALLOW_ALSO = ('anthropic/claude-haiku-5-5',)
DEFAULT_PATH = '/opt/procurator/state/openclaw.json'


def apply(c):
    """Return (config, changes)."""
    if not isinstance(c, dict):
        raise ValueError('The gateway config is not a JSON object.')
    d = c.setdefault('agents', {}).setdefault('defaults', {})
    models = d.get('models')
    if models is None:
        models = d['models'] = {}
    if not isinstance(models, dict):
        raise ValueError('agents.defaults.models is not an object; inspect it before changing it.')
    taken = {v.get('alias') for v in models.values() if isinstance(v, dict)}
    changes = []
    apply._added = set()
    for ref, entry in MODELS.items():
        if ref in models:
            continue
        e = json.loads(json.dumps(entry))
        if e.get('alias') and e['alias'] in taken:        # an alias the owner already gave another model stays theirs
            e.pop('alias')
        models[ref] = e
        apply._added.add(ref)
        changes.append('agents.defaults.models.%s: added%s' % (ref, ' (alias %s)' % e['alias'] if e.get('alias') else ''))
    changes += model_policy(c)
    changes += cross_provider_fallback(c)
    return c, changes


TASK_AGENTS = ('main',)       # background-task sessions are sessions of the main agent (agent:main:deepwork-...)


def allowed_by(allow, ref):
    """True when an allow list lets ref through: an exact ref, or a trailing wildcard such as anthropic/*."""
    for a in allow:
        if not isinstance(a, str):
            continue
        if a == ref or (a.endswith('*') and ref.startswith(a[:-1])):
            return True
    return False


def model_policy(c):
    """Add the task models to every non-empty modelPolicy.allow that governs task sessions. Never creates or empties a policy."""
    agents = c.get('agents') or {}
    places = [('agents.defaults', agents.get('defaults'))] + [('agents.entries.%s' % a, (agents.get('entries') or {}).get(a)) for a in TASK_AGENTS]
    out = []
    for name, holder in places:
        policy = holder.get('modelPolicy') if isinstance(holder, dict) else None
        allow = policy.get('allow') if isinstance(policy, dict) else None
        if not isinstance(allow, list) or not allow:
            continue                  # no policy, or an empty one: every model is allowed
        for ref in list(MODELS) + list(ALLOW_ALSO):
            if not allowed_by(allow, ref):
                allow.append(ref)
                out.append('%s.modelPolicy.allow: added %s' % (name, ref))
    return out


def effective_allow(c, agent='main'):
    """The allow list that governs an agent's sessions: its own if set, else the default; None when unrestricted."""
    agents = c.get('agents') or {}
    own = (((agents.get('entries') or {}).get(agent) or {}).get('modelPolicy') or {})
    if isinstance(own, dict) and isinstance(own.get('allow'), list):
        return own['allow'] or None
    default = ((agents.get('defaults') or {}).get('modelPolicy') or {})
    if isinstance(default, dict) and isinstance(default.get('allow'), list):
        return default['allow'] or None
    return None


PREFERRED_FALLBACK = ('openai/gpt-6.2-sol', 'openai/gpt-6.1-terra', 'anthropic/claude-sonnet-5-6', 'anthropic/claude-sonnet-5-5')


def cross_provider_fallback(c):
    """The main agent's model with fallbacks all on one provider gets one more, on another provider this box already uses."""
    main = (((c.get('agents') or {}).get('entries') or {}).get('main') or {}).get('model')
    if not isinstance(main, dict) or not isinstance(main.get('primary'), str):
        return []
    fallbacks = main.get('fallbacks') if isinstance(main.get('fallbacks'), list) else []
    used = {r.split('/')[0] for r in [main['primary']] + [f for f in fallbacks if isinstance(f, str)] if '/' in r}
    if len(used) != 1:
        return []
    listed = [r for r in c['agents']['defaults']['models'] if '/' in r and r.split('/')[0] not in used and r not in MODELS_ADDED_HERE(c)]
    pick = next((r for r in PREFERRED_FALLBACK if r in listed), listed[0] if listed else None)
    if not pick:
        return []
    main['fallbacks'] = fallbacks + [pick]
    return ['agents.entries.main.model.fallbacks: added %s (another provider, in case %s is unavailable)' % (pick, next(iter(used)))]


def MODELS_ADDED_HERE(c):
    """Models this run put on the list itself are no evidence that their provider's key works here."""
    return getattr(apply, '_added', set())


def self_test():
    c, ch = apply({'agents': {'defaults': {'model': {'primary': 'anthropic/claude-sonnet-5-5'},
                                           'models': {'anthropic/claude-sonnet-5-5': {'alias': 'sonnet', 'params': {'cacheRetention': 'long'}}}}}})
    m = c['agents']['defaults']['models']
    assert m['anthropic/claude-sonnet-5-5'] == {'alias': 'sonnet', 'params': {'cacheRetention': 'long'}}, 'an existing entry is never changed'
    assert m['anthropic/claude-opus-5-6']['alias'] == 'opus' and len(ch) == 3 and 'agents.defaults.models.anthropic/claude-opus-5-6: added (alias opus)' in ch, ch
    assert 'alias' not in m['anthropic/claude-sonnet-5-6'] and 'alias' not in m['anthropic/claude-opus-5-5'], 'an alias in use is not taken'
    assert c['agents']['defaults']['model'] == {'primary': 'anthropic/claude-sonnet-5-5'}, 'the main model is never changed'
    assert apply(c)[1] == [], 'idempotent'
    c2, ch2 = apply({})
    assert set(c2['agents']['defaults']['models']) == set(MODELS) and len(ch2) == len(MODELS), ch2
    c3, _ = apply({'agents': {'defaults': {'models': {'openai/gpt-6.1-terra': {'alias': 'opus'}}}}})
    assert 'alias' not in c3['agents']['defaults']['models']['anthropic/claude-opus-5-6'], 'an alias in use is not taken'
    assert 'openai/gpt-6.1-terra' in c3['agents']['defaults']['models'], 'nothing is removed'
    # The chat's fallbacks: all on Anthropic, and the box already uses an OpenAI model -> one OpenAI fallback is added, once.
    box = {'agents': {'entries': {'main': {'model': {'primary': 'anthropic/claude-sonnet-5-5', 'fallbacks': ['anthropic/claude-opus-5-5']}}},
                      'defaults': {'models': {'anthropic/claude-sonnet-5-5': {}, 'openai/gpt-6.1-terra': {'alias': 'terra'}}}}}
    c4, ch4 = apply(box)
    assert c4['agents']['entries']['main']['model']['fallbacks'] == ['anthropic/claude-opus-5-5', 'openai/gpt-6.1-terra'], ch4
    assert not [x for x in apply(c4)[1] if 'fallbacks' in x], 'idempotent'
    # Two providers already, or no other provider in use on this box: left alone (Opus added by this run is not evidence).
    mixed = {'agents': {'entries': {'main': {'model': {'primary': 'openai/gpt-6.1-terra', 'fallbacks': ['anthropic/claude-sonnet-5-5']}}}, 'defaults': {'models': {'openai/gpt-6.1-terra': {}}}}}
    assert apply(mixed)[0]['agents']['entries']['main']['model']['fallbacks'] == ['anthropic/claude-sonnet-5-5']
    only = {'agents': {'entries': {'main': {'model': {'primary': 'openai/gpt-6.1-terra', 'fallbacks': []}}}, 'defaults': {'models': {'openai/gpt-6.1-terra': {}}}}}
    assert apply(only)[0]['agents']['entries']['main']['model']['fallbacks'] == [], 'Sonnet was added to the list by this run, which proves no key'
    # Dec 8: the main agent's own allow list (five OpenAI models on the owner's box) gets the task models; nothing is removed.
    pol = {'agents': {'defaults': {'models': {'anthropic/claude-sonnet-5-5': {}}},
                      'entries': {'main': {'modelPolicy': {'allow': ['openai/gpt-6.1-terra', 'openai/gpt-6.2-sol']}}, 'phone': {'model': 'anthropic/claude-sonnet-5-5'}}}}
    c5, ch5 = apply(pol)
    assert c5['agents']['entries']['main']['modelPolicy']['allow'] == ['openai/gpt-6.1-terra', 'openai/gpt-6.2-sol', *MODELS, 'anthropic/claude-haiku-5-5'], ch5
    assert 'anthropic/claude-haiku-5-5' not in c5['agents']['defaults']['models'], 'the worker model is allowed, not added to the catalog'
    assert 'modelPolicy' not in c5['agents']['entries']['phone'] and 'modelPolicy' not in c5['agents']['defaults'], 'a policy is never created'
    assert effective_allow(c5) == c5['agents']['entries']['main']['modelPolicy']['allow'] and not [x for x in apply(c5)[1] if 'modelPolicy' in x], 'idempotent'
    wild = {'agents': {'defaults': {'modelPolicy': {'allow': ['anthropic/*', 'openai/gpt-6.1-terra']}}, 'entries': {'main': {'modelPolicy': {'allow': []}}}}}
    assert not [x for x in apply(wild)[1] if 'modelPolicy' in x], 'a wildcard already allows them; an empty list allows everything'
    assert effective_allow(wild) is None and effective_allow({'agents': {'defaults': {'modelPolicy': {'allow': ['openai/*']}}}}) == ['openai/*']
    for bad in ([], {'agents': {'defaults': {'models': []}}}):
        try:
            apply(bad)
            raise AssertionError('should refuse %r' % (bad,))
        except ValueError:
            pass
    print('agent-models-config self-test OK')


def main(argv):
    if argv[1:2] == ['--self-test']:
        self_test()
        return 0
    path = argv[1] if len(argv) > 1 else DEFAULT_PATH
    with open(path) as f:
        c = json.load(f)
    c, changes = apply(c)
    if not changes:
        print('Gateway model list: already has %s.' % ', '.join(sorted(MODELS)))
        return 0
    backup = path + '.before-models-' + time.strftime('%Y%m%dT%H%M%S')
    shutil.copy2(path, backup)
    st = os.stat(path)
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(c, f, indent=2)
    try:
        os.chown(tmp, st.st_uid, st.st_gid)
    except PermissionError:
        pass
    os.chmod(tmp, st.st_mode & 0o777)
    os.replace(tmp, path)
    print('Gateway model list (backup %s):' % backup)
    for x in changes:
        print('  ' + x)
    print('Restart the gateway for it to take effect (a deploy does this).')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
