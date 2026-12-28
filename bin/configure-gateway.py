#!/usr/bin/env python3
"""Configure the OpenClaw gateway for PROCURATOR on a fresh box (run by bin/install.sh; idempotent; safe to re-run).

Mirrors the settings a long-running PROCURATOR box has accumulated, minus anything personal: the gateway basics, the main
agent's defaults (model, timeouts, prompt-cache friendly pruning and compaction, no heartbeat), the PROCURATOR plugins loaded
from this checkout with their hooks allowed, every tool those plugins declare allow-listed (experimental modules excepted),
DuckDuckGo web search, a daily fresh conversation at 4 AM, environment-variable secrets, and the bundled skills PROCURATOR does
not use switched off. Telegram and the owner are configured later by setup (integrations/web/setup_core.telegram_batch).

The settings go through OpenClaw's own `config set --batch-file` in a one-off container, so its schema validation applies. If the
batch is refused, each setting is retried alone and the ones the installed OpenClaw does not accept are listed (not fatal unless
the plugin load itself fails).

    sudo python3 bin/configure-gateway.py [--timezone America/New_York] [--with-voice] [--dry-run]
"""
import argparse
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGINS = ['web-plugin', 'mail-plugin']                  # voice-plugin joins with --with-voice (after Twilio is connected)
EXPERIMENTAL_PREFIXES = ('social_', 'home_')            # modules shipped off by default (docs/modules.md)
SKILLS_OFF = ['1password', 'blogwatcher', 'blucli', 'camsnap', 'coding-agent', 'eightctl', 'gemini', 'gh-issues', 'gifgrep', 'github', 'gog',
              'goplaces', 'himalaya', 'mcporter', 'model-usage', 'nano-pdf', 'obsidian', 'openai-whisper', 'openai-whisper-api', 'openhue', 'oracle',
              'ordercli', 'sag', 'sherpa-onnx-tts', 'songsee', 'sonoscli', 'spotify-player', 'summarize', 'tmux', 'trello', 'xurl']
CONTAINER_STATE = '/home/node/.openclaw'
GOOGLE_SERVERS = {'google': 'bin/google-mcp.cjs', 'google_output': 'integrations/google-output/index.cjs'}


def plugin_manifest(name):
    return json.loads((ROOT / 'integrations' / name / 'openclaw.plugin.json').read_text())


# The gateway's model list is also its allowlist: a session can only switch to a model listed here. Sonnet is the main model;
# 0.56.3: Opus is listed too, so a high-stakes background task's verifier can run on it (owner decision, Dec 6). Models already
# on the list (the owner's /ai choices) are kept.
MODELS = {
    'anthropic/claude-sonnet-5-6': {'alias': 'sonnet', 'params': {'cacheRetention': 'short', 'anthropicServerCompaction': True, 'anthropicCompactThreshold': 80000, 'thinking': 'medium'}},
    'anthropic/claude-opus-5-6': {'alias': 'opus', 'params': {'cacheRetention': 'short', 'anthropicServerCompaction': True, 'anthropicCompactThreshold': 60000, 'thinking': 'medium'}},
    'anthropic/claude-sonnet-5-5': {'params': {'cacheRetention': 'short', 'anthropicServerCompaction': True, 'anthropicCompactThreshold': 80000}},      # 0.59.17: behind 5.6
    'anthropic/claude-opus-5-5': {'params': {'cacheRetention': 'short', 'anthropicServerCompaction': True, 'anthropicCompactThreshold': 60000}},
}


def agent_models(current=None):
    out = {k: v for k, v in (current or {}).items() if isinstance(k, str) and isinstance(v, dict)}
    for ref, entry in MODELS.items():
        out.setdefault(ref, json.loads(json.dumps(entry)))
    return out


def latest():
    spec = importlib.util.spec_from_file_location('latest_models', ROOT / 'bin' / 'latest-models-config-update.py')
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def model_moves(existing, moves):
    """0.59.17: the settings that name an older model than this version's, moved to the newest one, as items of the batch (each server once:
    bin/latest-models-config-update.py keeps the list of moves made in state/model-moves.json)."""
    if not existing or not moves:
        return []
    new, changes = latest().apply(json.loads(json.dumps(existing)), moves)
    if not changes:
        return []
    out = []
    for path in ('agents.entries.main.model', 'agents.defaults.modelPolicy.allow', 'agents.entries.main.modelPolicy.allow', 'models.providers.openai.models',
                 'plugins.entries.voice-call.config.reports.summaryModel', 'plugins.entries.voice-call.subagent.allowedModels'):
        a, b = existing, new
        for k in path.split('.'):
            a = a.get(k) if isinstance(a, dict) else None; b = b.get(k) if isinstance(b, dict) else None
        if b is not None and a != b:
            out.append({'path': path, 'value': b})
    return out


def memory_mb():
    try:
        return int(next(l.split()[1] for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemTotal:'))) // 1024
    except (OSError, StopIteration, ValueError):
        return 0


def max_concurrent(mem_mb=None, existing=None):
    """0.59.0: how many model turns the gateway runs at once, sized to the server (it was 2 on every server, so a tester's two or
    three agents queued behind each other): 2 under 5.5 GB, 4 under 7.5 GB, 8 from there (a "6 GB" or "8 GB" server reports a
    little less than its name). 0.59.10: 8, it was 6: six work sessions at once, one turn for the chat and one for calls and
    browser-task steps (measured Dec 26 on the gateway alone: about 60 MB more for each session that works).
    PROCURATOR_MAX_CONCURRENT sets it outright; a higher number already in the config is kept."""
    forced = os.environ.get('PROCURATOR_MAX_CONCURRENT', '').strip()
    if forced.isdigit() and 1 <= int(forced) <= 16:
        return int(forced)
    mem = memory_mb() if mem_mb is None else mem_mb
    sized = 2 if mem < 5500 else 4 if mem < 7500 else 8
    try:
        had = int((((existing or {}).get('agents') or {}).get('defaults') or {}).get('maxConcurrent') or 0)
    except (TypeError, ValueError):
        had = 0
    return max(sized, had) if had <= 16 else sized


def voice_on(existing):
    """0.59.1: are phone calls on in this config (integrations/web/voice_setup.py turned them on, or they were set up by hand)?
    Running the installer again used to write the plugin list without the voice plugin, which switched calls off in silence."""
    e = ((existing or {}).get('plugins') or {}).get('entries') or {}
    vc, pv = e.get('voice-call') or {}, e.get('procurator-voice')
    return bool(isinstance(pv, dict) and pv.get('enabled', True) and vc.get('enabled', True) and (vc.get('config') or {}).get('fromNumber'))


def batch(timezone, with_voice=False, existing=None, ddg=True, moves=None):
    with_voice = with_voice or voice_on(existing)
    plugins = PLUGINS + (['voice-plugin'] if with_voice else [])
    container_root = os.environ.get('PROCURATOR_CONTAINER_ROOT', str(ROOT))   # compose mounts the plugins at the same path
    paths = [container_root + '/integrations/' + p for p in plugins]
    tools, entries = set(), {}
    for p in plugins:
        m = plugin_manifest(p)
        tools |= set((m.get('contracts') or {}).get('tools') or [])
        e = {'enabled': True}
        if p in ('web-plugin', 'voice-plugin'):
            e['hooks'] = {'allowConversationAccess': True, 'allowPromptInjection': True}
        entries[m['id']] = e
    tools = {t for t in tools if not t.startswith(EXPERIMENTAL_PREFIXES)} | {'web_search', 'web_fetch'}
    prev = set(((existing or {}).get('tools') or {}).get('alsoAllow') or [])
    also = sorted(tools | prev)                                   # keep what the owner (or an earlier release) added
    out = []
    for item in json.loads((ROOT / 'config.bootstrap.json').read_text()):
        if item['path'] != 'agents.defaults.timeoutSeconds':
            out.append(item)
    out += [
        {'path': 'agents.defaults.maxConcurrent', 'value': max_concurrent(existing=existing)},
        {'path': 'agents.defaults.timeoutSeconds', 'value': 1800},
        {'path': 'agents.defaults.heartbeat', 'value': {'agentId': 'main', 'every': '0m'}},
        {'path': 'agents.defaults.systemAgent', 'value': {'agentId': 'main'}},
        {'path': 'agents.defaults.userTimezone', 'value': timezone},
        {'path': 'agents.defaults.models', 'value': agent_models(latest().apply(json.loads(json.dumps(existing)))[0]['agents']['defaults']['models'] if existing else None)},
        {'path': 'agents.defaults.contextPruning', 'value': {'mode': 'cache-ttl', 'ttl': '5m', 'tools': {'allow': ['web_browser_snapshot', 'web_fetch', 'web_search', 'google_search']},
            'hardClear': {'enabled': True, 'placeholder': '[Older read-only page result pruned. Inspect a fresh source; saved approvals and task receipts remain authoritative.]'}}},
        {'path': 'agents.defaults.compaction', 'value': {'mode': 'safeguard', 'identifierPolicy': 'strict', 'recentTurnsPreserve': 6, 'midTurnPrecheck': {'enabled': True},
            'keepRecentTokens': 12000}},      # 0.59.15: web-plugin/readon.mjs asks for the shortening; never maxActiveTranscriptBytes (see there)
        {'path': 'plugins.load.paths', 'value': paths},
    ]
    for pid, e in entries.items():
        out.append({'path': 'plugins.entries.' + pid, 'value': e})
    out += model_moves(existing, moves)
    out += [
        {'path': 'plugins.entries.anthropic', 'value': {'enabled': True, 'config': {'sessionCatalog': {'enabled': False}}}},
        {'path': 'tools.profile', 'value': 'messaging'},
        {'path': 'tools.alsoAllow', 'value': also},
        {'path': 'tools.deny', 'value': ['voice_call', 'web_search']},   # 0.57.3: PROCURATOR's search_web replaces web_search (research guard)
        {'path': 'tools.loopDetection', 'value': {'enabled': True}},
        {'path': 'tools.web', 'value': {**({'search': {'enabled': True, 'provider': 'duckduckgo', 'maxResults': 5, 'timeoutSeconds': 20}} if ddg else {}),
                                        'fetch': {'enabled': True, 'maxChars': 12000, 'maxCharsCap': 20000, 'maxResponseBytes': 750000}}},
        {'path': 'session.reset', 'value': {'mode': 'daily', 'atHour': 4}},
        {'path': 'secrets.providers.default', 'value': {'source': 'env'}},
    ]
    if ddg:
        out.append({'path': 'plugins.entries.duckduckgo', 'value': {'enabled': True}})
    # 0.59.1: Google Drive search and Google Docs, with the owner's sign-in (bin/google-mcp.cjs, integrations/google-output). Servers that
    # already name them keep their own entries.
    named = json.dumps((((existing or {}).get('mcp') or {}).get('servers')) or {})
    for sid, script in GOOGLE_SERVERS.items():
        if script.rsplit('/', 1)[1] not in named and script.split('/')[1] not in named:
            out.append({'path': 'mcp.servers.' + sid, 'value': {'command': 'node', 'args': [container_root + '/' + script]}})
    for s in SKILLS_OFF:
        out.append({'path': 'skills.entries.' + s, 'value': {'enabled': False}})
    return out


ONE_OFF = ['docker', 'compose', 'run', '--rm', '--no-deps', '--entrypoint', 'node', 'openclaw-gateway']


def live_runner(run):
    """A running gateway holds the config lock, and a one-off container cannot take it (different PID namespace:
    "GatewayLockNamespaceError"). When the gateway is up (re-running the installer), run the same CLI commands inside it."""
    ps = run(['docker', 'compose', 'ps', '--status', 'running', '-q', 'openclaw-gateway'])
    if getattr(ps, 'returncode', 1) != 0 or not str(getattr(ps, 'stdout', '') or '').strip():
        return run

    def inside(cmd):
        if cmd[:len(ONE_OFF)] == ONE_OFF:
            cmd = ['docker', 'compose', 'exec', '-T', 'openclaw-gateway', 'node'] + cmd[len(ONE_OFF):]
        return run(cmd)
    return inside


def ensure_config(run, state_dir):
    """A brand-new box has no openclaw.json, and `config set` needs one. Create it the way OpenClaw documents for scripts
    (non-interactive local onboarding, no channels/skills/daemon/UI, gateway token from the environment). If this OpenClaw does not
    accept those flags, seed a minimal file instead; the batch below fills in the rest. Returns how it was created, or None."""
    cfg = state_dir / 'openclaw.json'
    if cfg.exists():
        return None
    onboard = ['docker', 'compose', 'run', '--rm', '--no-deps', '--entrypoint', 'node', 'openclaw-gateway', 'dist/index.js', 'onboard',
               '--non-interactive', '--accept-risk', '--mode', 'local', '--flow', 'quickstart', '--auth-choice', 'skip', '--skip-channels',
               '--skip-skills', '--skip-daemon', '--skip-ui', '--gateway-auth', 'token', '--gateway-token-ref-env', 'OPENCLAW_GATEWAY_TOKEN']
    if run(onboard).returncode == 0 and cfg.exists():
        return 'onboard'
    cfg.write_text(json.dumps({'gateway': {'mode': 'local'}}, indent=2) + '\n')
    os.chmod(cfg, 0o600)
    try:
        os.chown(cfg, 1000, 1000)
    except (PermissionError, OSError):
        pass
    return 'seeded'


def ensure_duckduckgo(run, state_dir):
    """Web search without an API key: OpenClaw's official DuckDuckGo plugin (installed once, kept in the state directory)."""
    ext = state_dir / 'extensions'
    if ext.exists() and any('duckduckgo' in p.name for p in ext.iterdir()):
        return True
    cmd = ['docker', 'compose', 'run', '--rm', '--no-deps', '--entrypoint', 'node', 'openclaw-gateway', 'dist/index.js', 'plugins', 'install',
           '@openclaw/duckduckgo-plugin']
    return run(cmd).returncode == 0


def apply(items, run, state_dir):
    """Write the batch where the container sees it and apply it. Returns the paths the installed OpenClaw refused."""
    state_dir.mkdir(parents=True, exist_ok=True)
    f = state_dir / 'procurator-config.json'
    cmd = ['docker', 'compose', 'run', '--rm', '--no-deps', '--entrypoint', 'node', 'openclaw-gateway', 'dist/index.js', 'config', 'set',
           '--batch-file', CONTAINER_STATE + '/procurator-config.json']

    def write(xs):
        f.write_text(json.dumps(xs))
        os.chmod(f, 0o600)
        try:
            os.chown(f, 1000, 1000)
        except (PermissionError, OSError):
            pass

    write(items)
    refused = []
    first = run(cmd)
    if first.returncode != 0:
        # Show why (the CLI's own message, last lines only; it never contains a secret: the batch holds none).
        msg = ((getattr(first, 'stdout', '') or '') + (getattr(first, 'stderr', '') or '')).strip().splitlines()[-12:]
        if msg:
            print('OpenClaw refused the batch:\n  ' + '\n  '.join(msg))
        for it in items:
            write([it])
            if run(cmd).returncode != 0:
                refused.append(it['path'])
    try:
        f.unlink()
    except OSError:
        pass
    return refused


def runner(cmd):
    """0.57.0: every command reads nothing. Without this, `docker compose run` inherited the installer's standard input; when the
    installer was piped in (curl | sudo bash) it read the rest of the script, and the install stopped without a word after
    "Gateway configured" (the first member install, Dec 3)."""
    return subprocess.run(cmd, cwd=str(ROOT), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--timezone', default=os.environ.get('TZ') or 'America/New_York')
    ap.add_argument('--with-voice', action='store_true')
    ap.add_argument('--dry-run', action='store_true', help='print the settings and change nothing')
    a = ap.parse_args(argv)
    state = ROOT / 'state'
    existing = None
    try:
        existing = json.loads((state / 'openclaw.json').read_text())
    except (OSError, ValueError):
        pass
    if a.dry_run:
        print(json.dumps(batch(a.timezone, a.with_voice, existing), indent=1))
        return 0
    if os.geteuid() != 0:
        raise SystemExit('Run as root: sudo python3 bin/configure-gateway.py')
    run = live_runner(runner)
    how = ensure_config(run, state)
    if how:
        print('Created the gateway config file (%s).' % how)
    ddg = ensure_duckduckgo(run, state)
    if not ddg:
        print('Web search plugin (DuckDuckGo) could not be installed now; web pages can still be read. Re-run this script later to add it.')
    lm = latest(); todo, done = lm.pending(str(state))
    items = batch(a.timezone, a.with_voice, existing, ddg=ddg, moves=todo)
    refused = apply(items, run, state)
    if todo and not any(p.startswith('agents.') for p in refused):
        lm.mark(str(state), done, state / 'openclaw.json' if (state / 'openclaw.json').exists() else None)
    fatal = [p for p in refused if p.startswith('plugins.')]
    print('Gateway configured: %d settings, %d tools allowed%s.' % (len(items) - len(refused), len(next(i for i in items if i['path'] == 'tools.alsoAllow')['value']),
          (', not accepted by this OpenClaw: ' + ', '.join(refused)) if refused else ''))
    if fatal:
        raise SystemExit('The PROCURATOR plugins could not be registered with the gateway (%s). See: docker compose logs --tail 50' % ', '.join(fatal))
    return 0


if __name__ == '__main__':
    sys.exit(main())
