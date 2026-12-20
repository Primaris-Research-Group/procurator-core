"""Dashboard › Machines › the Mac › Apple (0.59.0, Apple track C, C4): the Mac Companion's pairing, per-app switches and a
live check.

- Pairing makes a new 32-byte key (companion.Companions.pair; any earlier key stops working) and shows it ONCE, in the
  answer to the owner's own passkey-signed request, for the owner to paste into PROCURATOR Companion on that Mac. It is never
  shown again, never logged (the dashboard logs no bodies) and never reaches the model (no tool returns it).
- Switches are the box's copy; the Companion keeps its own, set at the Mac, and an app switched off there stays off. Turning
  Messages reading or sending ON, pairing and unpairing need a passkey sign-in; turning anything OFF never does.
- "Check" asks the Companion for its status (8 seconds at most) and says what is missing in words."""
import companion as cp

import dashboard_assets as A

esc = A.esc

APP_NAMES = {'reminders': 'Reminders', 'notes': 'Notes', 'calendar': 'Calendar', 'contacts': 'Contacts',
             'messages_read': 'Messages: read', 'messages_send': 'Messages: send (each text by your /msgsend card)'}
GRANT_NAMES = {'full_disk_access': 'Full Disk Access (to read Messages)', 'reminders': 'Reminders', 'calendars': 'Calendars',
               'contacts': 'Contacts', 'automation_notes': 'Automation › Notes', 'automation_messages': 'Automation › Messages'}
GRANTS_FOR = {'reminders': ('reminders',), 'notes': ('automation_notes',), 'calendar': ('calendars',), 'contacts': ('contacts',),
              'messages_read': ('full_disk_access',), 'messages_send': ('automation_messages',)}
NEEDS_PASSKEY_ON = ('messages_read', 'messages_send')


class AppleViews:
    """Mixin for dashboard.Dashboard (uses broker.lanes, need_passkey and vault_can_act)."""

    def companions(self):
        return self.broker.companions()

    def apple_macs(self):
        """The Macs to show: every browser machine that is a Mac, and every machine this server holds a Companion key for."""
        names = [x['name'] for x in self.browser_machines() if x['noun'] == 'Mac' or x['name'].startswith('mac')]
        for n in self.companions().paired():
            if n not in names:
                names.append(n)
        return names

    @staticmethod
    def _machine(body):
        m = body.get('machine')
        if not isinstance(m, str) or not cp.MACHINE.match(m):
            raise ValueError('Name the Mac (its machine name, such as mac).')
        return m

    def apple_api(self, method, parts, body, sid):
        if not parts or parts[0] != 'companion':
            return None
        c = self.companions()
        if method == 'GET':
            if parts == ['companion']:
                return {'macs': [{'machine': m, 'paired': c.key(m) is not None, 'switches': c.switches(m)} for m in self.apple_macs()]}
            return None
        rest = parts[1:]
        machine = self._machine(body)
        if rest == ['switch']:
            app, on = body.get('app'), body.get('on')
            if app not in cp.APPS or not isinstance(on, bool):
                raise ValueError('Unknown switch.')
            if on and app in NEEDS_PASSKEY_ON:
                self.need_passkey(sid)
            c.set_switch(machine, app, on)
            return {'message': '%s is %s for the assistant on %s.%s' % (APP_NAMES[app].split(' (')[0], 'on' if on else 'off', machine,
                    ' The Companion\'s own switch at the Mac must be on too.' if on else '')}
        if rest == ['check']:
            return {'message': self.apple_check(machine)}
        if rest == ['pair']:
            self.need_passkey(sid)
            key = c.pair(machine)
            return {'message': ('Pairing key for %s (shown once; any earlier key no longer works): %s — In PROCURATOR Companion on that Mac, '
                                'choose Pair and paste it. Then press Check here.') % (machine, key)}
        if rest == ['unpair']:
            self.need_passkey(sid)
            c.unpair(machine)
            return {'message': '%s is unpaired: the assistant can no longer reach its Apple apps. Pair again to restore.' % machine}
        return None

    def apple_check(self, machine):
        c = self.companions()
        if c.key(machine) is None:
            return '%s is not paired. Press Pair (passkey) and paste the key into PROCURATOR Companion on that Mac.' % machine
        try:
            st = c.call(machine, 'status', {}, timeout=8)
        except cp.CompanionError as e:
            return {'unreachable': 'No answer from the Companion on %s (the Mac is asleep or offline, or PROCURATOR Companion is not running).' % machine,
                    'lost': 'The Companion on %s took the check but its answer was lost. Try again.' % machine,
                    'unsupported': '%s is not a Mac, or its browser worker is older than 1.9.1 (run the installer).' % machine,
                    'bad_signature': 'The Companion on %s holds a different key. Press Pair and paste the new key there.' % machine,
                    }.get(e.kind, 'The Companion on %s refused the check (%s).' % (machine, e.kind))
        st = st if isinstance(st, dict) else {}
        grants, apps, box = st.get('grants') or {}, st.get('apps') or {}, c.switches(machine)
        missing = sorted({GRANT_NAMES[g] for app, gs in GRANTS_FOR.items() if box.get(app) for g in gs if g in GRANT_NAMES and not grants.get(g)})
        off_at_mac = [APP_NAMES[a].split(' (')[0] for a in cp.APPS if box.get(a) and apps.get(a) is False]
        parts = ['The Companion on %s answers (version %s).' % (machine, str(st.get('version') or '?')[:20])]
        if missing:
            parts.append('Allow in System Settings › Privacy & Security: %s.' % ', '.join(missing))
        if off_at_mac:
            parts.append('Switched off at the Mac (they stay off): %s.' % ', '.join(off_at_mac))
        if not missing and not off_at_mac:
            parts.append('Everything switched on here is allowed at the Mac.')
        return ' '.join(parts)

    def apple_cards(self, sid):
        c, can = self.companions(), self.vault_can_act(sid) if sid else False
        cards = []
        for m in self.apple_macs():
            paired, sw = c.key(m) is not None, c.switches(m)
            rows = ''.join(
                '<li>%s <b>%s</b> <button data-post="/companion/switch" data-body=\'{"machine":"%s","app":"%s","on":%s}\'%s>%s</button></li>' % (
                    A.chip('on' if sw[a] else 'off'), esc(APP_NAMES[a]), esc(m), a, 'false' if sw[a] else 'true',
                    ' data-confirm="Let the assistant %s? Each text still needs your /msgsend approval of its card." ' % ('read your Messages' if a == 'messages_read' else 'draft texts from your Mac')
                    if (a in NEEDS_PASSKEY_ON and not sw[a]) else '', 'Turn off' if sw[a] else 'Turn on')
                for a in cp.APPS)
            pair = ('<button class="primary" data-post="/companion/pair" data-body=\'{"machine":"%s"}\' data-reload="no" data-msg="#apple-%s" %s>%s</button>' % (
                        esc(m), esc(m), 'data-confirm="Make a new pairing key? The Companion stops working until you paste the new key at the Mac."' if paired else '',
                        'Pair again' if paired else 'Pair') if can else
                    '<span class="sub">Pairing needs a passkey sign-in.</span>')
            unpair = (' <button class="danger" data-post="/companion/unpair" data-body=\'{"machine":"%s"}\' data-confirm="Unpair? The assistant can no longer use the Apple apps on this Mac.">Unpair</button>' % esc(m)) if paired and can else ''
            check = ' <button data-post="/companion/check" data-body=\'{"machine":"%s"}\' data-reload="no" data-msg="#apple-%s">Check</button>' % (esc(m), esc(m)) if paired else ''
            cards.append(('<section class="card"><h2>Apple apps · %s %s</h2><p class="small">Through PROCURATOR Companion on this Mac. '
                          'Nothing is deleted; a text is sent only after you approve its card with /msgsend.</p><ul class="plain">%s</ul>'
                          '<div class="actions">%s%s%s</div><p class="msg" id="apple-%s" hidden></p></section>') % (
                esc(m), A.chip('paired' if paired else 'not paired'), rows, pair, check, unpair, esc(m)))
        return cards

    def apple_grid(self, sid):
        """Machines page: the Apple cards, after the browser machines (nothing when there is no Mac and no pairing)."""
        try:
            cards = self.apple_cards(sid)
        except Exception:
            return ''
        return '<div class="grid">%s</div>' % ''.join(cards) if cards else ''
