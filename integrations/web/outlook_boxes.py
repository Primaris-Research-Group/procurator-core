"""0.59.2: whose Outlook this is.

One tester had two Outlook mailboxes on one computer (Dec 22). The reader took whichever Outlook browser was open last and its answer
did not say which mailbox that was, so a person could be told about the wrong one. Now:
- every answer names the mailbox: the saved login, the computer, and the address Outlook itself shows (when it shows one);
- with two mailboxes open and none named, nothing is read: the answer lists them and asks;
- the address a saved login showed is kept, and if that login later shows another one, nothing is read or typed. A new sign-in
  (/homeready) starts over; naming the new address accepts it;
- two saved logins that share one Chrome profile show the same account, whatever they are called: that is said.

An address comes from Outlook's own frame (account button, folder list, page address), never from a mail, and only a plain email
address passes. Nothing here reads mail or presses anything."""
import json
import re
import urllib.parse

ADDRESS = re.compile(r"^[a-z0-9._%+'-]{1,64}@[a-z0-9-]{1,63}(?:\.[a-z0-9-]{1,63}){1,6}$")
SOURCES = ('account button', 'folder list', 'page address', 'page title')
KEY = 'outlook_mailbox:'
OWN_PROFILE = ('To give {name} its own mailbox on that computer, the owner sends, one message at a time: /homeprofile separate, then /homesignin {name} {word}, '
               'signs in, then /homeready {name} {word}, then /homeprofile shared.')


def address(value):
    value = str(value or '').strip().lower()
    return value if len(value) <= 254 and ADDRESS.match(value) else ''


def segment(page):
    """The account part of an Outlook address: '' for the first account, '1', or 'name@school.edu'."""
    try:
        first = urllib.parse.unquote(urllib.parse.urlsplit(page or '').path).split('/')[2:3]
    except ValueError:
        return ''
    first = (first or [''])[0].lower()
    if re.fullmatch(r'\d{1,2}', first):
        return '' if int(first) == 0 else first
    return address(first)


def service(origin):
    """Personal Outlook (outlook.live.com) and work or school Outlook keep separate sign-ins."""
    return 'personal' if (urllib.parse.urlsplit(origin or '').hostname or '') == 'outlook.live.com' else 'work'


class OutlookBoxes:
    def __init__(self, broker, is_outlook):
        self.b, self.is_outlook = broker, is_outlook
        self.seen = {}       # session id -> what a browser without a saved login showed (this run only)
        self.refused = {}    # session id -> the unexpected address it was refused for, so naming that address finds this browser

    # -- what is known
    def place(self, s):
        p = str(s.get('provider_id') or '')
        return p.split(':')[1] if p.startswith('home:') and p.count(':') >= 2 else 'cloud'

    def _key(self, s):
        return KEY + self.place(s) + ':' + s['site_login'] if s.get('site_login') else None

    def known(self, s):
        """{'address': the last one shown, 'by': {where it was read: address}}. One mailbox can show an alias in one place and its main
        address in another, so two readings are only compared when they come from the same place."""
        key = self._key(s)
        if not key:
            return self.seen.get(s['id']) or {}
        with self.b.db() as db:
            r = db.execute('SELECT value FROM owner_settings WHERE key=?', (key,)).fetchone()
        try:
            got = json.loads(r['value']) if r else {}
        except ValueError:
            got = {}
        by = got.get('by') if isinstance(got, dict) and isinstance(got.get('by'), dict) else {}
        by = {k: address(v) for k, v in by.items() if k in SOURCES and address(v)}
        return {'address': address(got.get('address')) or next(iter(by.values())), 'by': by} if by else {}

    def wrong(self, s, who, asked):
        """True when the browser shows another mailbox than the one asked for, or than this login showed before."""
        shown = address((who or {}).get('address'))
        if not shown:
            return False
        if asked:
            return shown != asked
        before = (self.known(s).get('by') or {}).get((who or {}).get('source'))
        return bool(before and before != shown)

    def learn(self, s, who):
        who = who if isinstance(who, dict) else {}
        shown, source = address(who.get('address')), who.get('source')
        if not shown or source not in SOURCES:
            return {}
        before = self.known(s)
        by = dict(before.get('by') or {})
        by = {source: shown} if by.get(source) not in (None, shown) else {**by, source: shown}   # another account: what was known is void
        found = {'address': shown, 'by': by}
        key = self._key(s)
        if not key:
            self.seen[s['id']] = found
        elif before != found:
            with self.b.db() as db:
                db.execute('INSERT OR REPLACE INTO owner_settings VALUES(?,?)', (key, json.dumps(found)))
        return found

    def forget(self, site):
        """A new sign-in of this saved login: whatever it showed before no longer counts."""
        with self.b.db() as db:
            rows = [r['key'] for r in db.execute('SELECT key FROM owner_settings WHERE key LIKE ?', (KEY + '%',))]
            for k in rows:
                if k.split(':', 2)[2:] == [site]:
                    db.execute('DELETE FROM owner_settings WHERE key=?', (k,))

    # -- the open ones
    def open(self):
        with self.b.db() as db:
            rows = [r['id'] for r in db.execute("SELECT id,origin FROM sessions WHERE status='open' ORDER BY created DESC LIMIT 20") if self.is_outlook(r['origin'])]
        out = []
        for i in rows:
            s = self.b.session(i)
            k = self.known(s)
            out.append({'s': s, 'login': s.get('site_login') or '', 'place': self.place(s), 'address': k.get('address') or '', 'all': set((k.get('by') or {}).values())})
        return out

    def computer(self, s):
        place = self.place(s)
        return 'cloud browser' if place == 'cloud' else self.b.lanes.noun(place)

    def words(self, r):
        name = r['address'] or 'address not known yet'
        return (r['login'] + ' (' + name + ', ' + self.computer(r['s']) + ')') if r['login'] else name + ' (no saved login, ' + self.computer(r['s']) + ')'

    @staticmethod
    def distinct(rows):
        """One row per mailbox: the same address, or the same login on the same computer, is one mailbox."""
        out = []
        for r in rows:
            if not any(r['all'] & o['all'] or (r['login'], r['place']) == (o['login'], o['place']) for o in out):
                out.append(r)
        return out

    def pick(self, identifier, mailbox, tool):
        """The Outlook browser to use. `mailbox` is a saved login's name or an email address. Returns (session, address asked for)."""
        want = ' '.join(str(mailbox or '').split()).lower()
        if len(want) > 254:
            raise ValueError('mailbox is the name of a saved login (web_site_logins) or an email address.')
        asked = address(want)
        if identifier:
            s = self.b.outlook_session(identifier, tool)
            if want and not asked and want != str(s.get('site_login') or '').lower():
                raise ValueError('That browser is signed in with ' + (s.get('site_login') or 'no saved login') + ', not ' + want[:60] + '. Leave session_id out and pass mailbox only.')
            return s, asked
        rows = self.open()
        if not rows:
            return self.b.outlook_session(None, tool), asked      # says that none is open
        if want:
            hits = [r for r in rows if (asked and (asked in r['all'] or self.refused.get(r['s']['id']) == asked)) or (not asked and r['login'].lower() == want)]
            if not hits and asked:
                unknown = self.distinct([r for r in rows if not r['address']])
                hits = unknown if len(unknown) == 1 else []       # one browser that has not said yet: the driver checks it before reading
            if not hits:
                raise ValueError('mailbox_not_open: no open browser shows the Outlook mailbox ' + want[:120] + '. Open on Outlook now: ' + '; '.join(self.words(r) for r in self.distinct(rows)) +
                                 '. Open the right saved login with web_browser_open (site_login from web_site_logins), or pass one of these as mailbox. Nothing was read.')
            return self.b.outlook_session(hits[0]['s']['id'], tool), asked
        each = self.distinct(rows)
        if len(each) > 1:
            raise ValueError('which_mailbox: ' + str(len(each)) + ' Outlook mailboxes are open: ' + '; '.join(self.words(r) for r in each) +
                             '. Pass mailbox (the saved login\'s name or the address). If the owner did not say which one, ask, or read each in its own call and say which is which. Nothing was read.')
        return self.b.outlook_session(rows[0]['s']['id'], tool), asked

    def expect(self, s, asked):
        """What the driver must see before it reads or opens anything."""
        if asked:
            return {'address': asked}
        k = self.known(s)
        return {'by': k['by']} if k else None

    def other(self, s, who, asked):
        """The words for a browser that shows another mailbox than expected."""
        shown = address((who or {}).get('address')) or 'another mailbox'
        self.refused[s['id']] = shown
        want = asked or self.known(s).get('address') or 'the one expected'
        return ('other_mailbox: the browser' + (' of the saved login ' + s['site_login'] if s.get('site_login') else '') + ' shows ' + shown + ', not ' + want + '. Nothing was read or typed. '
                'Tell the owner both addresses and ask which one he means. If ' + shown + ' is right, call again with mailbox "' + shown + '"; if not, he signs in to the right account in that browser and sends /homeready.')

    def twins(self, s):
        """Other saved logins that show the very same account: same computer, same Chrome profile, same Outlook, same account part."""
        name = s.get('site_login')
        place = self.place(s)
        if not name or place == 'cloud':
            return []
        with self.b.db() as db:
            rows = [dict(r) for r in db.execute('SELECT name,start_url,origin FROM site_logins')]
        mine = next((r for r in rows if r['name'] == name), None)
        if not mine:
            return []
        try:
            ready = self.b.lanes.shared_ready(place)
            profile = self.b.lanes.home_profile(name, place)
            return [r['name'] for r in rows if r['name'] != name and r['name'] in ready and self.is_outlook(r['origin']) and service(r['origin']) == service(mine['origin'])
                    and segment(r['start_url']) == segment(mine['start_url']) and self.b.lanes.home_profile(r['name'], place) == profile][:4]
        except Exception:
            return []

    def answer(self, s, who, asked=''):
        """Learn what Outlook showed and return the `mailbox` part of an answer."""
        found = self.learn(s, who)
        shown = found.get('address') or ''
        out = {'address': shown or None, 'saved_login': s.get('site_login') or None, 'computer': self.computer(s)}
        notes = []
        if not shown:
            more = [a for a in (address(x) for x in ((who or {}).get('accounts') or [])[:6]) if a] if isinstance((who or {}).get('accounts'), list) else []
            notes.append('Outlook did not show whose mailbox this is' + (' (accounts in it: ' + ', '.join(more) + ')' if more else '') + ': name it to the owner by its saved login.')
            if asked:
                notes.append('It could not be confirmed that this is ' + asked + ': say so.')
        twins = self.twins(s)
        if twins:
            word = 'pc' if self.place(s) in ('home', 'pc') else self.place(s)
            notes.append('The saved login' + ('s ' if len(twins) > 1 else ' ') + ', '.join(twins) + ' use' + ('' if len(twins) > 1 else 's') + ' the same Chrome profile here, so Outlook opens this same account for '
                         + ('them' if len(twins) > 1 else 'it') + ' too: never present it as a second mailbox. ' + OWN_PROFILE.format(name=twins[0], word=word))
        if notes:
            out['note'] = ' '.join(notes)
        return out
