#!/usr/bin/env python3
"""0.58.2 (Dec 16, 2026). The owner: "from now, lets set default model to haiku 5.5 medium effort". The owner's chat on
Claude Haiku 5.5 at medium effort, the same settings /ai haiku and /effort medium save. bin/deploy-procurator-web.sh applies it
ONCE (a marker file in the state folder), through settings_step (the gateway checks a copy first), so a later /ai or /effort
choice is not undone by the next deploy.

What this sets:
  - agents.entries.main.model = {primary: anthropic/claude-haiku-5-5, fallbacks: [openai/gpt-6.1-terra, ...]}
    Terra first: another provider, so an Anthropic outage or an empty Anthropic balance (Dec 6, Dec 10) does not stop the chat.
    A Gemini last resort that was already a fallback stays last.
  - agents.defaults.models["anthropic/claude-haiku-5-5"]: alias "haiku" when it has none; params:
      thinking "medium"                                   (OpenClaw sends it as Anthropic's effort; what /effort medium saves)
      anthropicServerCompaction true, anthropicCompactThreshold 80000
                                                          (models.mjs paramsFor; a Haiku call over 100K tokens costs 5x)
      cacheRetention "short"                              (the browser step worker runs on Haiku too, calls seconds apart; 0.58.1)
  - agents.entries.main.models["anthropic/claude-haiku-5-5"].params.thinking, when the main agent's own list holds one (it would
    win over the shared entry): "medium" too.
  - agents.defaults.models["openai/gpt-6.1-terra"]: an entry is added when missing (local compaction, as cache-config sets it),
    so the fallback is a model the gateway knows.
Not touched: agents.entries.main.params (a "thinking" value there is reported), other agents, other models.

Usage:  chat-default-config-update.py PATH            apply, in place (keeps the file's owner and mode)
        chat-default-config-update.py PATH --dry-run  print what would change, write nothing
        chat-default-config-update.py PATH --check    exit 0 when the chat already runs on Haiku 5.5 at medium effort
        chat-default-config-update.py --self-test
Idempotent: a second run reports no changes."""
import json
import sys

HAIKU = 'anthropic/claude-haiku-5-5'
TERRA = 'openai/gpt-6.1-terra'
LAST_RESORT = 'google/gemini-3.8-flash'
EFFORT = 'medium'
HAIKU_PARAMS = {'thinking': EFFORT, 'anthropicServerCompaction': True, 'anthropicCompactThreshold': 80000, 'cacheRetention': 'short'}


def _dict(holder, key):
    if not isinstance(holder.get(key), dict):
        holder[key] = {}
    return holder[key]


def apply(c):
    changes = []
    agents = _dict(c, 'agents')
    defaults = _dict(agents, 'defaults')
    entries = _dict(agents, 'entries')
    main = _dict(entries, 'main')
    shared = _dict(defaults, 'models')

    old = main.get('model')
    old_primary = old.get('primary') if isinstance(old, dict) else old if isinstance(old, str) else None
    old_falls = list(old.get('fallbacks') or []) if isinstance(old, dict) else []
    falls = [TERRA] + ([LAST_RESORT] if LAST_RESORT in old_falls else [])
    want = {'primary': HAIKU, 'fallbacks': falls}
    if not (isinstance(old, dict) and old.get('primary') == HAIKU and list(old.get('fallbacks') or []) == falls):
        model = dict(old) if isinstance(old, dict) else {}
        model.update(want)
        main['model'] = model
        changes.append('agents.entries.main.model: %s -> %s (fallbacks %s)' % (old_primary or '(unset)', HAIKU, ', '.join(falls)))

    entry = _dict(shared, HAIKU)
    if 'alias' not in entry:
        entry['alias'] = 'haiku'
        changes.append('agents.defaults.models.%s.alias: (unset) -> "haiku"' % HAIKU)
    params = _dict(entry, 'params')
    for key, value in HAIKU_PARAMS.items():
        if params.get(key) != value:
            changes.append('agents.defaults.models.%s.params.%s: %s -> %s' % (HAIKU, key, json.dumps(params[key]) if key in params else '(unset)', json.dumps(value)))
            params[key] = value

    own = main.get('models') if isinstance(main.get('models'), dict) else {}
    oe = own.get(HAIKU)
    if isinstance(oe, dict) and isinstance(oe.get('params'), dict) and 'thinking' in oe['params'] and oe['params']['thinking'] != EFFORT:
        changes.append('agents.entries.main.models.%s.params.thinking: %s -> "%s"' % (HAIKU, json.dumps(oe['params']['thinking']), EFFORT))
        oe['params']['thinking'] = EFFORT

    if TERRA not in shared:
        shared[TERRA] = {'alias': 'terra', 'params': {'responsesServerCompaction': False, 'responsesCompactEndpoint': False}}
        changes.append('agents.defaults.models.%s: entry added (the fallback)' % TERRA)
    return c, changes


def is_set(c):
    agents = c.get('agents') if isinstance(c.get('agents'), dict) else {}
    main = (agents.get('entries') or {}).get('main') if isinstance(agents.get('entries'), dict) else None
    m = main.get('model') if isinstance(main, dict) else None
    primary = m.get('primary') if isinstance(m, dict) else m
    if primary != HAIKU:
        return False
    own = ((main.get('models') or {}).get(HAIKU) or {}).get('params') or {} if isinstance(main.get('models'), dict) else {}
    shared = (((agents.get('defaults') or {}).get('models') or {}).get(HAIKU) or {}).get('params') or {}
    return own.get('thinking', shared.get('thinking')) == EFFORT


def notes(c):
    mp = (((c.get('agents') or {}).get('entries') or {}).get('main') or {}).get('params')
    if isinstance(mp, dict) and 'thinking' in mp:
        return ['note: agents.entries.main.params.thinking is %s (left as it is; /effort in Telegram shows what the chat uses)' % json.dumps(mp['thinking'])]
    return []


def self_test():
    box = {'agents': {'defaults': {'models': {'anthropic/claude-sonnet-5-5': {'alias': 'sonnet', 'params': {'cacheRetention': 'short'}},
                                              TERRA: {'alias': 'terra', 'params': {'responsesServerCompaction': False, 'responsesCompactEndpoint': False, 'cacheRetention': 'long'}}}},
                      'entries': {'main': {'model': {'primary': TERRA, 'fallbacks': ['anthropic/claude-sonnet-5-5', LAST_RESORT]},
                                           'modelPolicy': {'allow': [TERRA, HAIKU]}},
                                  'phone': {'model': 'anthropic/claude-sonnet-5-5'}}},
           'session': {'reset': {'mode': 'daily', 'atHour': 4}}}
    before = json.loads(json.dumps(box))
    assert not is_set(box)
    c, ch = apply(json.loads(json.dumps(box)))
    main = c['agents']['entries']['main']
    assert main['model'] == {'primary': HAIKU, 'fallbacks': [TERRA, LAST_RESORT]}, main['model']
    assert main['modelPolicy'] == before['agents']['entries']['main']['modelPolicy'], 'allow list untouched'
    h = c['agents']['defaults']['models'][HAIKU]
    assert h == {'alias': 'haiku', 'params': HAIKU_PARAMS}, h
    assert c['agents']['defaults']['models'][TERRA] == before['agents']['defaults']['models'][TERRA], 'Terra kept as it was'
    assert c['agents']['entries']['phone'] == before['agents']['entries']['phone'] and c['session'] == before['session']
    assert is_set(c) and len(ch) == 1 + 1 + len(HAIKU_PARAMS), ch
    assert apply(json.loads(json.dumps(c)))[1] == [], 'idempotent'
    # Haiku already listed with other values; the main agent's own list has a thinking value; no Terra entry; no Gemini fallback
    odd = {'agents': {'defaults': {'models': {HAIKU: {'alias': 'h', 'params': {'thinking': 'low', 'cacheRetention': 'long', 'foo': 1}}}},
                      'entries': {'main': {'model': 'anthropic/claude-sonnet-5-5', 'models': {HAIKU: {'params': {'thinking': 'high'}}},
                                           'params': {'thinking': 'low'}}}}}
    c2, ch2 = apply(odd)
    assert c2['agents']['entries']['main']['model'] == {'primary': HAIKU, 'fallbacks': [TERRA]}
    assert c2['agents']['defaults']['models'][HAIKU] == {'alias': 'h', 'params': {**HAIKU_PARAMS, 'foo': 1}}
    assert c2['agents']['entries']['main']['models'][HAIKU]['params']['thinking'] == EFFORT
    assert c2['agents']['entries']['main']['params'] == {'thinking': 'low'}, 'the agent params are reported, not changed'
    assert notes(c2) and TERRA in c2['agents']['defaults']['models'] and is_set(c2)
    # a box with nothing at all
    c3, _ = apply({})
    assert is_set(c3) and c3['agents']['entries']['main']['model']['fallbacks'] == [TERRA]
    print('chat-default self-test OK')


def main(argv):
    if '--self-test' in argv:
        return self_test()
    args = [a for a in argv if not a.startswith('--')]
    if len(args) != 1:
        sys.exit(__doc__)
    path = args[0]
    with open(path) as f:
        text = f.read()
    if '--check' in argv:
        sys.exit(0 if is_set(json.loads(text)) else 1)
    dry = '--dry-run' in argv
    config, changes = apply(json.loads(text))
    for line in (changes or ['no changes: the chat already runs on Claude Haiku 5.5 at medium effort']) + notes(config):
        print(('would change: ' if dry and changes and not line.startswith('note:') else '') + line)
    if changes and not dry:
        out = json.dumps(config, indent=2, ensure_ascii=False) + '\n'
        json.loads(out)
        with open(path, 'w') as f:      # in place: the gateway's file owner and mode stay as they are
            f.write(out)
        print('written: %s (%d change%s)' % (path, len(changes), '' if len(changes) == 1 else 's'))


if __name__ == '__main__':
    main(sys.argv[1:])
