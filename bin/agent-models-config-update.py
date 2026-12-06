#!/usr/bin/env python3
"""The gateway's model list for background-task verifiers (0.56.3, Dec 6 2026). Idempotent; run during a deploy or upgrade.

Why: OpenClaw's agents.defaults.models is also its allowlist. A session can only switch to a model listed there, and a box
configured before 0.56.3 lists only Sonnet (plus the owner's /ai choices). A background task led by a GPT model has a Claude
verifier, and since 0.56.3 that verifier runs on Opus for high-stakes work and on Sonnet otherwise (owner decision, Dec 6).
With Opus missing, the check was refused ("model not allowed") and the answer went out unverified (task T-72, Dec 6).

What it does: adds any model in MODELS that the list lacks, with the same parameters a fresh install gets
(bin/configure-gateway.py). It never removes a model, never changes an entry that exists and never changes the main model.
A changed file is backed up first. The gateway picks the list up when it restarts (the deploy restarts it).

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
    for ref, entry in MODELS.items():
        if ref in models:
            continue
        e = json.loads(json.dumps(entry))
        if e.get('alias') in taken:        # an alias the owner already gave another model stays theirs
            e.pop('alias')
        models[ref] = e
        changes.append('agents.defaults.models.%s: added%s' % (ref, ' (alias %s)' % e['alias'] if e.get('alias') else ''))
    return c, changes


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
