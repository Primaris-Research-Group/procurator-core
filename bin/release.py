#!/usr/bin/env python3
"""Release checks (CI and local).

  python3 bin/release.py check      versions in the plugin manifests agree with RELEASE.json, and RELEASE.json is what
                                    the tree itself states (0.57.0: it can no longer go stale unnoticed)
  python3 bin/release.py write [YYYY-MM-DD]
                                    write RELEASE.json from the tree: versions from the plugin manifests and the worker
                                    and driver constants; channel, image note and add-on note are kept; the release date
                                    is the one given, else kept while the version is unchanged, else today
  python3 bin/release.py literals   no personal literal patterns in the tree (public IPs outside the documentation
                                    ranges, consumer mailbox addresses outside example domains, home-folder paths,
                                    9-11 digit chat ids in runtime code)
"""
import datetime
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {'.git', 'node_modules', '__pycache__', 'vendor', 'dist', 'fixtures'}
TEXT_EXT = {'.py', '.mjs', '.cjs', '.js', '.json', '.sh', '.in', '.md', '.yaml', '.yml', '.html', '.css', '.txt', '.service', '.timer', '.conf', '.toml'}
SVG_PATH = re.compile(r'\bd="|<path|<svg')   # SVG path data looks like dotted numbers; skip those lines for the IP rule

IPV4 = re.compile(r'\b(?!(?:127|10|0|255|100|169\.254|172\.(?:1[6-9]|2\d|3[01])|192\.168|203\.0\.113|198\.51\.100|192\.0\.2|198\.1[89]|93\.184\.21[56])\.)(?:\d{1,3}\.){3}\d{1,3}\b')
# a real-looking mailbox at a consumer provider: six or more characters before the @, not a placeholder word
MAILBOX = re.compile(r'(?<![<\w-])(?!(?:user|owner|other|you|alice|bob|test|someone|example|sample|yourname)\b)[A-Za-z0-9._%+-]{6,}@(?:gmail|icloud|me|outlook|hotmail|yahoo|proton|protonmail)\.(?:com|me)\b')
HOME = re.compile(r'/Users/[A-Za-z]|C:\\\\Users\\\\[A-Za-z]|/home/(?!node\b|relayadmin\b|mailrelay\b)[a-z][a-z0-9_-]+')
CHAT_ID = re.compile(r"OWNER\s*=\s*['\"]\d{9,11}['\"]")


def files():
    for p in ROOT.rglob('*'):
        if not p.is_file() or set(p.relative_to(ROOT).parts[:-1]) & SKIP_DIRS or p.suffix not in TEXT_EXT:
            continue
        yield p


def _const(path, pattern):
    """A version constant read from a source file, or None when the file or the line is absent."""
    p = ROOT / path
    m = re.search(pattern, p.read_text(encoding='utf-8'), re.M) if p.exists() else None
    return m.group(1) if m else None


def expected(old=None):
    """RELEASE.json as the tree states it. Versions are read, never typed: the product version is the web plugin's; each
    broker ships with its plugin; the browser worker and driver carry their own constants. What a person decides (the
    channel, the image note, the add-on note, the date) comes from the existing file."""
    old = old or {}
    ver = lambda plugin: json.loads((ROOT / 'integrations' / plugin / 'package.json').read_text()).get('version')
    web, mail, voice = ver('web-plugin'), ver('mail-plugin'), ver('voice-plugin')
    components = {'web-plugin': web, 'mail-plugin': mail, 'voice-plugin': voice, 'web-broker': web, 'mail-broker': mail}
    worker = _const('integrations/browser-worker/browser_worker.py', r"^VERSION\s*=\s*'([0-9][0-9.]*)'")
    driver = _const('integrations/web-plugin/runner.cjs', r"^const DRIVER_VERSION\s*=\s*'([0-9][0-9.]*)'")
    if worker:
        components['browser-worker'] = worker
    if driver:
        components['browser-driver'] = driver
    return {'product': old.get('product', 'PROCURATOR'), 'version': web, 'channel': old.get('channel', 'private-preview'),
            'openclaw_image': old.get('openclaw_image', 'pinned in .env (OPENCLAW_IMAGE) from compose.upstream.yaml'),
            'api_version': old.get('api_version', 1), 'manifest_version': old.get('manifest_version', 2),
            'components': components, 'released': old.get('released', ''), 'addons': old.get('addons', {}),
            'layer_api': _layer_api()}


def _layer_api():
    """The layer interface this core offers add-ons (integrations/web/addons.py LAYER_API, Dec 3); None before it existed."""
    v = _const('integrations/web/addons.py', r'^LAYER_API\s*=\s*(\d+)')
    return int(v) if v else None


def write(date=None):
    path = ROOT / 'RELEASE.json'
    old = json.loads(path.read_text()) if path.exists() else {}
    new = expected(old)
    if date:
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date):
            print('The date must be YYYY-MM-DD.')
            return 2
        new['released'] = date
    elif new['version'] != old.get('version') or not new['released']:
        new['released'] = datetime.date.today().isoformat()
    path.write_text(json.dumps(new, indent=2) + '\n')
    print('RELEASE.json: %s %s (%s)' % (new['product'], new['version'], new['released']))
    return 0


def check():
    rel = json.loads((ROOT / 'RELEASE.json').read_text())
    bad = []
    want = expected(rel)
    for key in want:
        if key != 'released' and rel.get(key) != want[key]:
            bad.append('RELEASE.json %s is %s; the tree says %s. Run: python3 bin/release.py write'
                       % (key, json.dumps(rel.get(key)), json.dumps(want[key])))
    for plugin, key in (('web-plugin', 'web-plugin'), ('mail-plugin', 'mail-plugin'), ('voice-plugin', 'voice-plugin')):
        for f in ('package.json', 'openclaw.plugin.json'):
            p = ROOT / 'integrations' / plugin / f
            if not p.exists():
                continue
            v = json.loads(p.read_text()).get('version')
            if v != (rel.get('components') or {}).get(key):
                bad.append('%s/%s says %s, RELEASE.json says %s' % (plugin, f, v, (rel.get('components') or {}).get(key)))
    if (rel.get('components') or {}).get('web-plugin') != rel.get('version'):
        bad.append('web-plugin version is the product version; RELEASE.json disagrees with itself')
    for b in bad:
        print('VERSION: ' + b)
    return 1 if bad else 0


def literals():
    hits = []
    for p in files():
        rel = p.relative_to(ROOT).as_posix()
        try:
            text = p.read_text(encoding='utf-8')
        except UnicodeDecodeError:
            continue
        is_test = p.name.startswith('test_') or '.test.' in p.name or rel.startswith('tests/')
        for i, line in enumerate(text.splitlines(), 1):
            for name, rx in (('ip', IPV4), ('mailbox', MAILBOX), ('home-path', HOME), ('chat-id', CHAT_ID)):
                if is_test and name in ('chat-id', 'home-path'):
                    continue
                if name == 'ip' and SVG_PATH.search(line):
                    continue
                m = rx.search(line)
                if m and not ('example' in m.group(0)):
                    hits.append('%s:%d [%s] %s' % (rel, i, name, m.group(0)[:40]))
    for h in hits[:200]:
        print('LITERAL: ' + h)
    return 1 if hits else 0


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'check'
    if cmd == 'write':
        sys.exit(write(sys.argv[2] if len(sys.argv) > 2 else None))
    sys.exit({'check': check, 'literals': literals}.get(cmd, check)())
