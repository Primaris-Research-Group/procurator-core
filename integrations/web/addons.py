"""Add-ons on this box (0.46.1): how PROCURATOR-X, and later others, plug into PROCURATOR without core importing them.

An add-on is a JSON manifest in integrations/web/addons/<id>.json plus the files it lists. Core reads the manifests that are
present and nothing else: a box without the PROCURATOR-X files has no x.json, so no X code is imported, routed, shown or
advertised there. Core never names an add-on module; everything below comes from the manifests.

Extension points (the only ways in):
  broker.actions       {action: "module:function"}   owner-socket broker actions handled by the add-on; called as
                                                     function(action, args, privileged), the privilege flag passed through
  dashboard.mixin      "module:Class"                 mixed into dashboard.Dashboard ahead of the core views
  dashboard.init       method name                    called once, after the core views (sessions, passkeys, vault) exist
  dashboard.api        method name                    (method, parts, body, sid) -> dict, or None when not its route
  dashboard.pages      method name                    (rest, query, sid) -> (body_html, tab), or None
  dashboard.attention  method name                    () -> '<li>…</li>' items for the Overview's "Needs your attention"
  dashboard.attention_items method name               () -> [{id, kind, title, detail, since, href|command, blocking}] (0.56.0):
                                                     the structured inbox, also served as GET /api/v1/attention
  dashboard.conversation method name                  (v0.4.0, MA-05) (thread, sid) -> HTML shown above one of the add-on's
                                                     conversations on the dashboard (a run's repository, last report, builder),
                                                     or None; thread is {id, role, job_key, project, title, lifecycle}
  dashboard.js         "module:NAME"                  script appended to every dashboard page, after the core passkey script
  dashboard.tabs       [{slug, label, group, after}]  sections added to the menu ("after": the slug it follows)
  dashboard.next       [regex]                        dashboard paths a sign-in may return to
  plugin.modules       ["file.mjs"]                   each exports `addon` = {id, register(api, ctx), capabilityLines(),
                                                     boundaryLines(), manualSections()}; imported by web-plugin/addons.mjs
  connectors           ["file.json"]                  connector manifests the add-on ships in connectors/
  files                ["integrations/..."]           every file the add-on owns, relative to the repository root
  requires             {"core": ">=0.56.1 <0.58.0",   (Dec 3, the layer seam) the PROCURATOR releases the add-on works with, and the
                        "layer_api": 1}               layer interface it was written for (LAYER_API below). The old form, one release
                                                      number such as "0.46.1", still means exactly that release.
  capabilities         {"requires": ["name.vN"],      (v0.4.0, MA-00; optional) the Core capabilities the add-on needs, by versioned
                        "provides": ["name.vN"]}      name (features.CAPABILITIES lists this Core's). A missing one refuses the add-on
                                                      before anything is copied. Cores before this ignore the key, so an add-on that
                                                      needs a capability also narrows its release range to the Cores that have it.
  context_providers    {"x.run_context":                (v0.4.0, MA-01; needs context-providers.v1) contextual reads for conversations
                        "module:function"}            (conversations.py): function(scope, ref, env) -> JSON-able dict, called with the
                                                      session binding's scope (owner, thread, role, job, project), never the caller's;
                                                      env says where the server keeps state (gateway_state, state) and the time
  conversation_roles   {"run": {"tools": [...],       (v0.4.0, MA-01; needs conversations.v1) what the add-on's own conversation roles
                        "providers": [...]}, "x": ...}  (x, run) may use, by name. The Core thread is the owner's: an add-on cannot
                                                      grant to it.

LAYER_API is the version of the extension points above. It goes up only when one of them changes in a way an existing add-on
would notice; core then refuses an add-on written for another one, whatever its release range says. Core decides what fits:
`python3 addons.py accepts MANIFEST` (install-x.sh asks it before copying anything).

web-plugin/addons.mjs is generated from the manifests present (`python3 addons.py generate`); `check` fails when it is out
of date, when a listed file is missing, or when a manifest is malformed.

CLI:  python3 addons.py list | check | generate [--plugin-dir DIR] | accepts MANIFEST
"""
import importlib
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DIR = Path(os.environ.get('PROCURATOR_ADDONS_DIR') or HERE / 'addons')
PLUGIN_DIR = HERE.parent / 'web-plugin'

ID = re.compile(r'^[a-z][a-z0-9-]{0,30}$')
PYREF = re.compile(r'^[a-z_][a-z0-9_]*:[A-Za-z_][A-Za-z0-9_]*$')
METHOD = re.compile(r'^[a-z_][a-z0-9_]*$')
MJS = re.compile(r'^[a-z0-9][a-z0-9-]*\.mjs$')
CONNECTOR = re.compile(r'^[a-z0-9][a-z0-9-]*\.json$')
PATH = re.compile(r'^(?:integrations|bin|tests|docs)/[A-Za-z0-9._/-]+$')
SLUG = re.compile(r'^[a-z][a-z0-9-]{0,20}$')
HOOKS = ('init', 'api', 'pages', 'attention', 'attention_items', 'conversation')   # 0.56.0: attention_items -> [dict] (the structured inbox); MA-05: conversation
GENERATED = ('// GENERATED by integrations/web/addons.py from the add-on manifests present (0.46.1). Do not edit by hand:\n'
             '// run `python3 integrations/web/addons.py generate`. Core imports this file and nothing an add-on owns,\n'
             '// so a box without add-ons gets an empty list.\n')


LAYER_API = 1
CAPABILITY = re.compile(r'^[a-z][a-z0-9-]{0,40}\.v[1-9][0-9]{0,2}$')
PROVIDER = re.compile(r'^[a-z][a-z0-9_-]{0,30}\.[a-z][a-z0-9_]{0,40}$')      # the same names conversations.py accepts
TOOL = re.compile(r'^[a-z][a-z0-9_]{0,63}$')
ADDON_ROLES = ('x', 'run')        # conversation roles an add-on may grant to; never 'core'
VERSION = re.compile(r'^\d+\.\d+\.\d+$')
COMPARATOR = re.compile(r'^(>=|<=|>|<|==)?(\d+\.\d+\.\d+)$')


class AddonError(ValueError):
    pass


def _vt(v):
    return tuple(int(x) for x in str(v).split('.'))


def _range_ok(spec):
    parts = str(spec or '').split()
    return bool(parts) and all(COMPARATOR.match(p) for p in parts)


def satisfies(version, spec):
    """True when release `version` (X.Y.Z) meets every comparator in `spec`, e.g. ">=0.56.1 <0.58.0"; a bare X.Y.Z means ==."""
    if not VERSION.match(str(version or '')):
        return False
    v = _vt(version)
    for part in str(spec).split():
        op, want = COMPARATOR.match(part).groups()
        w = _vt(want)
        if not {'>=': v >= w, '<=': v <= w, '>': v > w, '<': v < w, '==': v == w, None: v == w}[op]:
            return False
    return True


def requirement_text(m):
    r = m.get('requires')
    if isinstance(r, dict):
        return 'PROCURATOR %s, layer interface %s' % (r.get('core'), r.get('layer_api'))
    return 'PROCURATOR %s' % r


def core_capabilities():
    """This Core's capabilities (features.CAPABILITIES), read from the file beside this one; none when it is absent."""
    try:
        sys.path.insert(0, str(HERE))
        import features
        return tuple(features.CAPABILITIES)
    except ImportError:
        return ()
    finally:
        if sys.path and sys.path[0] == str(HERE):
            sys.path.pop(0)


def requirement_problem(m, version, layer_api=None, capabilities=None):
    """None when this core (release `version`, layer interface `layer_api`, `capabilities`) takes the add-on, else the reason
    in words."""
    layer_api = LAYER_API if layer_api is None else layer_api
    r = m.get('requires')
    if isinstance(r, dict):
        if r.get('layer_api') != layer_api:
            return '%s: written for layer interface %s; this PROCURATOR has interface %s' % (m.get('id'), r.get('layer_api'), layer_api)
        if not satisfies(version, r.get('core')):
            return '%s: works with PROCURATOR %s; this box runs %s' % (m.get('id'), r.get('core'), version)
        have = core_capabilities() if capabilities is None else tuple(capabilities)
        missing = [c for c in (m.get('capabilities') or {}).get('requires') or [] if c not in have]
        if missing:
            return ('%s: needs PROCURATOR capability %s, which this box (PROCURATOR %s) does not have; upgrade PROCURATOR to a release '
                    'that has it' % (m.get('id'), ', '.join(missing), version))
        return None
    if r != version:
        return '%s: built for PROCURATOR %s, this box runs %s' % (m.get('id'), r, version)
    return None


def _validate(m, name):
    if not isinstance(m, dict):
        raise AddonError('%s: not a JSON object' % name)
    if not ID.match(str(m.get('id', ''))) or m['id'] + '.json' != name:
        raise AddonError('%s: id must match the file name and be lowercase letters, digits and dashes' % name)
    r = m.get('requires')
    if isinstance(r, dict):
        if set(r) != {'core', 'layer_api'} or not _range_ok(r.get('core')) or not isinstance(r.get('layer_api'), int) or isinstance(r.get('layer_api'), bool):
            raise AddonError('%s: requires is {"core": ">=X.Y.Z <X.Y.Z", "layer_api": N}' % name)
    elif not VERSION.match(str(r or '')):
        raise AddonError('%s: requires must be a release number such as 0.46.1, or {"core": range, "layer_api": N}' % name)
    broker = m.get('broker') or {}
    for action, ref in (broker.get('actions') or {}).items():
        if not METHOD.match(action) or not PYREF.match(str(ref)):
            raise AddonError('%s: broker action %r -> %r is not "module:function"' % (name, action, ref))
    dash = m.get('dashboard') or {}
    if dash.get('mixin') and not PYREF.match(str(dash['mixin'])):
        raise AddonError('%s: dashboard.mixin must be "module:Class"' % name)
    for hook in HOOKS:
        if dash.get(hook) and not METHOD.match(str(dash[hook])):
            raise AddonError('%s: dashboard.%s must be a method name' % (name, hook))
        if dash.get(hook) and not dash.get('mixin'):
            raise AddonError('%s: dashboard.%s needs a dashboard.mixin' % (name, hook))
    if dash.get('js') and not PYREF.match(str(dash['js'])):
        raise AddonError('%s: dashboard.js must be "module:NAME"' % name)
    for t in dash.get('tabs') or []:
        if not (isinstance(t, dict) and SLUG.match(str(t.get('slug', ''))) and str(t.get('label', '')).strip() and str(t.get('group', '')).strip()):
            raise AddonError('%s: each dashboard tab needs slug, label and group' % name)
    for rx in dash.get('next') or []:
        re.compile(rx)
        if not rx.startswith('/') or '|' in rx or '(' in rx:
            raise AddonError('%s: dashboard.next entries are plain path patterns starting with /' % name)
    for f in (m.get('plugin') or {}).get('modules') or []:
        if not MJS.match(str(f)):
            raise AddonError('%s: plugin module %r is not a file name like name.mjs' % (name, f))
    for f in m.get('connectors') or []:
        if not CONNECTOR.match(str(f)):
            raise AddonError('%s: connector %r is not a file name like name.json' % (name, f))
    for f in m.get('files') or []:
        if not PATH.match(str(f)) or '..' in f:
            raise AddonError('%s: file %r must be a repository path under integrations/, bin/, tests/ or docs/' % (name, f))
    if 'capabilities' in m:
        c = m['capabilities']
        if not isinstance(c, dict) or not set(c) <= {'requires', 'provides'} or not all(
                isinstance(c[k], list) and all(isinstance(x, str) and CAPABILITY.match(x) for x in c[k]) for k in c):
            raise AddonError('%s: capabilities is {"requires": ["name.vN", ...], "provides": [...]}' % name)
    if 'context_providers' in m:
        cp = m['context_providers']
        if not isinstance(cp, dict) or not all(isinstance(k, str) and PROVIDER.match(k) and PYREF.match(str(v)) for k, v in cp.items()):
            raise AddonError('%s: context_providers is {"name.read": "module:function", ...}' % name)
    if 'conversation_roles' in m:
        cr = m['conversation_roles']
        ok = isinstance(cr, dict) and set(cr) <= set(ADDON_ROLES) and all(
            isinstance(g, dict) and set(g) <= {'tools', 'providers'}
            and all(isinstance(t, str) and TOOL.match(t) for t in g.get('tools', []) if isinstance(g.get('tools', []), list))
            and isinstance(g.get('tools', []), list) and isinstance(g.get('providers', []), list)
            and all(isinstance(x, str) and PROVIDER.match(x) for x in g.get('providers', [])) for g in cr.values())
        if not ok:
            raise AddonError('%s: conversation_roles is {"run"|"x": {"tools": [names], "providers": ["name.read"]}} (never "core")' % name)
    return m


def load(directory=None):
    """The manifests present, validated, in id order. A malformed manifest stops the load: half an add-on is worse than none."""
    d = Path(directory) if directory else DIR
    out = []
    for p in sorted(d.glob('*.json')) if d.is_dir() else []:
        try:
            m = json.loads(p.read_text())
        except ValueError as e:
            raise AddonError('%s: %s' % (p.name, e))
        out.append(_validate(m, p.name))
    return out


INSTALLED = load()


def has(addon_id):
    return any(m['id'] == addon_id for m in INSTALLED)


def _ref(ref):
    mod, attr = ref.split(':')
    return getattr(importlib.import_module(mod), attr)


def broker_action(action):
    """The add-on function for an owner-socket broker action, or None when no installed add-on owns it."""
    for m in INSTALLED:
        ref = ((m.get('broker') or {}).get('actions') or {}).get(action)
        if ref:
            return _ref(ref)
    return None


def context_provider(name):
    """v0.4.0 MA-01: the add-on function that answers contextual reads by this name, or None (no add-on provides it)."""
    for m in INSTALLED:
        ref = (m.get('context_providers') or {}).get(name)
        if ref:
            try:
                return _ref(ref)
            except Exception:
                return None
    return None


def conversation_grants(role):
    """What installed add-ons let a conversation of this role use: {"tools": [...], "providers": [...]}. Nothing for 'core'."""
    tools, provs = set(), set()
    if role in ADDON_ROLES:
        for m in INSTALLED:
            g = (m.get('conversation_roles') or {}).get(role) or {}
            tools |= set(g.get('tools') or [])
            provs |= set(g.get('providers') or [])
    return {'tools': sorted(tools), 'providers': sorted(provs)}


def conversation_roles_offered():
    """v0.4.0 MA-05: the conversation roles an installed add-on brings (x, run), so the dashboard offers only those."""
    return sorted({r for m in INSTALLED for r in (m.get('conversation_roles') or {}) if r in ADDON_ROLES})


def dashboard_mixins():
    return tuple(_ref(m['dashboard']['mixin']) for m in INSTALLED if (m.get('dashboard') or {}).get('mixin'))


def dashboard_hooks(kind):
    """Method names of one hook kind (init, api, pages, attention), in add-on order."""
    if kind not in HOOKS:
        raise ValueError(kind)
    return [m['dashboard'][kind] for m in INSTALLED if (m.get('dashboard') or {}).get(kind)]


def dashboard_js():
    return ''.join(_ref(m['dashboard']['js']) for m in INSTALLED if (m.get('dashboard') or {}).get('js'))


def with_tabs(groups, tabs):
    """Core's menu groups and tab list with every add-on tab placed after the slug it names (else at the end)."""
    groups = [(g, list(slugs)) for g, slugs in groups]
    tabs = list(tabs)
    for m in INSTALLED:
        for t in (m.get('dashboard') or {}).get('tabs') or []:
            slugs = [s for s, _ in tabs]
            at = slugs.index(t['after']) + 1 if t.get('after') in slugs else len(tabs)
            tabs.insert(at, (t['slug'], t['label']))
            for g, members in groups:
                if g == t['group']:
                    members.append(t['slug'])
                    break
            else:
                groups.append((t['group'], [t['slug']]))
    return [(g, tuple(s)) for g, s in groups], tabs


def next_paths():
    """'|pattern|pattern' for the dashboard's NEXT_OK regex ('' when no add-on adds any)."""
    return ''.join('|' + rx for m in INSTALLED for rx in (m.get('dashboard') or {}).get('next') or [])


def plugin_registry(manifests=None):
    """The text of web-plugin/addons.mjs for these manifests."""
    manifests = INSTALLED if manifests is None else manifests
    mods = [f for m in manifests for f in (m.get('plugin') or {}).get('modules') or []]
    lines = [GENERATED]
    lines += ["import {addon as a%d} from './%s';" % (i, f) for i, f in enumerate(mods)]
    lines.append('export const ADDONS = Object.freeze([%s]);' % ', '.join('a%d' % i for i in range(len(mods))))
    return '\n'.join(lines) + '\n'


def addon_tools(manifests=None, connectors_dir=None):
    """Tool names the add-ons' connector manifests declare (they must be in web-plugin/openclaw.plugin.json contracts.tools,
    or the gateway refuses them)."""
    manifests = INSTALLED if manifests is None else manifests
    d = Path(connectors_dir) if connectors_dir else HERE / 'connectors'
    out = []
    for m in manifests:
        for c in m.get('connectors') or []:
            try:
                out += [t for t in json.loads((d / c).read_text()).get('tools') or {} if t not in out]
            except (OSError, ValueError):
                pass
    return out


def contracts_with_addons(plugin_dir=None, manifests=None):
    """(manifest dict, changed) with every add-on tool present in contracts.tools; core's own order is kept."""
    plugin_dir = Path(plugin_dir) if plugin_dir else PLUGIN_DIR
    man = json.loads((plugin_dir / 'openclaw.plugin.json').read_text())
    tools = man.setdefault('contracts', {}).setdefault('tools', [])
    missing = [t for t in addon_tools(manifests) if t not in tools]
    tools += missing
    return man, bool(missing)


CORE_PARTS = ('web', 'web-plugin')   # always checked when present: an add-on's files there must exist


def problems(manifests=None, root=None, plugin_dir=None):
    """What is wrong with the add-ons on disk: missing files, a stale addons.mjs, a release mismatch. [] when fine."""
    manifests = INSTALLED if manifests is None else manifests
    root = Path(root) if root else ROOT
    plugin_dir = Path(plugin_dir) if plugin_dir else PLUGIN_DIR
    out = []
    version = None
    try:
        version = json.loads((plugin_dir / 'package.json').read_text()).get('version')
    except (OSError, ValueError):
        out.append('web-plugin/package.json is missing or unreadable')
    for m in manifests:
        # 0.56.1: a part counts as held only when at least one of the add-on's own files in it is present. The server's test
        # copy now carries integrations/builder/build-relay.py (a core file, shipped for the relay), so the folder exists there
        # without any of the builder's add-on files, and the check reported all six as missing.
        held = set()
        for f in m.get('files') or []:
            parts = Path(f).parts
            if len(parts) > 2 and parts[0] == 'integrations' and (root / f).is_file():
                held.add(parts[1])
        for f in m.get('files') or []:
            # 0.47.0: a tree that holds only some parts (the server's test copy has integrations/web and web-plugin, not the
            # builder) checks the files of the parts it holds; a part that is absent altogether is not this tree's to check.
            parts = Path(f).parts
            if len(parts) > 2 and parts[0] == 'integrations' and (not (root / parts[0] / parts[1]).is_dir() or (parts[1] not in CORE_PARTS and parts[1] not in held)):
                continue
            if not (root / f).is_file():
                out.append('%s: listed file %s is missing' % (m['id'], f))
        for f in (m.get('plugin') or {}).get('modules') or []:
            if 'integrations/web-plugin/' + f not in (m.get('files') or []):
                out.append('%s: plugin module %s is not in its files list' % (m['id'], f))
        for f in m.get('connectors') or []:
            if 'integrations/web/connectors/' + f not in (m.get('files') or []):
                out.append('%s: connector %s is not in its files list' % (m['id'], f))
        why = requirement_problem(m, version) if version else None
        if why:
            out.append(why)
    try:
        declared = json.loads((plugin_dir / 'openclaw.plugin.json').read_text()).get('contracts', {}).get('tools') or []
        for t in addon_tools(manifests):
            if t not in declared:
                out.append('tool %s is not declared in web-plugin/openclaw.plugin.json: run python3 integrations/web/addons.py generate' % t)
    except (OSError, ValueError):
        out.append('web-plugin/openclaw.plugin.json is missing or unreadable')
    reg = plugin_dir / 'addons.mjs'
    want = plugin_registry(manifests)
    try:
        if reg.read_text() != want:
            out.append('web-plugin/addons.mjs is out of date: run python3 integrations/web/addons.py generate')
    except OSError:
        out.append('web-plugin/addons.mjs is missing: run python3 integrations/web/addons.py generate')
    return out


def main(argv):
    cmd = argv[1] if len(argv) > 1 else 'list'
    plugin_dir = Path(argv[argv.index('--plugin-dir') + 1]) if '--plugin-dir' in argv else PLUGIN_DIR
    if cmd == 'list':
        for m in INSTALLED:
            print('%s  %s  (for %s)' % (m['id'], m.get('title', ''), requirement_text(m)))
        if not INSTALLED:
            print('No add-ons installed.')
        return 0
    if cmd == 'accepts':
        # Dec 3: would this core take that add-on? Asked by an add-on's installer before it copies anything. Exit 0 and one
        # line when it fits; exit 1 and the reason when it does not.
        try:
            path = Path(argv[2])
            m = json.loads(path.read_text())
            _validate(m, path.name)
            version = json.loads((plugin_dir / 'package.json').read_text()).get('version')
        except (IndexError, OSError, ValueError) as e:
            print('cannot read the add-on manifest or this PROCURATOR\'s version: %s' % e)
            return 1
        why = requirement_problem(m, version)
        if why:
            print(why)
            return 1
        print('ok: %s fits PROCURATOR %s (layer interface %d)' % (m['id'], version, LAYER_API))
        return 0
    if cmd == 'generate':
        (plugin_dir / 'addons.mjs').write_text(plugin_registry())
        man, changed = contracts_with_addons(plugin_dir)
        if changed:
            (plugin_dir / 'openclaw.plugin.json').write_text(json.dumps(man, indent=1, ensure_ascii=False) + '\n')
            print('declared the add-on tools in %s' % (plugin_dir / 'openclaw.plugin.json'))
        print('wrote %s (%d add-on module%s)' % (plugin_dir / 'addons.mjs', sum(len((m.get('plugin') or {}).get('modules') or []) for m in INSTALLED),
                                               '' if sum(len((m.get('plugin') or {}).get('modules') or []) for m in INSTALLED) == 1 else 's'))
        return 0
    if cmd == 'check':
        p = problems(plugin_dir=plugin_dir)
        for line in p:
            print('PROBLEM: ' + line)
        print('add-ons OK' if not p else '%d problem(s)' % len(p))
        return 1 if p else 0
    print(__doc__.split('CLI:')[1].strip())
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
