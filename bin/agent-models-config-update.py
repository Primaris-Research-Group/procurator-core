#!/usr/bin/env python3
"""The gateway's model list for background-task verifiers (0.56.3, Dec 6 2026). Idempotent; run during a deploy or upgrade.

Why: OpenClaw's agents.defaults.models is also its allowlist. A session can only switch to a model listed there, and a box
configured before 0.56.3 lists only Sonnet (plus the owner's /ai choices). A background task led by a GPT model has a Claude
verifier, and since 0.56.3 that verifier runs on Opus for high-stakes work and on Sonnet otherwise (owner decision, Dec 6).
With Opus missing, the check was refused ("model not allowed") and the answer went out unverified (task T-72, Dec 6).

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

MODELS = {
    'anthropic/claude-sonnet-5-5': {'alias': 'sonnet', 'params': {'cacheRetention': 'short', 'anthropicServerCompaction': True, 'anthropicCompactThreshold': 80000}},
    'anthropic/claude-opus-5-5': {'alias': 'opus', 'params': {'cacheRetention': 'short', 'anthropicServerCompaction': True, 'anthropicCompactThreshold': 60000}},
}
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
        if e.get('alias') in taken:        # an alias the owner already gave another model stays theirs
            e.pop('alias')
        models[ref] = e
        apply._added.add(ref)
        changes.append('agents.defaults.models.%s: added%s' % (ref, ' (alias %s)' % e['alias'] if e.get('alias') else ''))
    changes += cross_provider_fallback(c)
    return c, changes


PREFERRED_FALLBACK = ('openai/gpt-6.2-sol', 'openai/gpt-6.1-terra', 'anthropic/claude-sonnet-5-5')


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
    assert m['anthropic/claude-opus-5-5']['alias'] == 'opus' and ch == ['agents.defaults.models.anthropic/claude-opus-5-5: added (alias opus)'], ch
    assert c['agents']['defaults']['model'] == {'primary': 'anthropic/claude-sonnet-5-5'}, 'the main model is never changed'
    assert apply(c)[1] == [], 'idempotent'
    c2, ch2 = apply({})
    assert set(c2['agents']['defaults']['models']) == set(MODELS) and len(ch2) == 2, ch2
    c3, _ = apply({'agents': {'defaults': {'models': {'openai/gpt-6.1-terra': {'alias': 'opus'}}}}})
    assert 'alias' not in c3['agents']['defaults']['models']['anthropic/claude-opus-5-5'], 'an alias in use is not taken'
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
