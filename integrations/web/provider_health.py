"""0.56.1 (Dec 2, 2026): the broker's own model keys are watched.

What happened: the server's Anthropic key expired on Dec 1. The page-injection screen (Haiku) fell back to its keyword
check without a word, cached those weaker verdicts, and nobody knew until a deploy test printed 401 the next day.

Two things are tracked here, in the broker's database:

  refusals   A provider answering 401 or 403 to one of the broker's own calls (the injection screen, page vision, page
             extraction). The owner gets one Telegram line when it starts and one a day while it lasts, naming the provider,
             what runs weaker meanwhile and the command that fixes it; and one line when a call works again.
  expiry     A date the owner gives for a key (/keyexpiry anthropic 2027-06-01). Warned 14 days and 3 days before, and on
             the day. Only the date is stored, never a key.

Nothing here reads, stores or prints a key. Standard library only.
"""
import datetime as dt
import time
import urllib.error

# provider -> (name the owner reads, how to replace the key)
PROVIDERS = {
    'anthropic': ('Anthropic', 'python3 bin/connect-accounts.py --anthropic-only   (on the server)'),
    'openai': ('OpenAI', 'bash bin/set-web-key.sh openai   (on the server)'),
    'gemini': ('Google Gemini', 'bash bin/set-web-key.sh gemini   (on the server)'),
    'browserbase': ('Browserbase', 'python3 bin/connect-browserbase.py   (on the server)'),
}
AUTH_CODES = (401, 403)
ALERT_EVERY = 24 * 3600
WARN_DAYS = (14, 3, 0)
TICK_EVERY = 3600


def auth_failure(exc):
    """True when an exception is the provider refusing the key itself (not a timeout, a rate limit or a bad request)."""
    return isinstance(exc, urllib.error.HTTPError) and exc.code in AUTH_CODES


class ProviderHealth:
    def __init__(self, broker, now=time.time, today=None):
        self.b, self.now = broker, now
        self.today = today or (lambda: dt.date.today())
        self._ticked = 0.0
        with broker.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS provider_refusals(provider TEXT PRIMARY KEY,since REAL,last_seen REAL,last_alert REAL,code INTEGER,use TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS key_expiry(provider TEXT PRIMARY KEY,expires TEXT,warned TEXT)')

    # -- refusals
    def _tell(self, text):
        try:
            self.b.provider.telegram(text)
            return True
        except Exception:
            return False

    def observe(self, provider, exc=None, use='', weaker=''):
        """Call after each of the broker's own model calls: exc=None when it worked, else the exception it raised.
        use: what the call was for ("the page-injection screen"); weaker: what the owner should know runs weaker meanwhile."""
        if provider not in PROVIDERS:
            return
        name, fix = PROVIDERS[provider]
        t = self.now()
        with self.b.db() as db:
            row = db.execute('SELECT * FROM provider_refusals WHERE provider=?', (provider,)).fetchone()
        if exc is None:
            if row:
                with self.b.db() as db:
                    db.execute('DELETE FROM provider_refusals WHERE provider=?', (provider,))
                self._tell('KEY WORKS AGAIN — %s\nThis server\'s %s key is accepted again.' % (name, name))
            return
        if not auth_failure(exc):
            return
        due = not row or not row['last_alert'] or t - row['last_alert'] >= ALERT_EVERY
        with self.b.db() as db:
            if row:
                db.execute('UPDATE provider_refusals SET last_seen=?,code=?,use=? WHERE provider=?', (t, exc.code, str(use)[:80], provider))
            else:
                db.execute('INSERT INTO provider_refusals VALUES(?,?,?,?,?,?)', (provider, t, t, None, exc.code, str(use)[:80]))
        if due:
            first = not row
            text = ('KEY REFUSED — %s\n%s refused this server\'s key (error %d)%s.%s\nReplace it:\n%s\n%s'
                    % (name, name, exc.code, (' during ' + use) if use else '', (' ' + weaker) if weaker else '', fix,
                       'I will remind you once a day until a call works again.' if first else 'Still refused; this is the daily reminder.'))
            if self._tell(text):
                with self.b.db() as db:
                    db.execute('UPDATE provider_refusals SET last_alert=? WHERE provider=?', (t, provider))

    def refused(self, provider):
        with self.b.db() as db:
            r = db.execute('SELECT * FROM provider_refusals WHERE provider=?', (provider,)).fetchone()
        return dict(r) if r else None

    # -- expiry dates
    def set_expiry(self, provider, date):
        """date: 'YYYY-MM-DD', or '' / 'none' to forget it. Returns the stored date or None."""
        provider = str(provider or '').strip().lower()
        if provider not in PROVIDERS:
            raise ValueError('Name the key: ' + ', '.join(sorted(PROVIDERS)) + '.')
        date = str(date or '').strip().lower()
        if date in ('', 'none', 'off', 'never', 'clear'):
            with self.b.db() as db:
                db.execute('DELETE FROM key_expiry WHERE provider=?', (provider,))
            return None
        try:
            d = dt.date.fromisoformat(date)
        except ValueError:
            raise ValueError('Give the date as YYYY-MM-DD, for example 2027-06-01 (or "none" to forget it).')
        if d < self.today():
            raise ValueError('That date has passed. If the key is already refused, replace it: ' + PROVIDERS[provider][1])
        with self.b.db() as db:
            db.execute('INSERT OR REPLACE INTO key_expiry VALUES(?,?,?)', (provider, d.isoformat(), ''))
        return d.isoformat()

    def expiries(self):
        with self.b.db() as db:
            rows = db.execute('SELECT * FROM key_expiry ORDER BY expires').fetchall()
        out = []
        for r in rows:
            try:
                left = (dt.date.fromisoformat(r['expires']) - self.today()).days
            except ValueError:
                continue
            out.append({'provider': r['provider'], 'name': PROVIDERS.get(r['provider'], (r['provider'], ''))[0], 'expires': r['expires'], 'days_left': left})
        return out

    def warn_due(self):
        """Send each warning once: at 14 days, at 3 days and on the day (or the first time it is checked after one of those)."""
        sent = []
        with self.b.db() as db:
            rows = [dict(r) for r in db.execute('SELECT * FROM key_expiry').fetchall()]
        for r in rows:
            try:
                left = (dt.date.fromisoformat(r['expires']) - self.today()).days
            except ValueError:
                continue
            marks = [m for m in WARN_DAYS if left <= m]
            if not marks:
                continue
            mark = str(min(marks))
            if mark in (r['warned'] or '').split(','):
                continue
            name, fix = PROVIDERS.get(r['provider'], (r['provider'], ''))
            when = 'today' if left == 0 else ('%d days ago' % -left if left < 0 else 'in %d day%s' % (left, '' if left == 1 else 's'))
            text = ('KEY EXPIRES %s — %s\nThis server\'s %s key expires on %s (%s).\nReplace it before then:\n%s\nThen send the new date: /keyexpiry %s YYYY-MM-DD'
                    % ('TODAY' if left <= 0 else 'SOON', name, name, r['expires'], when, fix, r['provider']))
            if self._tell(text):
                with self.b.db() as db:
                    db.execute('UPDATE key_expiry SET warned=? WHERE provider=?', (','.join(x for x in ((r['warned'] or '').split(',') + [mark]) if x), r['provider']))
                sent.append(r['provider'])
        return sent

    def tick(self):
        """Cheap; called on every broker call. At most once an hour it looks at the expiry dates."""
        t = self.now()
        if t - self._ticked < TICK_EVERY:
            return
        self._ticked = t
        try:
            self.warn_due()
        except Exception:
            pass

    # -- what the owner and the dashboard see (no secrets)
    def status(self):
        with self.b.db() as db:
            refused = [dict(r) for r in db.execute('SELECT * FROM provider_refusals ORDER BY since').fetchall()]
        return {'refused': [{'provider': r['provider'], 'name': PROVIDERS.get(r['provider'], (r['provider'], ''))[0], 'since': r['since'], 'code': r['code'],
                             'use': r['use'], 'fix': PROVIDERS.get(r['provider'], ('', ''))[1]} for r in refused],
                'expiry': self.expiries()}

    def attention(self):
        """Items for the dashboard's inbox: a refused key blocks; a key within 14 days of its date does not."""
        s, items = self.status(), []
        for r in s['refused']:
            items.append({'id': 'key-refused:' + r['provider'], 'kind': 'key', 'title': '%s refuses this server\'s key' % r['name'],
                          'detail': 'Replace it on the server: ' + r['fix'], 'since': r['since'], 'blocking': True, 'source': 'core', 'href': '/setup'})
        for e in s['expiry']:
            if e['days_left'] <= max(WARN_DAYS):
                items.append({'id': 'key-expiry:' + e['provider'], 'kind': 'key',
                              'title': 'The %s key expires %s' % (e['name'], 'today' if e['days_left'] == 0 else ('on ' + e['expires'])),
                              'detail': 'Replace it, then send /keyexpiry %s YYYY-MM-DD with the new date.' % e['provider'],
                              'since': None, 'blocking': e['days_left'] <= 0, 'source': 'core', 'href': '/setup'})
        return items
