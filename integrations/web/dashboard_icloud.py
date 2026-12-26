"""Dashboard, Accounts: the iCloud card. Which parts of the connector are on, and which computers are paired (icloud_connector.py).

Switching a part on and pairing a computer give access, so both need a passkey sign-in. Switching off and removing a computer only take
access away and need the dashboard session alone. To pair, the owner types the code that computer shows; the server asks the computer once
more and pairs exactly what that code stands for. Nothing here approves an import or a write: that is /icloudapprove in Telegram."""
import html

from icloud_connector import PAIR, PARTS, SAY, SOURCES

NAMES = {'files': 'iCloud Drive files and picked photos', 'images': 'Questions about a picture', 'notes': 'Apple Notes', 'reminders': 'iCloud Reminders',
         'contacts': 'Apple Contacts, read only', 'find_my': 'Steps for Find My'}
ABOUT = {'files': 'From a Windows PC with iCloud for Windows: one folder and the photos you picked there. An import into your Library asks you first.',
         'images': 'Text recognition on this server, and the picture goes to the model your chat uses. Nothing is kept.',
         'notes': 'From a Mac: the folders you picked there. A new note or added text asks you first.',
         'reminders': 'From a Mac: the lists you picked there. Every change asks you first.',
         'contacts': 'Through the Apple account connected on this page.',
         'find_my': 'You get the steps and Apple\'s link in Telegram. PROCURATOR cannot open or see Find My.'}


def esc(s):
    return html.escape(str(s), quote=True)


class ICloudViews:
    """Mixin for dashboard.Dashboard (uses broker, need_passkey and vault_can_act)."""

    def icloud_api_views(self, method, parts, body, sid):
        if not parts or parts[0] != 'icloud':
            return None
        s = self.broker.icloud()
        if method == 'GET' and parts == ['icloud']:
            return s.state()
        if method != 'POST' or len(parts) != 2:
            return None
        part, machine = body.get('part'), body.get('machine')
        if parts[1] == 'switch':
            if part not in PARTS or type(body.get('on')) is not bool:
                raise ValueError('Unknown action.')
            if body['on']:
                self.need_passkey(sid)
            return {**s.switch(part, body['on']), 'message': 'Switched on.' if body['on'] else 'Switched off. Nothing more is read, and a review that waits can no longer run.'}
        if part not in SOURCES or not isinstance(machine, str) or not (self.broker.lanes.machine(machine) or machine in s.paired(part)):
            raise ValueError('Unknown computer.')
        if parts[1] == 'pair':
            self.need_passkey(sid)
            r = s.pair(part, machine, body.get('code'))['status']
            if r != 'paired':
                raise ValueError((PAIR.get(r) or SAY.get(r) or SAY['failed'])[0] + (str(s.sources[part].model() or '?') if r == 'model' else ''))
            return {'status': r, 'message': PAIR['paired'][0]}
        if parts[1] == 'unpair':
            return {'status': s.unpair(part, machine)['status'], 'message': PAIR['revoked'][0]}
        return None

    def icloud_card(self, sid=None):
        try:
            return self._icloud_card(sid)
        except Exception as e:                   # never let this card break the page
            return '<section class="card wide"><h2>iCloud on your computers</h2><p class="msg bad">%s</p></section>' % esc(type(e).__name__)

    def _icloud_card(self, sid):
        s, can = self.broker.icloud(), sid is not None and self.vault_can_act(sid)
        st, locked, rows = s.state(), '' if can else ' disabled', []
        for p in PARTS:
            on = st['on'][p]
            button = ('<button class="small" data-post="/icloud/switch" data-body=\'{"part":"%s","on":false}\' data-msg="#icloud-msg">Switch off</button>' % p if on else
                      '<button class="small" data-post="/icloud/switch" data-body=\'{"part":"%s","on":true}\' data-msg="#icloud-msg"%s>Switch on</button>' % (p, locked))
            rows.append('<li><span class="chip %s">%s</span> <b>%s</b> %s<br><span class="sub">%s</span>%s</li>' % (
                'ok' if on else '', 'on' if on else 'off', NAMES[p], button, esc(ABOUT[p]), self._icloud_computers(p, st, locked) if on and p in SOURCES else ''))
        return ('<section class="card wide" id="icloud"><h2>iCloud on your computers</h2><p class="sub">Everything here is off until you switch it on. The assistant reads only what you chose at that computer, '
                'and only in your own chat. It never signs in to iCloud.</p><div class="msg" id="icloud-msg" role="status" aria-live="polite" hidden></div>%s<ul class="plain">%s</ul></section>') % (
                    '' if can else '<p class="msg bad">Sign in with your passkey to switch something on or pair a computer.</p>', ''.join(rows))

    def _icloud_computers(self, part, st, locked):
        out = []
        for c in (c for c in st['computers'] if c['part'] == part):
            chips = '<span class="chip ok">paired</span> ' + ('' if c['online'] else '<span class="chip attention">offline</span> ') + (
                '' if c['model_ok'] else '<span class="chip attention">other chat model: pair again</span> ') + (
                '<span class="chip">%s</span> ' % ('may write after you approve' if c['write'] else 'reading only') if 'write' in c else '')
            out.append('<li><b>%s</b> %s<button class="small danger" data-post="/icloud/unpair" data-body=\'{"part":"%s","machine":"%s"}\' data-msg="#icloud-msg" '
                       'data-confirm="Remove this computer\'s access?">Remove</button></li>' % (esc(c['computer']), chips, part, esc(c['computer'])))
        lanes = self.broker.lanes                # a PC has the files, a Mac has Notes and Reminders
        free = [m['name'] for m in lanes.machines() if bool(lanes.is_mac(m['name'])) == (part != 'files') and m['name'] not in {c['computer'] for c in st['computers'] if c['part'] == part}]
        if free:
            out.append('<li><form class="inline" data-post="/icloud/pair" data-msg="#icloud-msg" autocomplete="off"><input type="hidden" name="part" value="%s">'
                       '<div><label>Computer</label><select name="machine" aria-label="Computer">%s</select></div>'
                       '<div><label>Code shown on that computer</label><input name="code" required spellcheck="false" autocomplete="off" aria-label="Code shown on that computer" placeholder="XXXX-XXXX-XXXX-XXXX"></div>'
                       '<button%s>Pair</button></form></li>' % (part, ''.join('<option value="%s">%s</option>' % (esc(m), esc(m)) for m in free), locked))
        elif not out:
            out.append('<li class="sub">%s</li>' % ('Add your Windows PC under Machines first.' if part == 'files' else 'Add your Mac under Machines first.'))
        return '<ul class="plain">%s</ul>' % ''.join(out)
