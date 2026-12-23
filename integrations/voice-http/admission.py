"""Durable, replay-safe reception admission after native signature verification."""
import datetime
import hashlib
import sqlite3
import time


class Admission:
    def __init__(self, filename, daily=20, per_caller=6, now=time.time, owner_daily=40):  # 0.9.0: 6 a caller a day (voicemail)
        self.filename = filename
        self.daily = daily
        self.per_caller = per_caller
        self.now = now
        self.owner_daily = owner_daily

    def allow(self, call_sid, caller, owner=False):
        """owner (0.59.1): the owner's own number, for orders by phone. It has its own, larger limit and takes nothing from the
        voicemail's; a faked number gets a short call and no more (owner-line.mjs asks Twilio who is really calling)."""
        day = datetime.datetime.fromtimestamp(self.now(), datetime.timezone.utc).date().isoformat()
        # Retain a digest for caller throttling, never message content or signatures.
        caller_hash = ('o:' if owner else '') + hashlib.sha256(caller.encode()).hexdigest()
        with sqlite3.connect(self.filename, timeout=5) as db:
            db.execute('CREATE TABLE IF NOT EXISTS admissions (sid TEXT PRIMARY KEY, day TEXT NOT NULL, caller TEXT NOT NULL, allowed INTEGER NOT NULL)')
            db.execute('BEGIN IMMEDIATE')
            previous = db.execute('SELECT allowed FROM admissions WHERE sid=?', (call_sid,)).fetchone()
            if previous is not None:
                return bool(previous[0])
            total = db.execute('SELECT COUNT(*) FROM admissions WHERE day=? AND allowed=1', (day,)).fetchone()[0]
            caller_total = db.execute('SELECT COUNT(*) FROM admissions WHERE day=? AND caller=? AND allowed=1', (day, caller_hash)).fetchone()[0]
            if owner:
                allow = caller_total < self.owner_daily
            else:
                total -= db.execute('SELECT COUNT(*) FROM admissions WHERE day=? AND caller LIKE ? AND allowed=1', (day, 'o:%')).fetchone()[0]
                allow = total < self.daily and caller_total < self.per_caller
            db.execute('INSERT INTO admissions VALUES (?,?,?,?)', (call_sid, day, caller_hash, int(allow)))
            # Completed previous-day callbacks never qualify for an initial rewrite.
            # Keep a week of replay decisions while bounding private metadata retention.
            cutoff = (datetime.date.fromisoformat(day)-datetime.timedelta(days=7)).isoformat()
            db.execute('DELETE FROM admissions WHERE day<?', (cutoff,))
            return allow
