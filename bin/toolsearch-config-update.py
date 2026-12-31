#!/usr/bin/env python3
"""NOT USED SINCE 0.52.2. OpenClaw 2026.10.9 has no tools.toolSearch.exclude: its settings check refuses the key, so the deploy
never applied this and every tool stayed behind search (seen in the OpenAI logs on Nov 29). Direct tools are now a mark on the
tool itself (catalogMode "direct-only", set in connector-gate.mjs DIRECT_TOOLS). Kept for a later gateway that has the selectors.

PROCURATOR 0.51.13, token economy part 2C: the tools behind most requests stay directly visible to the model.

Measured Nov 24-26, 2026: with the gateway's Tool Search on, every tool sits behind tool_search / tool_describe. The session
store held 5,410 tool_search and 2,713 tool_describe calls in a week, 6 of the 13 model calls in the Nov 26 test were lookups,
and one request searched for activity_report six times in a row. Each lookup is a whole model call that re-reads the
conversation, and its result stays in the conversation afterwards.

What this sets: tools.toolSearch.exclude gets one {name: ...} selector for each tool in DIRECT. OpenClaw 2026.10.9 keeps an
excluded tool model-visible with its full schema (docs: tools/tool-search, "exclude selectors: excluded tools stay
model-visible"). Every other tool stays behind search, as today. Nothing is allowed that was not allowed before: a tool a
session may not use (the allow-list, the connector gate, the browser-task worker's twelve) is still not there.

The list: the browser and browser-task tools (the worker's twelve included), the sign-in vault, the two readers, memory and
the activity report, background work, Outlook and iCloud mail search, date_calc. About 10,000 tokens of definitions in the
owner's chat and about 3,000 in a browser-task worker step, read from the prompt cache after the first call.
Change the list only together with a look at /meter turns: a tool that shows up there after "tool search" belongs on it.

Usage:  toolsearch-config-update.py PATH            apply, in place (keeps the file's owner and mode)
        toolsearch-config-update.py PATH --dry-run  print what would change, write nothing
        toolsearch-config-update.py PATH --remove   take these selectors out again (the undo)
        toolsearch-config-update.py --self-test
Idempotent: a second run reports no changes."""
import json
import sys

DIRECT = [
    # browser, in the owner's chat and in the browser-task worker
    'web_browser_status', 'web_browser_open', 'web_browser_snapshot', 'web_browser_extract', 'web_browser_close',
    'web_browser_action_status', 'web_look', 'web_see', 'web_page_tool',
    # browser tasks
    'web_task_prepare', 'web_task_review', 'web_task_get', 'web_task_step', 'web_task_complete', 'web_task_list',
    'web_task_playbook', 'web_site_policy', 'web_owner_facts',
    # sign-in
    'web_vault_logins', 'web_vault_signin', 'web_site_logins',
    # reading and search
    'web_read', 'google_search',
    # memory and the activity log
    'memory_search', 'memory_read', 'activity_report',
    # background work
    'work_start', 'work_status',
    # mail
    'outlook_mail', 'mail_icloud_search',
    # dates (the guidance asks for it in every reply that states a deadline)
    'date_calc',
]


def _name_only(sel):
    return sel.get('name') if isinstance(sel, dict) and set(sel) == {'name'} and isinstance(sel.get('name'), str) else None


def apply(c, remove=False):
    """Return (config, changes, notes). Raises ValueError when tools.toolSearch has a shape this was not written for."""
    changes, notes = [], []
    tools = c.setdefault('tools', {})
    ts = tools.get('toolSearch')
    if ts is False:
        return c, changes, ['tools.toolSearch is off: every tool is already direct; nothing to do']
    if ts is not None and ts is not True and not isinstance(ts, dict):
        raise ValueError('tools.toolSearch is %r; inspect before changing it.' % (ts,))
    cur = ts.get('exclude') if isinstance(ts, dict) else None
    if cur is not None and not isinstance(cur, list):
        raise ValueError('tools.toolSearch.exclude is not a list; inspect before changing it.')
    cur = list(cur or [])
    have = [n for n in (_name_only(s) for s in cur) if n]

    if remove:
        keep = [s for s in cur if _name_only(s) not in DIRECT]
        gone = len(cur) - len(keep)
        if gone:
            changes.append('tools.toolSearch.exclude: %d direct-tool selector(s) removed' % gone)
            ts['exclude'] = keep
            if not keep:
                del ts['exclude']
            if not ts:
                del tools['toolSearch']
                changes.append('tools.toolSearch: removed (back to the default: on, nothing excluded)')
        return c, changes, notes

    # A selector for a tool a session does not have matches nothing there, so the whole list is written on every box.
    add = [n for n in DIRECT if n not in have]
    if add:
        if not isinstance(ts, dict):
            ts = {}
            tools['toolSearch'] = ts
        ts['exclude'] = cur + [{'name': n} for n in add]
        changes.append('tools.toolSearch.exclude: %d tool(s) kept directly visible (%d were already): %s' % (len(add), len(have), ', '.join(add)))
    return c, changes, notes


def self_test():
    base = {'tools': {'profile': 'messaging', 'alsoAllow': DIRECT + ['health_status', 'mission_list'], 'deny': ['voice_call']}}
    c, ch, notes = apply(json.loads(json.dumps(base)))
    assert c['tools']['toolSearch'] == {'exclude': [{'name': n} for n in DIRECT]}, c['tools'].get('toolSearch')
    assert len(ch) == 1 and notes == [] and c['tools']['alsoAllow'] == base['tools']['alsoAllow'] and c['tools']['deny'] == ['voice_call']
    assert apply(c)[1] == [], 'second run must change nothing'
    # the undo puts the default back
    u, chu, _ = apply(json.loads(json.dumps(c)), remove=True)
    assert 'toolSearch' not in u['tools'] and len(chu) == 2 and apply(u, remove=True)[1] == []
    # an existing object, other selectors and other keys are kept; only missing names are added
    kept = {'tools': {'alsoAllow': DIRECT, 'toolSearch': {'mode': 'tools', 'searchDefaultLimit': 5,
                                                          'exclude': [{'source': 'mcp', 'name': 'google__*'}, {'name': 'web_read'}]}}}
    k, chk, _ = apply(json.loads(json.dumps(kept)))
    ex = k['tools']['toolSearch']['exclude']
    assert ex[:2] == kept['tools']['toolSearch']['exclude'] and k['tools']['toolSearch']['mode'] == 'tools' and k['tools']['toolSearch']['searchDefaultLimit'] == 5
    assert len(ex) == 2 + len(DIRECT) - 1 and sum(1 for s in ex if s == {'name': 'web_read'}) == 1
    r, _, _ = apply(json.loads(json.dumps(k)), remove=True)
    assert r['tools']['toolSearch'] == {'mode': 'tools', 'searchDefaultLimit': 5, 'exclude': [{'source': 'mcp', 'name': 'google__*'}]}
    # true means on; off is left alone; a name the box does not allow is left out and said so
    t, cht, _ = apply({'tools': {'toolSearch': True, 'alsoAllow': DIRECT}})
    assert t['tools']['toolSearch'] == {'exclude': [{'name': n} for n in DIRECT]} and len(cht) == 1
    off, cho, no = apply({'tools': {'toolSearch': False}})
    assert off['tools']['toolSearch'] is False and cho == [] and 'off' in no[0]
    none, chn, _ = apply({})
    assert len(none['tools']['toolSearch']['exclude']) == len(DIRECT) and len(chn) == 1
    for bad in ({'tools': {'toolSearch': 'on'}}, {'tools': {'toolSearch': {'exclude': 'x'}}}):
        try:
            apply(bad)
            raise AssertionError('should refuse')
        except ValueError:
            pass
    assert len(DIRECT) == len(set(DIRECT)) == 30
    print('toolsearch-config self-test OK')


def main(argv):
    if '--self-test' in argv:
        return self_test()
    args = [a for a in argv if not a.startswith('--')]
    if len(args) != 1:
        sys.exit(__doc__)
    path, dry, remove = args[0], '--dry-run' in argv, '--remove' in argv
    with open(path) as f:
        config = json.load(f)
    try:
        config, changes, notes = apply(config, remove=remove)
    except ValueError as e:
        print('Direct tools NOT changed: %s' % e)
        sys.exit(1)
    for line in notes:
        print(line)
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
