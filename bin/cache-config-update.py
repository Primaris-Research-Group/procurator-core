#!/usr/bin/env python3
"""PROCURATOR 0.51.11, token economy part 2A: stop the per-call cache rewrite on OpenAI models.

Measured Nov 26, 2026: with OpenAI server-side compaction on at 80,000 tokens, every model call over that size
rewrote the whole conversation to the prompt cache (about $0.09 a call instead of about $0.005).

What this sets, for every openai/* model the config names:
  - params.responsesServerCompaction = false   (no server-side compaction)
  - params.responsesCompactEndpoint  = false   (budget compaction uses OpenClaw's own summary, not /responses/compact)
  - params.responsesCompactThreshold removed   (unused once the two above are off)
  - models.providers.openai.models[].contextTokens = CAP  (OpenClaw compacts locally about 20,000 below the cap; 0.59.21: 200,000,
    and a row still at the old 130,000 is raised)
and for all agents:
  - agents.defaults.compaction.recentTurnsPreserve = 3    (was 6; 3 is the gateway default)
  - agents.defaults.contextPruning.ttl = "30m"            (was 5m; the OpenAI prompt cache lives 30 minutes)

0.58.1 (Dec 16, 2026), the Claude prompt cache's life (cache_life). Read on the Claude Console that day: 92% of this box's cache
writes were billed at the 1-hour price, 2x input ($32.90 of $61.45 in Dec 10-15), against 1.25x for the 5-minute cache. The main
agent carried cacheRetention "long" (cost-config, Nov 5, when the chat ran on Sonnet); an agent's own value wins over a model's;
and background tasks, helpers, verifiers and the browser step worker are all sessions of the main agent. Their model calls are
seconds apart and every read renews the 5-minute life, so the 1-hour price bought nothing there. A second box installed fresh
(no agent value) showed no 1-hour writes at all. What this sets, on a box that has agents.entries.main:
  - every anthropic/* model in agents.defaults.models and agents.entries.main.models: params.cacheRetention = "short"
    (the chat's own model, when the chat runs on a Claude model, keeps "long" if it or the main agent had it)
  - agents.entries.main.params.cacheRetention is removed, so the models' own values apply. Its value is first copied to every
    model of another provider that has none, so nothing changes for those models (what the setting does there is not relied on)

Usage:  cache-config-update.py PATH            apply, in place (keeps the file's owner and mode)
        cache-config-update.py PATH --dry-run  print what would change, write nothing
        cache-config-update.py --self-test
Idempotent: a second run reports no changes."""
import json
import sys

CAP = 200000        # 0.59.21, was 130,000: see web-plugin/models.mjs OPENAI_CONTEXT_CAP
OLD_CAP = 130000
RECENT_TURNS = 3
PRUNE_TTL = '30m'


def _openai_id(ref):
    if isinstance(ref, str) and ref.startswith('openai/') and not ref.endswith('/*'):
        return ref.split('/', 1)[1]
    return None


def _primary(holder):
    m = holder.get('model') if isinstance(holder, dict) else None
    if isinstance(m, dict):
        return m.get('primary') if isinstance(m.get('primary'), str) else None
    return m if isinstance(m, str) else None


def cache_life(c):
    """0.58.1: Claude models on the 5-minute prompt cache; the main agent's own value no longer overrides them (module text).
    Changes c in place and returns the list of changes. A box without agents.entries.main is left alone."""
    changes = []
    agents = c.get('agents') if isinstance(c.get('agents'), dict) else {}
    defaults = agents.get('defaults') if isinstance(agents.get('defaults'), dict) else {}
    entries = agents.get('entries') if isinstance(agents.get('entries'), dict) else {}
    main = entries.get('main') if isinstance(entries.get('main'), dict) else None
    if main is None:
        return changes
    chat = _primary(main) or _primary(defaults)
    mp = main.get('params') if isinstance(main.get('params'), dict) else None
    held = mp.get('cacheRetention') if mp else None
    for where, models in (('agents.defaults.models', defaults.get('models')), ('agents.entries.main.models', main.get('models'))):
        if not isinstance(models, dict):
            continue
        for ref, entry in models.items():
            if not isinstance(ref, str) or '/' not in ref or ref.endswith('/*') or not isinstance(entry, dict):
                continue
            p = entry.get('params') if isinstance(entry.get('params'), dict) else None
            now = p.get('cacheRetention') if p else None
            if ref.startswith('anthropic/'):
                # the chat's own Claude model keeps the 1-hour cache it had (replies 10 to 50 minutes apart read it); every other
                # Claude model serves task sessions, whose calls are seconds apart
                want = 'long' if ref == chat and 'long' in (held, now) else 'short'
            elif held is not None and now is None:
                want = held
            else:
                continue
            if now != want:
                entry.setdefault('params', {})['cacheRetention'] = want
                changes.append('%s.%s.params.cacheRetention: %s -> %s' % (where, ref, json.dumps(now) if now is not None else '(unset)', json.dumps(want)))
    if held is not None:
        del mp['cacheRetention']
        if not mp:
            del main['params']
        changes.append('agents.entries.main.params.cacheRetention: %s -> removed (each model\'s own value applies)' % json.dumps(held))
    return changes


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
                if not isinstance(row.get('contextTokens'), int) or row['contextTokens'] > CAP or row['contextTokens'] == OLD_CAP:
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
    changes += cache_life(c)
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
    off = {'responsesServerCompaction': False, 'responsesCompactEndpoint': False, 'cacheRetention': 'long'}   # 0.58.1: carried from the main agent
    assert d['models']['openai/gpt-6.1-terra']['params'] == off
    assert d['models']['openai/gpt-6.1-sol']['params'] == off
    assert d['models']['openai/gpt-6.2-sol']['params'] == off
    assert d['models']['openai/*'] == {}
    assert d['models']['anthropic/claude-sonnet-5-5'] == before['agents']['defaults']['models']['anthropic/claude-sonnet-5-5']
    assert c['models']['providers']['openai']['models'] == [{'id': m, 'name': m, 'contextTokens': CAP} for m in ('gpt-6.1-terra', 'gpt-6.1-sol', 'gpt-6.2-sol')]
    assert d['compaction'] == {'mode': 'safeguard', 'recentTurnsPreserve': 3, 'midTurnPrecheck': {'enabled': True}}
    assert d['contextPruning'] == {'mode': 'cache-ttl', 'ttl': '30m', 'tools': {'allow': ['web_read']}}
    # 0.58.1: the main agent's own cache life is gone (the chat is on Terra here, so Sonnet stays on the 5-minute cache)
    want_entries = json.loads(json.dumps(before['agents']['entries'])); del want_entries['main']['params']
    assert c['agents']['entries'] == want_entries and c['session'] == before['session']
    assert len(ch) == 18, ch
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
    # 0.58.1 cache_life. The owner's box: chat on Terra with a Sonnet fallback, the main agent on "long", Opus listed "long" by hand.
    box = {'agents': {'defaults': {'model': {'primary': 'anthropic/claude-sonnet-5-5'},
                                   'models': {'anthropic/claude-sonnet-5-5': {'alias': 'sonnet', 'params': {'cacheRetention': 'short', 'anthropicCompactThreshold': 80000}},
                                              'anthropic/claude-opus-5-5': {'alias': 'opus', 'params': {'cacheRetention': 'long'}},
                                              'anthropic/claude-haiku-5-5': {},
                                              'openai/gpt-6.1-terra': {'params': {'responsesServerCompaction': False, 'responsesCompactEndpoint': False}},
                                              'openai/gpt-6.2-sol': {'params': {'cacheRetention': 'short'}},
                                              'google/gemini-4-argon': {}, 'openai/*': {}}},
                       'entries': {'main': {'params': {'cacheRetention': 'long', 'thinking': 'low'}, 'model': {'primary': 'openai/gpt-6.1-terra', 'fallbacks': ['anthropic/claude-sonnet-5-5']}},
                                   'phone': {'params': {'cacheRetention': 'short'}}}}}
    b0 = json.loads(json.dumps(box)); ch = cache_life(b0); m = b0['agents']['defaults']['models']
    assert m['anthropic/claude-sonnet-5-5']['params'] == {'cacheRetention': 'short', 'anthropicCompactThreshold': 80000}
    assert m['anthropic/claude-opus-5-5']['params'] == {'cacheRetention': 'short'} and m['anthropic/claude-haiku-5-5'] == {'params': {'cacheRetention': 'short'}}
    assert m['openai/gpt-6.1-terra']['params']['cacheRetention'] == 'long' and m['google/gemini-4-argon'] == {'params': {'cacheRetention': 'long'}}
    assert m['openai/gpt-6.2-sol']['params'] == {'cacheRetention': 'short'} and m['openai/*'] == {}          # a model's own value and a wildcard are kept
    assert b0['agents']['entries']['main']['params'] == {'thinking': 'low'} and b0['agents']['entries']['phone'] == box['agents']['entries']['phone']
    assert len(ch) == 5 and ch[-1].startswith('agents.entries.main.params.cacheRetention: "long" -> removed'), ch
    assert cache_life(b0) == [], 'second run must change nothing'
    # The chat on a Claude model keeps the 1-hour cache it had; the other Claude models still move to 5 minutes.
    b1 = json.loads(json.dumps(box)); b1['agents']['entries']['main']['model'] = {'primary': 'anthropic/claude-sonnet-5-5'}
    cache_life(b1); m1 = b1['agents']['defaults']['models']
    assert m1['anthropic/claude-sonnet-5-5']['params']['cacheRetention'] == 'long' and m1['anthropic/claude-opus-5-5']['params']['cacheRetention'] == 'short'
    assert cache_life(b1) == []
    # A fresh box (no agent value, models on "short"): nothing but the explicit value on a model that had none.
    b2 = json.loads(json.dumps(box)); del b2['agents']['entries']['main']['params']; b2['agents']['defaults']['models']['anthropic/claude-opus-5-5']['params'] = {'cacheRetention': 'short'}
    assert cache_life(b2) == ['agents.defaults.models.anthropic/claude-haiku-5-5.params.cacheRetention: (unset) -> "short"']
    assert cache_life({'agents': {'defaults': {'models': {'anthropic/claude-opus-5-5': {'params': {'cacheRetention': 'long'}}}}}}) == []   # no main agent: left alone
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
