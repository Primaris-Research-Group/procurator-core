"""Server-side switches for the multi-agent conversations work (v0.4.0 plan, MA-00). Every switch starts OFF.

    sudo procurator features                     list the switches, each with what it needs and whether it is on
    sudo procurator features on NAME             switch one on (refused while what it needs is off or not installed)
    sudo procurator features off NAME            switch one off (refused while another switch that needs it is on)

The switches only say whether a part may run; each part checks its own switch at the moment it acts, so turning one off takes
effect on the next request without a restart. A part that is not built yet cannot be switched on: its switch exists, its
capability does not (CAPABILITIES below grows as each assignment lands), and `on` says so.

The file is <state>/features.json (the broker's state folder, /var/lib/procurator-web), written whole and atomically. An
unreadable or hand-edited file means everything off, never on. Nothing here reads a model's output or a chat message: the only
way to change a switch is this command on the server's console, as root, or a future owner-only dashboard action.

Capabilities (`CAPABILITIES`) are what this Core implements, by versioned name. An add-on lists the ones it needs in its
manifest (`"capabilities": {"requires": ["conversations.v1"]}`), and addons.py refuses it, before any file is copied, when one is
missing; the message names the capability and says to upgrade PROCURATOR. Older Cores ignore the key and keep refusing by
release range, which is why an add-on that needs a capability also narrows its range to the releases that have it.
"""
import json
import os
import sys
import threading
from pathlib import Path

STATE = Path(os.environ.get('PROCURATOR_STATE') or '/var/lib/procurator-web')

# Implemented capabilities of this Core, by versioned name. MA-00 adds the switches themselves; each later assignment adds its
# own entry when its code lands (conversations.v1 with MA-01, and so on). Never list a capability before its code exists.
CAPABILITIES = ('features.v1', 'conversations.v1', 'context-providers.v1',   # MA-01: conversations.py, add-on context providers
                'shared-recall.v1',                                          # MA-03: shared_context.py
                'dashboard-conversations.v1',                                # MA-05: dashboard_conversations.py, dashboard.conversation
                'progress-drafts.v1',                                        # MA-06: progress_drafts.py, the mail binding
                'scoped-controls.v1')                                        # MA-07: conv_status names the switches; the add-on's proposals

# name -> (what it turns on, the switches it needs, the capability that must exist before it can be switched on)
SWITCHES = {
    'conversations': ('separate conversations for Core, PROCURATOR-X and each Master Run, with their own routes', (), 'conversations.v1'),
    'shared_recall': ('relevant decisions and results shared between those conversations', ('conversations',), 'shared-recall.v1'),
    'progress_drafts': ('progress emails drafted from the conversations and a fresh run report, through the usual mail review',
                        ('conversations', 'shared_recall'), 'progress-drafts.v1'),
    'controls': ('run controls from a conversation (a proposed change, previewed and confirmed by the owner)', ('conversations',),
                 'scoped-controls.v1'),
    'topic_routing': ('a Telegram topic for PROCURATOR-X and one per run', ('conversations',), 'topic-routing.v1'),
}


class FeatureError(ValueError):
    pass


class Features:
    def __init__(self, path=None, capabilities=None):
        self.path = Path(path) if path else STATE / 'features.json'
        self.capabilities = tuple(CAPABILITIES if capabilities is None else capabilities)
        self.lock = threading.Lock()

    def read(self):
        """{name: True} for the switches that are on. Anything unreadable, unknown or not exactly true is off."""
        try:
            d = json.loads(self.path.read_text())
        except (OSError, ValueError):
            return {}
        on = d.get('on') if isinstance(d, dict) else None
        if not isinstance(on, dict):
            return {}
        out = {k: True for k, v in on.items() if k in SWITCHES and v is True}
        # a switch whose needs are off, or whose capability is gone (a downgrade), counts as off
        changed = True
        while changed:
            changed = False
            for k in list(out):
                need, cap = SWITCHES[k][1], SWITCHES[k][2]
                if any(n not in out for n in need) or cap not in self.capabilities:
                    del out[k]
                    changed = True
        return out

    def enabled(self, name):
        if name not in SWITCHES:
            raise FeatureError('No switch named %r. Switches: %s.' % (name, ', '.join(SWITCHES)))
        return bool(self.read().get(name))

    def describe(self):
        on = self.read()
        return [{'name': k, 'on': bool(on.get(k)), 'what': what, 'needs': list(need), 'capability': cap,
                 'available': cap in self.capabilities} for k, (what, need, cap) in SWITCHES.items()]

    def set(self, name, value):
        if name not in SWITCHES:
            raise FeatureError('No switch named %r. Switches: %s.' % (name, ', '.join(SWITCHES)))
        with self.lock:
            on = self.read()
            if value:
                what, need, cap = SWITCHES[name]
                if cap not in self.capabilities:
                    raise FeatureError('%s is not built into this PROCURATOR yet (it needs %s). Upgrade PROCURATOR, then try again.'
                                       % (name, cap))
                missing = [n for n in need if not on.get(n)]
                if missing:
                    raise FeatureError('%s needs %s on first: sudo procurator features on %s' % (name, ' and '.join(missing), missing[0]))
                on[name] = True
            else:
                users = [k for k, (_, need, _) in SWITCHES.items() if on.get(k) and name in need]
                if users:
                    raise FeatureError('%s is needed by %s, which %s on. Switch %s off first.'
                                       % (name, ', '.join(users), 'is' if len(users) == 1 else 'are', ' and '.join(users)))
                on.pop(name, None)
            self._write(on)
        return self.read()

    def _write(self, on):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + '.tmp')
        tmp.write_text(json.dumps({'version': 1, 'on': {k: True for k in sorted(on)}}, indent=1) + '\n')
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.path)


def main(argv=None, out=print):
    argv = list(sys.argv[1:] if argv is None else argv)
    f = Features()
    try:
        if not argv or argv[0] == 'list':
            for d in f.describe():
                state = 'on ' if d['on'] else ('off' if d['available'] else 'not built yet')
                out('%-16s %-13s %s%s' % (d['name'], state, d['what'], ('  (needs: %s)' % ', '.join(d['needs'])) if d['needs'] else ''))
            return 0
        if argv[0] in ('on', 'off') and len(argv) == 2:
            if hasattr(os, 'geteuid') and os.geteuid() != 0 and 'PROCURATOR_STATE' not in os.environ:
                out('Run as root: sudo procurator features %s %s' % tuple(argv))
                return 1
            f.set(argv[1], argv[0] == 'on')
            out('%s is %s.' % (argv[1], argv[0]))
            return 0
    except FeatureError as e:
        out(str(e))
        return 1
    out(__doc__.split('\n\n')[0])
    return 0 if argv and argv[0] in ('help', '-h', '--help') else 2


if __name__ == '__main__':
    sys.exit(main())
