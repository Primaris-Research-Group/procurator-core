"""Chrome's own permission boxes ("apps.example.com wants to know your location"), answered from the owner's chat (web 0.59.15, Dec 27 2026).

Such a box belongs to Chrome, not to the page. No page read showed it, so the assistant said nothing about it and the owner found it on
the PC. The browser program (1.9.8, driver 0.51.0) notices it; this module sends the owner the choices as buttons and carries out the
one he presses. A website's access to his location, camera or microphone is his decision alone: there is no tool for it, the model is
only told that he was asked. A wish to send notifications never gets this far: the browser program refuses it by itself."""
import json
import re
import secrets
import time
import urllib.parse

KINDS = {'geolocation': 'know your location', 'camera': 'use your camera', 'microphone': 'use your microphone', 'clipboard-read': 'read what you copied', 'midi': 'use music devices (MIDI)',
         'window-management': 'manage windows on your screens', 'local-fonts': 'see the fonts on your computer', 'idle-detection': 'know when you are at your computer'}
DECISIONS = ('never', 'once', 'always')
AGAIN_S = 1800                     # the same box again within half an hour is the same question
KEEP = 20
KEY, RULES = 'chrome_asks', 'chrome_ask_rules'
MODEL_NOTE = ('Chrome shows its own box over this page: %s wants to %s. It is not part of the page and only the owner answers it; he has the choices as buttons in his chat. '
              'The page can be read and used meanwhile, so go on. Mention it only when the page really waits for it.')
RELOAD = ' If the page still waits for it, tell me to load the page again.'


def wish(kinds):
    words = [KINDS[k] for k in kinds if k in KINDS]
    if set(kinds) == {'camera', 'microphone'}:
        return 'use your camera and microphone'
    return ' and '.join(words) or 'use something on your computer'


def host(origin):
    return (urllib.parse.urlsplit(str(origin)).hostname or '')[:120]


class ChromeAsks:
    def __init__(self, b, now=time.time):
        self.b, self.now = b, now

    def rows(self):
        r = self.b.owner_json(KEY, [])
        return [x for x in r if isinstance(x, dict) and x.get('code')] if isinstance(r, list) else []

    def seen(self, machine, session, ask):
        """One open box, from a page read or from the computer's check-in. Told to the owner once. Returns the note for the model, or None."""
        origin, kinds = str((ask or {}).get('origin') or ''), [k for k in (ask or {}).get('kinds') or [] if k in KINDS]
        if not re.fullmatch(r'https?://[a-z0-9.-]{1,200}(?::\d{1,5})?', origin) or not kinds:
            return None
        rows, now = self.rows(), self.now()
        same = next((x for x in rows if (x['machine'], x['session'], x['origin'], x['kinds']) == (machine, session, origin, kinds) and now - x['at'] < AGAIN_S), None)
        if not same:
            row = {'code': secrets.token_hex(2), 'machine': machine, 'session': session, 'origin': origin, 'kinds': kinds, 'at': int(now)}
            self.b.set_owner_json(KEY, (rows + [row])[-KEEP:])      # first: a message that fails is not sent again every few seconds
            try:
                self.b.send_with_buttons(*self.message(row))
            except Exception as e:
                print('[chrome_asks] not delivered: ' + str(e)[:120], flush=True)
        return MODEL_NOTE % (host(origin), wish(kinds))

    def message(self, r):
        code, noun = r['code'], self.b.lanes.noun(r['machine'])
        text = ('CHROME ASKS YOU\n%s wants to %s.\nThe box is open in the browser on your %s. Most pages work without it.\n\nPress a button, or send /webask %s never, once or always.'
                % (host(r['origin']), wish(r['kinds']), noun, code))
        b = lambda label, d: {'text': label, 'callback_data': '/webask %s %s' % (code, d)}
        return text, [[b('Never on this site', 'never')], [b('Allow this time', 'once'), b('Always on this site', 'always')]]

    def answer(self, a, privileged):
        """/webask CODE never|once|always; without words: what is open and what was decided. Owner socket only."""
        if not privileged:
            raise ValueError('Only the owner answers Chrome\'s boxes: with the buttons in his chat, or /webask.')
        code, d = str(a.get('code') or '').strip().lower(), str(a.get('decision') or '').strip().lower()
        rows = self.rows()
        if not code:
            return {'text': self.listing(rows)}
        rules = self.b.owner_json(RULES, {})
        rules = rules if isinstance(rules, dict) else {}
        row = next((x for x in rows if x['code'] == code), None)
        if d == 'ask' and not row:                                  # /webask example.com ask: take a lasting decision back
            origin = next((o for o in rules if host(o) == code or o == code), None)
            row = {'machine': rules[origin]['machine'], 'session': '', 'origin': origin, 'kinds': rules[origin]['kinds']} if origin else None
            if not row:
                raise ValueError('Nothing was decided for %s.' % code[:80])
        if not row:
            raise ValueError('That question is no longer open. Send /webask to see what is.')
        if d not in DECISIONS + ('ask',):
            raise ValueError('Send /webask %s never, once or always.' % code)
        out, state = self.b.lanes.submit(row['machine'], 'permission', {'session_id': row['session'], 'origin': row['origin'], 'kinds': row['kinds'], 'decision': 'forget' if d == 'ask' else d}, timeout=40)
        noun = self.b.lanes.noun(row['machine'])
        if state != 'ok':
            raise ValueError(self.b.lanes.no_answer_text({'name': row['machine']}))
        try:
            r = json.loads(out)
        except (TypeError, ValueError):
            r = {}
        if not isinstance(r, dict) or not r.get('ok'):
            raise ValueError('The %s could not do it%s. Press the button in Chrome\'s own box there.' % (noun, ': its browser is closed' if isinstance(r, dict) and r.get('browser') is False else ''))
        if d in ('never', 'always'):
            rules[row['origin']] = {'machine': row['machine'], 'kinds': row['kinds'], 'decision': d}
        else:
            rules.pop(row['origin'], None)
        self.b.set_owner_json(RULES, dict(list(rules.items())[-100:]))
        self.b.set_owner_json(KEY, [x for x in rows if x['code'] != code])
        site, want = host(row['origin']), wish(row['kinds'])
        box = 'The box is closed.' if r.get('closed') else 'The box was gone already.' if d != 'ask' else ''
        text = {'never': '%s will not %s. It will not be asked again. %s' % (site, want, box), 'once': '%s may %s until its last tab is closed. %s' % (site, want, box) + RELOAD,
                'always': '%s may always %s in the browser on your %s. %s' % (site, want, noun, box) + RELOAD, 'ask': '%s has to ask again before it may %s.' % (site, want)}[d]
        return {'text': re.sub(r'  +', ' ', text).strip(), 'decision': d, 'site': site, 'closed': r.get('closed') or 0}

    def listing(self, rows):
        open_ = ['%s: wants to %s. /webask %s never, once or always' % (host(x['origin']), wish(x['kinds']), x['code']) for x in rows if self.now() - x['at'] < 86400]
        rules = self.b.owner_json(RULES, {})
        done = ['%s: %s (%s). /webask %s ask' % (host(o), {'never': 'never', 'always': 'always'}.get(v.get('decision'), '?'), wish(v.get('kinds') or []), host(o)) for o, v in (rules.items() if isinstance(rules, dict) else [])]
        return 'Boxes of Chrome\'s own (location, camera, microphone)\n\nOpen:\n%s\n\nDecided for good:\n%s' % ('\n'.join(open_) or 'none', '\n'.join(done) or 'none')
