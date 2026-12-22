"""Copy buttons for the owner's own command lines (0.34.1, Nov 10).

A review ends with the exact line the owner sends to approve or cancel (/callapprove ID CODE, /mailsend ID CODE, …).
These helpers turn those closing lines into Telegram copy buttons: tapping one copies the line, and the owner still sends it
themselves, so a button never approves anything. Only the last lines of a message are read, where the fixed template text
lives, so command-shaped text inside a preview (an email body, a post) never becomes a button. The same file is kept in
integrations/web and integrations/mail (test_copy_buttons checks they are identical)."""
import re

TAIL_LINES = 8
MAX_BUTTONS = 4
# The command, then up to three plain arguments (ids and codes), alone on the line or after a short label such as "Cancel:".
# 0.58.7: the label may be in Spanish ("Aprobación:", "Para cancelar:"): any letters, not only A to Z.
LINE = re.compile(r'^\s*(?:[^\W\d_](?:[^\W\d_]| ){0,30}:\s*)?(/([a-z][a-z0-9_]{1,31})(?:[ \t]+[A-Za-z0-9_.:#-]{1,64}){0,3})\s*$')
APPROVE = re.compile(r'(?:approve|send|confirm|trash|task)$')
CANCEL = re.compile(r'(?:cancel|stop)$')


def command_lines(text, tail=TAIL_LINES):
    """[(kind, line)] for approval and cancel command lines in the last lines of text, approvals first, no duplicates."""
    found, seen = [], set()
    for raw in str(text or '').splitlines()[-tail:]:
        m = LINE.match(raw)
        if not m:
            continue
        line, name = re.sub(r'\s+', ' ', m.group(1)).strip(), m.group(2)
        kind = 'approve' if APPROVE.search(name) else 'cancel' if CANCEL.search(name) else None
        if kind and line not in seen and len(line) <= 256:
            seen.add(line)
            found.append((kind, line))
    found.sort(key=lambda x: 0 if x[0] == 'approve' else 1)
    return found[:MAX_BUTTONS]


def command_buttons(text):
    """Telegram inline_keyboard rows (one copy button per row), or None when the message has no command line."""
    rows = []
    for kind, line in command_lines(text):
        label = ('✅ Copy approval line' if kind == 'approve' else '✖️ Copy cancel line')
        if sum(1 for k, _ in command_lines(text) if k == kind) > 1:
            label += ' (' + line.split()[0] + ')'
        rows.append([{'text': label, 'copy_text': {'text': line}}])
    return rows or None
