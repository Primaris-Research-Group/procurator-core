"""One Telegram line per owner message for files saved to the library (web 0.33.0).

An owner message can carry several files, and each one reaches the broker as its own capture. The notifier waits a few seconds after the
last capture of a message (keyed by the message's run id), then sends a single readable line. A refusal is always reported; the
"saved" line can be silenced with /library quiet on.
"""
import threading

DELAY = 3.0
MAX_NAMES = 6


def _names(items):
    shown = [n[:60] for n in items[:MAX_NAMES]]
    more = len(items) - len(shown)
    return ', '.join(shown) + (' and %d more' % more if more > 0 else '')


def compose(entries, quiet=False):
    """entries: [{'name', 'outcome': saved|duplicate|locked|refused, 'reason'}] -> the text to send, or '' when there is nothing to say."""
    by = {k: [e for e in entries if e['outcome'] == k] for k in ('saved', 'written', 'duplicate', 'locked', 'refused')}
    lines = []
    if not quiet and by['written']:
        lines.append('📚 I saved to your library: ' + _names([e['name'] for e in by['written']]))
    if not quiet and (by['saved'] or by['duplicate'] or by['locked']):
        head = []
        if by['saved']:
            head.append('Saved to your library: ' + _names([e['name'] for e in by['saved']]))
        if by['duplicate']:
            head.append('%d already there' % len(by['duplicate']) + ('' if by['saved'] else ': ' + _names([e['name'] for e in by['duplicate']])))
        if by['locked']:
            head.append('locked, kept without text: ' + _names([e['name'] for e in by['locked']]))
        lines.append('📚 ' + ' · '.join(head))
    for e in by['refused']:
        lines.append('⚠️ Not saved to the library: %s. %s' % (e['name'][:80], (e.get('reason') or '').replace('Not saved: ', '', 1)[:200]))
    return '\n'.join(lines)


class Notifier:
    def __init__(self, send, delay=DELAY, timer=threading.Timer, quiet=lambda: False):
        self.send, self.delay, self.timer, self.quiet = send, delay, timer, quiet
        self.lock = threading.Lock()
        self.pending = {}          # key -> {'entries': [...], 'timer': Timer}

    def add(self, key, name, outcome, reason=''):
        key = str(key or 'none')[:80]
        with self.lock:
            slot = self.pending.setdefault(key, {'entries': [], 'timer': None})
            slot['entries'].append({'name': name, 'outcome': outcome, 'reason': reason})
            if slot['timer']:
                slot['timer'].cancel()
            t = self.timer(self.delay, self.flush, args=(key,))
            t.daemon = True
            slot['timer'] = t
            t.start()

    def flush(self, key):
        with self.lock:
            slot = self.pending.pop(key, None)
        if not slot:
            return ''
        try:
            quiet = bool(self.quiet())
        except Exception:      # settings unreadable (e.g. the library database is gone): still report, never crash the timer thread
            quiet = False
        text = compose(slot['entries'], quiet)
        if text:
            try:
                self.send(text)
            except Exception:
                pass
        return text
