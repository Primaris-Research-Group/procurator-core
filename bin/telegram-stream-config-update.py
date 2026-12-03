#!/usr/bin/env python3
"""PROCURATOR 0.54.4 deploy step (Dec 1): Telegram's live progress draft lists the tools at work, and a reply is split only at Telegram's limit.

Dec 1, 2026 (owner): "the live streaming progress draft has been missing since 10-15 deploys ago" and "why does PROCURATOR
split messages?". OpenClaw 2026.10.9 with channels.telegram.streaming unset uses mode "progress" with its tool lines off
(streaming.progress.toolProgress defaults to false), and cuts a long final answer into preview chunks of at most 800
characters at paragraph ends (streaming.preview.chunk.maxChars 800). This sets, on channels.telegram only:

  streaming = {mode: progress, chunkMode: length, progress: {toolProgress: true}, preview: {chunk: {minChars: 200, maxChars: 4000}}}
  textChunkLimit = 4000          (Telegram allows 4096 characters a message)
  agents.defaults.blockStreamingDefault = off   (whole answers, not block by block)

Applied by hand on Dec 1 and checked by the gateway (openclaw config validate); the deploy re-applies it the same checked way
(settings_step), so a later deploy or a config rebuild cannot lose it. Owner overrides under streaming that this does not set
are kept.

Usage:  telegram-stream-config-update.py PATH            apply, in place (keeps the file's owner and mode)
        telegram-stream-config-update.py PATH --dry-run  print what would change, write nothing
        telegram-stream-config-update.py PATH --remove   take these settings out again (back to the gateway's defaults)
        telegram-stream-config-update.py --self-test
Idempotent: a second run reports no changes."""
import copy
import json
import os
import sys
import tempfile

WANT = {'mode': 'progress', 'chunkMode': 'length', 'progress': {'toolProgress': True},
        'preview': {'chunk': {'minChars': 200, 'maxChars': 4000}}}
LIMIT = 4000


def merge(base, want):
    out = dict(base) if isinstance(base, dict) else {}
    for k, v in want.items():
        out[k] = merge(out.get(k), v) if isinstance(v, dict) else v
    return out


def apply(config, remove=False):
    """Return (config, changes). Raises ValueError when channels.telegram is not an object."""
    c = copy.deepcopy(config)
    channels = c.setdefault('channels', {})
    if not isinstance(channels, dict):
        raise ValueError('channels is not an object')
    t = channels.setdefault('telegram', {})
    if not isinstance(t, dict):
        raise ValueError('channels.telegram is not an object')
    changes = []
    if remove:
        for key in ('streaming', 'textChunkLimit'):
            if key in t:
                del t[key]; changes.append('channels.telegram.%s removed' % key)
        d = (c.get('agents') or {}).get('defaults') or {}
        if 'blockStreamingDefault' in d:
            del d['blockStreamingDefault']; changes.append('agents.defaults.blockStreamingDefault removed')
        return c, changes
    streaming = t.get('streaming')
    if streaming is not None and not isinstance(streaming, dict):
        raise ValueError('channels.telegram.streaming has a shape this was not written for: %r' % (streaming,))
    merged = merge(streaming or {}, WANT)
    if merged != streaming:
        t['streaming'] = merged; changes.append('channels.telegram.streaming = ' + json.dumps(merged, sort_keys=True))
    if t.get('textChunkLimit') != LIMIT:
        t['textChunkLimit'] = LIMIT; changes.append('channels.telegram.textChunkLimit = %d' % LIMIT)
    # 0.54.4: whole answers, not block by block (applied by hand on Dec 1 at 15:50, checked by the gateway).
    defaults = c.setdefault('agents', {}).setdefault('defaults', {})
    if defaults.get('blockStreamingDefault') != 'off':
        defaults['blockStreamingDefault'] = 'off'; changes.append('agents.defaults.blockStreamingDefault = off')
    return c, changes


def write(path, config):
    st = os.stat(path)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)), prefix='.openclaw-')
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(config, f, indent=2); f.write('\n'); f.flush(); os.fsync(f.fileno())
        try:
            os.chown(tmp, st.st_uid, st.st_gid)
        except PermissionError:
            pass
        os.chmod(tmp, st.st_mode & 0o777); os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def self_test():
    base = {'channels': {'telegram': {'dmHistoryLimit': 0, 'accounts': {'main': {}}}, 'whatsapp': {'x': 1}}, 'tools': {'a': 1}}
    c, ch = apply(base)
    t = c['channels']['telegram']
    assert t['streaming'] == WANT and t['textChunkLimit'] == 4000 and t['dmHistoryLimit'] == 0 and len(ch) == 3, (t, ch)
    assert c['agents']['defaults']['blockStreamingDefault'] == 'off'
    assert c['channels']['whatsapp'] == base['channels']['whatsapp'] and c['tools'] == base['tools']
    assert apply(c) == (c, [])                                                     # idempotent
    own = {'channels': {'telegram': {'streaming': {'mode': 'progress', 'progress': {'label': 'Working'}}}}}
    k, _ = apply(own)
    assert k['channels']['telegram']['streaming']['progress'] == {'label': 'Working', 'toolProgress': True}   # owner keys kept
    r, rch = apply(c, remove=True)
    assert 'streaming' not in r['channels']['telegram'] and 'textChunkLimit' not in r['channels']['telegram'] and len(rch) == 3
    for bad in ({'channels': {'telegram': 'x'}}, {'channels': {'telegram': {'streaming': 'progress'}}}):
        try:
            apply(bad); raise AssertionError('accepted %r' % bad)
        except ValueError:
            pass
    print('self-test OK')


def main(argv):
    if argv[1:] == ['--self-test']:
        self_test(); return 0
    if len(argv) < 2:
        print(__doc__); return 2
    path, flags = argv[1], set(argv[2:])
    config = json.load(open(path))
    new, changes = apply(config, remove='--remove' in flags)
    if not changes:
        print('telegram streaming: no changes'); return 0
    if '--dry-run' not in flags:
        write(path, new)
    print(('would change: ' if '--dry-run' in flags else 'changed: ') + '; '.join(changes))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
