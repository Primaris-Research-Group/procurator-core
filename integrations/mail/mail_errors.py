"""0.34.2 (Nov 10): explain mail failures instead of hiding them.

Until now every unexpected error became "Mail operation could not complete", with nothing in the log, so an iCloud outage
looked identical to a revoked password or a damaged settings file and nobody could tell which. Now:
  * explain(error) gives the owner and the assistant a plain cause and the next step, never credentials or raw server text;
  * log_line(action, ref, error) writes the error class, a scrubbed message and where it happened to the service journal
    (journalctl -u procurator-mail), tagged with the same short reference the owner sees.
"""
import imaplib
import json
import re
import socket
import ssl
import traceback

ACCOUNTS_HINT = 'Settings > Accounts on the dashboard'


def _text(error):
    try:
        return str(error)
    except Exception:
        return ''


def context_of(request):
    """'action account' for the journal and for wording, e.g. 'list icloud'. Never includes message content."""
    if not isinstance(request, dict):
        return '?'
    args = request.get('args') if isinstance(request.get('args'), dict) else {}
    account = str(args.get('account', ''))[:12]
    return (str(request.get('action', '?'))[:32] + (' ' + account if account else '')).strip()


def explain(error, action=''):
    """(kind, message) for an exception raised while serving a mail action. kind is a stable short code."""
    text = _text(error)
    low = text.lower()
    icloud = 'icloud' in str(action) or 'icloud' in low
    who = 'iCloud mail' if icloud else 'The mail server'
    if type(error).__name__ == 'ICloudBusy' or (isinstance(error, imaplib.IMAP4.error) and 'unavailable' in low):
        minutes = max(1, round(getattr(error, 'retry_after', 300) / 60))
        return 'busy', (who + ' is temporarily refusing sign-ins. Apple does this after many sign-ins in a short time; it clears by '
                        'itself and the saved password is fine. Try again in about %d minute%s and avoid repeated retries meanwhile, '
                        'since each one extends the block. Nothing was read, moved or sent.' % (minutes, '' if minutes == 1 else 's'))
    if isinstance(error, imaplib.IMAP4.error) and re.search(r'authenticat|login|invalid credentials|password', low):
        return 'auth', (who + ' rejected the sign-in. The app-specific password was probably revoked (this happens when the Apple ID '
                        'password changes or Apple signs devices out). Create a new one at account.apple.com > Sign-In and Security > '
                        'App-Specific Passwords and enter it in ' + ACCOUNTS_HINT + '. Nothing was read, moved or sent.')
    if isinstance(error, (socket.timeout, TimeoutError)):
        return 'timeout', who + ' did not answer in time. Try again in a few minutes; if it keeps happening, check Apple System Status. Nothing was changed.'
    if isinstance(error, ssl.SSLError):
        return 'tls', 'The secure connection to ' + who.lower().replace('the ', '') + ' failed (TLS). Nothing was sent or changed.'
    if isinstance(error, socket.gaierror) or isinstance(error, ConnectionError):
        return 'network', 'The server could not reach ' + ('iCloud mail (imap.mail.me.com)' if icloud else 'the mail server') + ' (network or DNS). Nothing was changed.'
    if isinstance(error, FileNotFoundError):
        return 'not_configured', ('iCloud mail is not set up on this server' if icloud else 'This mail account is not set up on this server') + '. Add it in ' + ACCOUNTS_HINT + '.'
    if isinstance(error, PermissionError):
        return 'permissions', 'The mail service cannot read its saved account details (file permissions on the server). Nothing was changed.'
    if isinstance(error, (json.JSONDecodeError, KeyError)):
        return 'bad_settings', 'The saved account details are incomplete or damaged. Re-enter them in ' + ACCOUNTS_HINT + '.'
    if isinstance(error, imaplib.IMAP4.error):
        return 'imap', who + ' refused the request. Nothing was changed.'
    if isinstance(error, RuntimeError) and 0 < len(text) <= 200 and '@' not in text and '\n' not in text:
        # Our own mail code raises RuntimeError with owner-safe sentences ("iCloud folders could not be listed.").
        return 'provider', text + ' Nothing was changed.' if 'changed' not in low else text
    if isinstance(error, OSError):
        return 'network', who + ' connection failed. Try again in a few minutes. Nothing was changed.'
    return 'internal', 'Mail operation could not complete.'


SCRUB = [(re.compile(r'(?i)(password|passwd|token|secret|authorization)["\']?\s*[:=]\s*\S+'), r'\1=[hidden]'),
         (re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}'), '[address]'),
         (re.compile(r'\b[a-z]{4}-[a-z]{4}-[a-z]{4}-[a-z]{4}\b'), '[app-password]')]


def scrub(text, limit=300):
    out = str(text or '')[:2000]
    for rx, repl in SCRUB:
        out = rx.sub(repl, out)
    return out.replace('\n', ' ')[:limit]


def log_line(action, ref, error):
    """One journal line: action, reference, error class, scrubbed message, and the last two code locations."""
    frames = traceback.extract_tb(error.__traceback__)[-2:] if error.__traceback__ else []
    where = ' < '.join('%s:%d %s' % (f.filename.rsplit('/', 1)[-1], f.lineno, f.name) for f in reversed(frames))
    return '[procurator-mail] %s failed ref=%s %s: %s%s' % (str(action)[:40], ref, type(error).__name__, scrub(_text(error)), (' at ' + where) if where else '')
