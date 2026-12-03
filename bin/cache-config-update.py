#!/usr/bin/env python3
"""PROCURATOR 0.51.11, token economy part 2A: stop the per-call cache rewrite on OpenAI models.

Measured Nov 26, 2026: with OpenAI server-side compaction on at 80,000 tokens, every model call over that size
rewrote the whole conversation to the prompt cache (about $0.09 a call instead of about $0.005).

What this sets, for every openai/* model the config names:
  - params.responsesServerCompaction = false   (no server-side compaction)
  - params.responsesCompactEndpoint  = false   (budget compaction uses OpenClaw's own summary, not /responses/compact)
  - params.responsesCompactThreshold removed   (unused once the two above are off)
  - models.providers.openai.models[].contextTokens = CAP  (OpenClaw compacts locally about 20,000 below the cap)
and for all agents:
  - agents.defaults.compaction.recentTurnsPreserve = 3    (was 6; 3 is the gateway default)
  - agents.defaults.contextPruning.ttl = "30m"            (was 5m; the OpenAI prompt cache lives 30 minutes)

Usage:  cache-config-update.py PATH            apply, in place (keeps the file's owner and mode)
        cache-config-update.py PATH --dry-run  print what would change, write nothing
        cache-config-update.py --self-test
Idempotent: a second run reports no changes."""
import json
import sys

CAP = 130000
RECENT_TURNS = 3
PRUNE_TTL = '30m'


def _openai_id(ref):
    if isinstance(ref, str) and ref.startswith('openai/') and not ref.endswith('/*'):
        return ref.split('/', 1)[1]
    return None


def apply(c):
    changes = []
    agents = c.setdefault('agents', {})
    defaults = agents.setdefault('defaults', {})
    entries = agents.get('entries') if isinstance(agents.get('entries'), dict) else {}
    shared = defaults.setdefault('models', {})

    # every OpenAI model an agent can land on gets a shared entry, so the settings below reach it
    refs = []
    for holder in [defaults] + [e for e in entries.values() if isinstance(e, dict)]:
        m = holder.get('model')
        if isinstance(m, dict):
            refs += [m.get('primary')] + list(m.get('fallbacks') or [])
        elif isinstance(m, str):
            refs.append(m)
    for ref in refs:
        if _openai_id(ref) and ref not in shared:
            shared[ref] = {}
            changes.append('agents.defaults.models.%s: entry added' % ref)

    holders = [('agents.defaults.models', shared)]
    for name, e in entries.items():
        if isinstance(e, dict) and isinstance(e.get('models'), dict):
            holders.append(('agents.entries.%s.models' % name, e['models']))
    ids = []
    for where, models in holders:
        for ref, entry in models.items():
            mid = _openai_id(ref)
            if not mid or not isinstance(entry, dict):
                continue
            if mid not in ids:
                ids.append(mid)
            p = entry.setdefault('params', {})
            for key in ('responsesServerCompaction', 'responsesCompactEndpoint'):
                if p.get(key) is not False:
                    changes.append('%s.%s.params.%s: %s -> false' % (where, ref, key, json.dumps(p.get(key, '(unset)'))))
                    p[key] = False
            if 'responsesCompactThreshold' in p:
                changes.append('%s.%s.params.responsesCompactThreshold: %s -> removed' % (where, ref, p.pop('responsesCompactThreshold')))

    # agent-wide params only when they already carry one of these keys
    for name, e in entries.items():
        p = e.get('params') if isinstance(e, dict) else None
        if isinstance(p, dict):
            if p.get('responsesServerCompaction') is True:
                changes.append('agents.entries.%s.params.responsesServerCompaction: true -> false' % name)
                p['responsesServerCompaction'] = False
            if 'responsesCompactThreshold' in p:
                changes.append('agents.entries.%s.params.responsesCompactThreshold: %s -> removed' % (name, p.pop('responsesCompactThreshold')))

    if ids:
        provider = c.setdefault('models', {}).setdefault('providers', {}).setdefault('openai', {})
        listed = provider.setdefault('models', [])
        for mid in ids:
            row = next((r for r in listed if isinstance(r, dict) and r.get('id') == mid), None)
            if row is None:
                # the gateway rejects a model row without a name (seen Nov 26: the whole config was restored from last-known-good)
                listed.append({'id': mid, 'name': mid, 'contextTokens': CAP})
                changes.append('models.providers.openai.models: added {id: %s, name: %s, contextTokens: %d}' % (mid, mid, CAP))
            else:
                if not isinstance(row.get('name'), str):
                    changes.append('models.providers.openai.models[%s].name: (unset) -> %s' % (mid, mid))
                    row['name'] = mid
                if not isinstance(row.get('contextTokens'), int) or row['contextTokens'] > CAP:
                    changes.append('models.providers.openai.models[%s].contextTokens: %s -> %d' % (mid, row.get('contextTokens', '(unset)'), CAP))
                    row['contextTokens'] = CAP

    comp = defaults.get('compaction')
    if isinstance(comp, dict) and isinstance(comp.get('recentTurnsPreserve'), int) and comp['recentTurnsPreserve'] > RECENT_TURNS:
        changes.append('agents.defaults.compaction.recentTurnsPreserve: %d -> %d' % (comp['recentTurnsPreserve'], RECENT_TURNS))
        comp['recentTurnsPreserve'] = RECENT_TURNS

    prune = defaults.get('contextPruning')
    if isinstance(prune, dict) and prune.get('mode') == 'cache-ttl' and prune.get('ttl') == '5m':
        changes.append('agents.defaults.contextPruning.ttl: 5m -> %s' % PRUNE_TTL)
        prune['ttl'] = PRUNE_TTL
    return c, changes


def self_test():
    base = {'agents': {'defaults': {
        'model': {'primary': 'anthropic/claude-sonnet-5-5'},
        'models': {'anthropic/claude-sonnet-5-5': {'params': {'cacheRetention': 'short', 'anthropicCompactThreshold': 80000}},
                   'openai/gpt-6.1-terra': {'params': {'responsesServerCompaction': True, 'responsesCompactThreshold': 80000}},
                   'openai/gpt-6.1-sol': {'params': {'responsesServerCompaction': True, 'responsesCompactThreshold': 80000}},
                   'openai/*': {}},
        'contextPruning': {'mode': 'cache-ttl', 'ttl': '5m', 'tools': {'allow': ['web_read']}},
        'compaction': {'mode': 'safeguard', 'recentTurnsPreserve': 6, 'midTurnPrecheck': {'enabled': True}}},
        'entries': {'main': {'params': {'cacheRetention': 'long'},
                             'model': {'primary': 'openai/gpt-6.1-terra', 'fallbacks': ['anthropic/claude-sonnet-5-5']}},
                    'helper': {'model': {'primary': 'openai/gpt-6.2-sol'}},
                    'phone': {'params': {'cacheRetention': 'short'}}}},
        'session': {'reset': {'mode': 'daily', 'atHour': 4}}}
    before = json.loads(json.dumps(base))
    c, ch = apply(json.loads(json.dumps(base)))
    d = c['agents']['defaults']
    assert d['models']['openai/gpt-6.1-terra']['params'] == {'responsesServerCompaction': False, 'responsesCompactEndpoint': False}
    assert d['models']['openai/gpt-6.1-sol']['params'] == {'responsesServerCompaction': False, 'responsesCompactEndpoint': False}
    assert d['models']['openai/gpt-6.2-sol']['params'] == {'responsesServerCompaction': False, 'responsesCompactEndpoint': False}
    assert d['models']['openai/*'] == {}
    assert d['models']['anthropic/claude-sonnet-5-5'] == before['agents']['defaults']['models']['anthropic/claude-sonnet-5-5']
    assert c['models']['providers']['openai']['models'] == [{'id': m, 'name': m, 'contextTokens': CAP} for m in ('gpt-6.1-terra', 'gpt-6.1-sol', 'gpt-6.2-sol')]
    assert d['compaction'] == {'mode': 'safeguard', 'recentTurnsPreserve': 3, 'midTurnPrecheck': {'enabled': True}}
    assert d['contextPruning'] == {'mode': 'cache-ttl', 'ttl': '30m', 'tools': {'allow': ['web_read']}}
    assert c['agents']['entries'] == before['agents']['entries'] and c['session'] == before['session']
    assert len(ch) == 14, ch
    assert apply(c)[1] == [], 'second run must change nothing'
    # an existing provider block and lower values are kept
    kept = {'agents': {'defaults': {'models': {'openai/gpt-6.1-terra': {'alias': 'terra', 'params': {'responsesServerCompaction': False, 'transport': 'sse'}}},
                                    'compaction': {'recentTurnsPreserve': 2}, 'contextPruning': {'mode': 'cache-ttl', 'ttl': '1h'}}},
            'models': {'providers': {'openai': {'apiKey': 'x', 'models': [{'id': 'gpt-6.1-terra', 'name': 'Terra', 'contextTokens': 90000}]}}}}
    k, chk = apply(json.loads(json.dumps(kept)))
    assert k['models']['providers']['openai'] == kept['models']['providers']['openai']
    assert k['agents']['defaults']['models']['openai/gpt-6.1-terra'] == {'alias': 'terra', 'params': {'responsesServerCompaction': False, 'transport': 'sse', 'responsesCompactEndpoint': False}}
    assert k['agents']['defaults']['compaction'] == {'recentTurnsPreserve': 2} and k['agents']['defaults']['contextPruning']['ttl'] == '1h'
    assert chk == ['agents.defaults.models.openai/gpt-6.1-terra.params.responsesCompactEndpoint: "(unset)" -> false'], chk
    bare = {'agents': {'defaults': {'models': {'openai/gpt-6.1-terra': {}}}}, 'models': {'providers': {'openai': {'models': [{'id': 'gpt-6.1-terra', 'contextTokens': CAP}]}}}}
    assert apply(bare)[0]['models']['providers']['openai']['models'] == [{'id': 'gpt-6.1-terra', 'contextTokens': CAP, 'name': 'gpt-6.1-terra'}]
    assert apply({})[1] == [] and apply({'agents': {'defaults': {'model': {'primary': 'anthropic/claude-sonnet-5-5'}}}})[1] == []
    print('cache-config self-test OK')


def main(argv):
    if '--self-test' in argv:
        return self_test()
    args = [a for a in argv if not a.startswith('--')]
    if len(args) != 1:
        sys.exit(__doc__)
    path, dry = args[0], '--dry-run' in argv
    with open(path) as f:
        text = f.read()
    config, changes = apply(json.loads(text))
    provider = ((json.loads(text).get('models') or {}).get('providers') or {}).get('openai')
    print('models.providers.openai before: %s' % ('keys ' + ', '.join(sorted(provider)) if isinstance(provider, dict) else 'not present'))
    for line in changes or ['no changes: already set']:
        print(('would change: ' if dry and changes else '') + line)
    if changes and not dry:
        out = json.dumps(config, indent=2, ensure_ascii=False) + '\n'
        json.loads(out)
        with open(path, 'w') as f:      # in place: the gateway's file owner and mode stay as they are
            f.write(out)
        print('written: %s (%d change%s)' % (path, len(changes), '' if len(changes) == 1 else 's'))


if __name__ == '__main__':
    main(sys.argv[1:])
