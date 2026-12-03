#!/usr/bin/env python3
"""PROCURATOR 0.52.2, token economy part 3: the gateway's own Telegram chat window is switched off.

Read in the OpenAI logs on Nov 29, 2026: on 46% of all model calls the new input began with the gateway's "Conversation
context (chronological, selected for current message)" block, the last ten messages of the Telegram chat, about 2,400 tokens.
On this gateway (OpenClaw 2026.10.9) it rides with every model call of a turn, so a turn of ten tool rounds carried it ten
times, each copy written to the prompt cache and kept in the conversation. Inside a conversation those ten messages are
already in the conversation. What the window added was the last messages word for word after a compaction had replaced
them with a summary; PROCURATOR now does that itself, once, from its own memory (recall.py window, recall.mjs).

What this sets: channels.telegram.dmHistoryLimit = 0 (the gateway's default is 10), and the same on every Telegram account
entry that carries its own value. With 0 the gateway adds no chat window to a direct message. A reply to one particular
message still carries that message (the reply target is a separate rule in the gateway), and the short "Conversation info"
line (chat, message, sender, time) stays.

Not touched: historyLimit (group chats), per-person overrides under dms.* (reported, never changed), every other channel.

Only 0, never a small number. The gateway reads the same key a second time (builtin-openclaw, limitHistoryTurns): any value
above 0 also cuts the conversation it sends the model down to that many of the owner's messages. 0 and unset both mean no
cut. So 3 would not mean "a window of three": it would mean a conversation three messages long.

Usage:  chatwindow-config-update.py PATH            apply, in place (keeps the file's owner and mode)
        chatwindow-config-update.py PATH --dry-run  print what would change, write nothing
        chatwindow-config-update.py PATH --remove   take the setting out again (back to the gateway's ten messages)
        chatwindow-config-update.py --self-test
Idempotent: a second run reports no changes."""
import json
import sys

KEY = 'dmHistoryLimit'


def apply(c, remove=False):
    """Return (config, changes, notes). Raises ValueError when channels.telegram has a shape this was not written for."""
    changes, notes = [], []
    channels = c.get('channels')
    if channels is None:
        return c, changes, ['no channels in this settings file: nothing to do']
    if not isinstance(channels, dict):
        raise ValueError('channels is %r; inspect before changing it.' % type(channels).__name__)
    tg = channels.get('telegram')
    if tg is None:
        return c, changes, ['Telegram is not configured: nothing to do']
    if not isinstance(tg, dict):
        raise ValueError('channels.telegram is %r; inspect before changing it.' % type(tg).__name__)
    targets = [('channels.telegram', tg, True)]
    accounts = tg.get('accounts')
    if isinstance(accounts, dict):
        for name, acct in accounts.items():
            if isinstance(acct, dict) and KEY in acct:      # an account with its own value overrides the channel's
                targets.append(('channels.telegram.accounts.%s' % name, acct, False))
    for where, holder, always in targets:
        cur = holder.get(KEY)
        if cur is not None and (isinstance(cur, bool) or not isinstance(cur, int)):
            raise ValueError('%s.%s is %r; inspect before changing it.' % (where, KEY, cur))
        if remove:
            if cur == 0:
                del holder[KEY]
                changes.append('%s.%s: 0 -> removed (the gateway adds its last ten chat messages again)' % (where, KEY))
        elif cur != 0 and (always or cur is not None):
            holder[KEY] = 0
            changes.append('%s.%s: %s -> 0 (no gateway chat window; PROCURATOR adds the last messages itself after a compaction)'
                           % (where, KEY, '(unset, the gateway default of 10)' if cur is None else cur))
        dms = holder.get('dms')
        if isinstance(dms, dict):
            own = sorted(k for k, v in dms.items() if isinstance(v, dict) and isinstance(v.get('historyLimit'), int) and v['historyLimit'] > 0)
            if own:
                notes.append('%s.dms has its own historyLimit for %d sender(s); those still get the gateway window. Not changed.' % (where, len(own)))
    return c, changes, notes


def self_test():
    base = {'channels': {'telegram': {'enabled': True, 'botToken': 'x', 'historyLimit': 20, 'dmPolicy': 'allowlist'}, 'whatsapp': {'dmHistoryLimit': 7}},
            'tools': {'alsoAllow': ['web_read']}}
    before = json.loads(json.dumps(base))
    c, ch, notes = apply(json.loads(json.dumps(base)))
    assert c['channels']['telegram'] == {**before['channels']['telegram'], 'dmHistoryLimit': 0}, c
    assert c['channels']['whatsapp'] == before['channels']['whatsapp'] and c['tools'] == before['tools']
    assert len(ch) == 1 and 'unset' in ch[0] and notes == [], (ch, notes)
    assert apply(c)[1] == [], 'second run must change nothing'
    back, ch2, _ = apply(json.loads(json.dumps(c)), remove=True)
    assert back == before and len(ch2) == 1, (back, ch2)
    assert apply(json.loads(json.dumps(before)), remove=True)[1] == [], 'nothing to remove when it was never set'
    # an explicit value, accounts with and without their own value, per-person overrides
    multi = {'channels': {'telegram': {'dmHistoryLimit': 10, 'dms': {'100': {'historyLimit': 5}, '200': {}},
                                       'accounts': {'main': {'dmHistoryLimit': 25}, 'second': {'name': 'x'}}}}}
    m, chm, notes = apply(json.loads(json.dumps(multi)))
    assert m['channels']['telegram']['dmHistoryLimit'] == 0 and m['channels']['telegram']['accounts'] == {'main': {'dmHistoryLimit': 0}, 'second': {'name': 'x'}}
    assert m['channels']['telegram']['dms'] == multi['channels']['telegram']['dms'] and len(chm) == 2 and len(notes) == 1 and '1 sender' in notes[0], (chm, notes)
    # a value of 3 the owner chose is still changed by apply, and --remove only removes a 0
    kept = {'channels': {'telegram': {'dmHistoryLimit': 3}}}
    assert apply(json.loads(json.dumps(kept)), remove=True)[0] == kept
    # nothing to do, and shapes it will not guess at
    assert apply({})[1] == [] and apply({'channels': {}})[2] == ['Telegram is not configured: nothing to do']
    for bad in ({'channels': []}, {'channels': {'telegram': True}}, {'channels': {'telegram': {'dmHistoryLimit': '0'}}}, {'channels': {'telegram': {'dmHistoryLimit': True}}}):
        try:
            apply(bad)
            raise AssertionError('accepted %r' % bad)
        except ValueError:
            pass
    print('chatwindow-config self-test OK')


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
        print('Chat window NOT changed: %s' % e)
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
