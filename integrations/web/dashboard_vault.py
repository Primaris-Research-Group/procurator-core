"""The sign-in vault on the dashboard (0.45.0, Nov 21 2026): pair machines, save logins from the phone, approve a sign-in.

Mixed into dashboard.Dashboard. The store and its rules are in signin_vault.py; the machine side is browser-worker/vault_machine.py.

  * Reading the Vault page needs any signed-in session. Every change, and every approval, needs a session signed in with an
    enrolled passkey; an approval also needs a fresh passkey confirmation bound to that exact request.
  * A password typed or filled on these pages is sealed IN THE BROWSER (WebCrypto: ECDH P-256, HKDF-SHA-256, AES-256-GCM) for
    each paired machine before anything is sent. This server receives and stores sealed data only.
  * Known limit, stated on the page: the sealing script is served by this server. See the build plan ("Known weakness").
"""
import json
import re

import dashboard_assets as A
import dashboard_point as DPT
from signin_vault import SignInVault, ID

esc = A.esc


def D():
    import dashboard
    return dashboard


class VaultViews:
    def vault_init(self, db_dir):
        self.signin_vault = SignInVault(self.broker, db_dir, self.passkeys, D().ORIGIN, now=self.now, public_base=D().PUBLIC)
        self.broker.signin_vault = self.signin_vault
        import machine_join, setup_core                      # 0.57.4: computers joining with a code (one approval: relay key + vault)
        self.setup_applier = setup_core.FileApplier(db_dir)  # 0.57.4: also the Phone page's Twilio steps
        self.joins = machine_join.Joins(self.signin_vault, self.setup_applier, db_dir, now=self.now)

    def vault_can_act(self, sid):
        o = self.owner_of(sid)
        return o['method'] == 'passkey' and self.passkeys.credential_active(o['cred_id'])

    # ---------------------------------------------------------------- API
    def vault_api(self, method, parts, body, sid):
        if not parts or parts[0] != 'vault':
            return None
        v = self.signin_vault
        if method == 'GET':
            if parts == ['vault']:
                v.publish_owner()
                v.imports.share_soon()                 # 0.57.7: what a paired computer lacks is carried to it in the background
                return {'machines': [{k: m[k] for k in m if k != 'public_key'} for m in v.machines()], 'logins': v.entries(), 'waiting': v.waiting()}
            if len(parts) == 3 and parts[1] == 'requests':
                return {'request': v.view(parts[2])}
            return None
        self.need_passkey(sid)
        rest = parts[1:]
        if rest == ['pair', 'begin']:
            return v.pair_begin(body.get('machine'))
        if rest == ['pair', 'finish']:
            return v.pair_finish(str(body.get('machine') or ''), body)
        if rest == ['passkey', 'begin']:                       # 0.46.0: a site passkey made at a machine
            return v.passkey_add_begin(body.get('machine'))
        if rest == ['passkey', 'finish']:
            return v.passkey_add_finish(str(body.get('machine') or ''), body)
        if rest == ['passkey', 'decline']:
            return v.passkey_add_decline(str(body.get('machine') or ''))
        if rest == ['machines', 'remove']:
            return v.machine_remove(body.get('machine'))
        # 0.57.4: password import from a computer, and copying logins to another computer (vault_import.py)
        if len(rest) == 3 and rest[0] in ('import', 'pair') and rest[2] == 'open':      # 0.57.5: a page opens on that computer
            return v.imports.open_on(str(rest[1]), rest[0] + '_open')
        if len(rest) == 3 and rest[0] == 'import' and rest[2] in ('begin', 'finish', 'decline', 'status'):
            name = str(rest[1])
            if rest[2] == 'begin':
                return v.imports.begin(name)
            if rest[2] == 'finish':
                return v.imports.finish(name, body)
            if rest[2] == 'decline':
                return v.imports.decline(name)
            return v.imports.ingest(name)
        if rest in (['copy', 'begin'], ['copy', 'finish']):
            src, dst = str(body.get('source') or ''), str(body.get('target') or '')
            return v.imports.copy_begin(src, dst) if rest[1] == 'begin' else v.imports.copy_finish(src, dst, body)
        if rest == ['entries']:
            return v.entry_add(body)
        if rest == ['entries', 'remove']:
            return v.entry_remove(body.get('id'))
        if rest == ['maps', 'stale']:                          # 0.51.6: read the sign-in page again at the next sign-in
            return v.map_stale(str(body.get('site') or ''), 'owner asked')
        if rest == ['extras', 'set']:                          # 0.51.6: a plain extra field, by the owner
            return v.set_extra({'site': body.get('site'), 'name': body.get('name'), 'value': body.get('value')})
        if len(rest) >= 3 and rest[0] == 'requests' and ID.match(rest[1]):
            rid, verb = rest[1], '/'.join(rest[2:])
            if verb == 'approve/begin':
                return v.approve_begin(rid, body.get('once'), body)
            if verb == 'approve':
                return v.approve_finish(rid, body)
            if verb == 'decline':
                return v.decline(rid)
            if verb == 'code':
                return v.code(rid, body.get('sealed'))
            if verb == 'point/move':                           # 0.60.0: the places on the picture (signin_point.py)
                return v.point.move(rid, body)
            if verb == 'point/again':
                return v.point.again(rid)
            if verb == 'point/tap':
                return v.point.tap(rid, body)
            if verb == 'choose':                               # 0.51.17: where the site sends its code
                return v.choose(rid, str(body.get('choice') or ''))
        raise ValueError('Not found.')

    # ---------------------------------------------------------------- 0.57.4: import and copy
    def vault_import_block(self, o, can):
        """A password import waiting from one computer: what will be imported, for which computers, the code to compare."""
        p = o.get('progress') or {}
        sites = ', '.join(esc(x['label']) for x in o['sites'][:40]) + (' and %d more' % (len(o['sites']) - 40) if len(o['sites']) > 40 else '')
        targets = ' · '.join('%s (key %s)' % (esc(t['label']), esc(t['key'])) for t in o['targets'])
        if o['approved']:
            state = ('<div class="sub" data-vault-import-progress="%s" data-saved="%d">Approved. Saved %d of %d%s.</div>' % (
                esc(o['machine']), p.get('saved') or 0, p.get('saved') or 0, o['count'], (' · ' + esc('; '.join(p.get('errors') or [])[:300])) if p.get('errors') else ''))
        elif o['declined']:
            state = '<div class="sub">Declined. Nothing was imported.</div>'
        elif not o['targets_current']:
            state = '<div class="msg warn">Your paired computers changed since this import was prepared. Start it again on the computer.</div>'
        else:
            state = (' <span class="actions"><button class="primary" data-vault-import="%s">Same code: approve</button>'
                     ' <button class="danger" data-vault-import-decline="%s">Decline</button></span>' % (esc(o['machine']), esc(o['machine']))) if can else ''
        return ('<div class="msg warn" id="import-%s"><b>Import %d login%s from this computer</b> into the vault, sealed for: %s.%s '
                'The computer shows a code; it must be exactly <code class="code-big">%s</code>.%s'
                '<details><summary>The sites</summary><p class="small">%s</p></details></div>') % (
            esc(o['machine']), o['count'], '' if o['count'] == 1 else 's', targets,
            (' Replaces the saved login for: %s.' % esc(', '.join(o['replaces']))) if o['replaces'] else '', esc(o['code']), state, sites)

    def vault_import_cards(self, can, paired):
        v = self.signin_vault
        try:
            copies = v.imports.copy_options() if len(paired) > 1 else []
        except Exception:
            copies = []
        copy = ''.join('<li>%d login%s on %s %s not on %s. %s</li>' % (
            c['count'], '' if c['count'] == 1 else 's', esc(c['source_label']), 'is' if c['count'] == 1 else 'are', esc(c['target_label']),
            ('<button class="small primary" data-vault-copy=\'%s\'>Copy to %s</button>' % (esc(json.dumps({'source': c['source'], 'target': c['target']})), esc(c['target_label']))) if can else '')
            for c in copies)
        # 0.57.5: started here; a page opens on the computer (worker 1.8.1). The terminal command is no longer the way in.
        buttons = ' '.join('<button class="primary" data-vault-open="import/%s"%s>Import on %s</button>' % (
            esc(m['name']), '' if m.get('online') else ' disabled title="offline"', esc(m['label'])) for m in paired) if can else ''
        how = ('<section class="card wide"><h2>Import your passwords</h2><p class="small">Bring your logins from Chrome, Apple Passwords, Firefox, 1Password, '
               'Bitwarden, LastPass, Dashlane, Proton Pass, NordPass, Keeper or KeePassXC. First export them from that app as a file on the computer. '
               'Then press Import below: a page opens on that computer to choose the file and tick the logins. '
               'The file is read on the computer only; this server receives sealed copies. You approve the whole import once, here, with your passkey. '
               'Banks and payment sites are skipped. The page offers to delete the export file afterwards.</p>%s</section>') % (
            ('<p class="actions">%s</p>' % buttons) if buttons else '') if paired else ''
        # 0.57.7: logins reach every paired computer by themselves; this card shows only while some have not arrived, and its button is
        # the way around a computer whose pairing approval the server no longer has.
        return how + (('<section class="card wide"><h2>Logins still on their way to another computer</h2><ul class="plain">%s</ul><p class="sub">Every paired computer gets every '
                       'saved login by itself: the computer that has them seals them for the other one as soon as both are on (browser helper 1.8.2 or later). '
                       'If they do not arrive, the button does the same with one approval of your passkey.</p></section>') % copy if copy else '')

    # ---------------------------------------------------------------- pages
    def vault_attention_li(self):
        try:
            waiting = self.signin_vault.waiting()
        except Exception:
            return ''
        return ''.join('<li><a href="%s/vault/approve/%s"><b>%s</b>: %s</a> <span class="sub">on your %s</span></li>' % (
            D().ROOT, esc(w['id']), {'needs_code': 'Enter the code', 'needs_choice': 'Choose where the code goes', 'needs_ok': 'Confirm the next screen'}.get(w['state'], 'Approve the sign-in'), esc(w['label']), esc(w['machine_label'])) for w in waiting)

    def page_vault(self, sid):
        v = self.signin_vault
        v.publish_owner()
        can = self.vault_can_act(sid)
        machines, logins = v.machines(), v.entries()
        paired = [m for m in machines if m['state'] == 'paired']
        need = '' if can else '<p class="msg warn">Changing the vault needs a passkey sign-in. <a href="%s/signin?next=/vault">Sign in with a passkey</a>.</p>' % D().ROOT
        waiting = ''.join('<li><a class="button" href="%s/vault/approve/%s">%s</a> %s on your %s</li>' % (
            D().ROOT, esc(w['id']), {'needs_code': 'Enter the code', 'needs_choice': 'Choose where the code goes', 'needs_ok': 'Confirm the next screen'}.get(w['state'], 'Review and approve'), esc(w['label']), esc(w['machine_label'])) for w in v.waiting())
        rows = []
        for m in machines:
            chip = {'paired': A.chip('paired', 'ok'), 'passkeys_changed': A.chip('pair again', 'warn'), 'not_paired': A.chip('not paired', '')}[m['state']]
            extra = ''
            if m['state'] in ('paired', 'passkeys_changed'):
                extra += '<div class="sub">Pairing code <code>%s</code>%s</div>' % (esc(m['code']), (' · your passkeys changed since this machine was paired; pair it again so it trusts the current ones'
                                                                                           + (' <button class="small primary" data-vault-open="pair/%s">Pair again</button>' % esc(m['name']) if can and m.get('online') else ''))
                                                                                          if m['state'] == 'passkeys_changed' else '')
            if m.get('waiting'):
                extra += ('<div class="msg warn">Waiting to pair. The machine shows a code; it must be exactly <code class="code-big">%s</code>.%s</div>' % (
                    esc(m['waiting']['code']), (' <button class="primary" data-vault-pair="%s">Same code: approve</button>' % esc(m['name'])) if can else ''))
            elif m['state'] == 'not_paired':
                extra += ('<div class="sub">%s</div>' % (('<button class="small primary" data-vault-open="pair/%s">Pair</button> A page opens on that computer with a code to compare.' % esc(m['name']))
                          if can and m.get('online') else 'Turn it on and sign in to the dashboard with your passkey to pair it.'))
            if m.get('passkey_offer'):
                o = m['passkey_offer']
                # 0.59.4: a "Sign in with Google" login says so, and names every address the owner is about to approve.
                if o.get('google'):
                    what = '<b>New Google login:</b> %s <span class="sub">(%s)</span>, sign-in page <code class="wrap">%s</code>. %s<span>It presses the site\'s Google button and picks the Google account saved on that machine; nothing is typed.</span> ' % (
                        esc(o['label']), esc(o['site']), esc(o['login_url']),
                        '<span>It may also open on</span> %s. ' % ' '.join('<code class="wrap">%s</code>' % esc(a) for a in o['also']) if o.get('also') else '')
                else:
                    what = '<b>New passkey login:</b> %s <span class="sub">(%s)</span> for <code>%s</code>, sign-in page <code class="wrap">%s</code>. ' % (
                        esc(o['label']), esc(o['site']), esc(o['rp_id']), esc(o['login_url']))
                extra += '<div class="msg warn" id="pk-offer-%s">%sThe machine shows a code; it must be exactly <code class="code-big">%s</code>.%s</div>' % (
                    esc(m['name']), what, esc(o['code']),
                    (' <span class="actions"><button class="primary" data-vault-passkey="%s">Same code: approve</button>'
                     ' <button class="danger" data-vault-passkey-decline="%s">Decline</button></span>' % (esc(m['name']), esc(m['name']))) if can else '')
            if m.get('import_offer'):                          # 0.57.4
                extra += self.vault_import_block(m['import_offer'], can)
            remove = ('<button class="small danger" data-post="/vault/machines/remove" data-body=\'{"machine":"%s"}\' data-confirm="Remove this machine from the vault? Its sealed copies are deleted here.">Remove</button>' % esc(m['name'])) if can and m['state'] != 'not_paired' else ''
            rows.append('<li><div><b>%s</b> %s %s<div class="sub">%s · worker %s</div>%s</div>%s</li>' % (
                esc(m['label']), chip, '' if m['online'] else A.chip('offline', 'warn'), esc(m['name']), esc(m['worker'] or '?'), extra, remove))
        machines_html = ('<ul class="plain rows vault">%s</ul>' % ''.join(rows)) if rows else '<p class="empty">No home machine has checked in yet. Install the browser worker on your Mac or PC first.</p>'
        lrows = []
        for e in logins:
            missing = [m['label'] for m in paired if m['name'] not in e['machines']]
            pk = e['mode'] == 'passkey'
            if pk:
                missing = []                                   # a site passkey lives on the one machine that made it
            mv = e.get('map') or {}
            how = ''
            if mv:
                how = '<div class="sub">Sign-in: %s%s%s</div>' % (esc(mv.get('text') or ''), (' · ' + esc(mv['notes'])) if mv.get('notes') else '',
                                                                 ' · <b>will be read again</b>' if mv.get('state') == 'stale' else '')
            for name, value in (e.get('extras') or {}).items():
                how += '<div class="sub">%s: <b>%s</b>%s</div>' % (esc(name.replace('_', ' ')), esc(value), (
                    ' <button class="small" data-post="/vault/extras/set" data-body=\'%s\'>Clear</button>' % esc(json.dumps({'site': e['site'], 'name': name, 'value': ''}))) if can else '')
            if e.get('secret_names'):
                how += '<div class="sub">Sealed extra fields: %s</div>' % esc(', '.join(n.replace('_', ' ') for n in e['secret_names']))
            if mv and can:
                how += '<div><button class="small" data-post="/vault/maps/stale" data-body=\'%s\'>Read the sign-in page again</button></div>' % esc(json.dumps({'site': e['site']}))
            lrows.append(('<li><div><b>%s</b> <span class="sub">%s</span> %s%s<div class="sub">%s · on %s%s</div>' % (
                esc(e['label']), esc(e['site']), '<span class="chip ok">Sign in with Google</span>' if e.get('google')
                else A.chip('passkey for %s' % e.get('rp_id', '') if pk else 'asks phone each time' if e['mode'] == 'ask' else 'password sealed', 'ok' if pk else ''),
                (' ' + A.chip('locked', 'bad')) if e['locked'] else '', esc(', '.join(e['origins'] + [a for a in e.get('also') or [] if a not in e['origins']])), esc(', '.join(e['machines']) or 'no machine'),
                # 0.57.7: every paired computer gets every saved login by itself (signin_vault_import.share); there is no per-login
                # "Add to all machines" any more. Until it has arrived the line says so.
                (' · <b>not on %s yet</b> (it is carried there by itself when both computers are on)' % esc(', '.join(missing))) if missing else '')) + how + '</div>' + (
                ('<button class="small danger" data-post="/vault/entries/remove" data-body=\'{"id":"%s"}\' data-confirm="%s">Remove</button>' % (
                    esc(e['id']), 'Remove this Google login? The machine forgets it; nothing changes on the site.' if e.get('google') else 'Remove this passkey login? The machine deletes its key; also delete the passkey on the site.' if pk else 'Remove this login and its sealed copies?')) if can else '') + '</li>')
        logins_html = ('<ul class="plain rows vault">%s</ul>' % ''.join(lrows)) if lrows else '<p class="empty">No login saved yet.</p>'
        add = ''
        if can and paired:
            keys = json.dumps([{'name': m['name'], 'label': m['label'], 'key': m['public_key']} for m in paired])
            add = ('<section class="card wide"><h2>Add login</h2><p class="small">Let your iPhone fill the user ID and password. They are sealed on this phone for %s before anything is sent; '
                   'this server stores only the sealed copy and cannot read it. Saving a name again replaces it.</p>'
                   '<p class="small" id="va-passkey-tip"><b>Sign in with a passkey instead (Uber Eats, Amazon, Walmart)?</b> There is no password to save. At the Mac, run '
                   '<span class="tg">python3 ~/Procurator/browser/browser_worker.py vault-passkey add NAME SIGN-IN-ADDRESS</span>: you sign in there once, click the site\'s '
                   '"Create a passkey", and approve the new passkey login here.</p>'
                   '<p class="small" id="va-google-tip"><b>Do you enter the site with "Continue with Google"?</b> There is nothing to type or save. On the computer, run '
                   '<span class="tg">python3 ~/Procurator/browser/browser_worker.py vault-google add NAME SIGN-IN-ADDRESS --account YOUR-GOOGLE-ADDRESS</span> and approve the new login here. '
                   'That computer\'s PROCURATOR browser must be signed in to Google.</p>'
                   '<p class="small" id="va-tip"><b>Pick the right login:</b> your iPhone first offers the login for this dashboard. Tap User ID, then <b>Passwords</b> (the key), '
                   'search for the website you are saving and pick its login. Check that both boxes filled.</p>'
                   '<form id="vault-add" data-machines="%s" autocomplete="on">'
                   '<label for="va-site">Short name (the assistant uses this)</label><input id="va-site" name="site" type="text" required pattern="[a-z0-9][a-z0-9-]{1,29}" placeholder="benefits" autocapitalize="none" autocomplete="off">'
                   '<label for="va-label">Label you will see when approving</label><input id="va-label" name="label" type="text" maxlength="60" placeholder="Benefits portal" autocomplete="off">'
                   '<label for="va-url">Sign-in page address</label><input id="va-url" name="url" type="url" required placeholder="https://www.example.com/login" class="grow" autocapitalize="none" autocomplete="off">'
                   '<label for="va-more">Other addresses the sign-in passes through (optional, up to two, separated by spaces)</label><input id="va-more" name="more" type="text" placeholder="https://login.example.com" class="grow" autocapitalize="none" autocomplete="off">'
                   '<label for="va-user">User ID</label><input id="va-user" name="username" type="text" autocomplete="username" autocapitalize="none" spellcheck="false">'
                   '<label for="va-pass">Password</label><input id="va-pass" name="password" type="password" autocomplete="current-password" spellcheck="false">'
                   '<details id="va-extras"><summary>Private extra fields this website asks for (a PIN, a date of birth...): sealed like the password</summary>'
                   '<p class="small">Name it the way the vault asked (for example <code>pin</code>). Plain ones, like an institution, you can simply tell the assistant.</p>'
                   '<label for="va-x1n">Field name</label><input id="va-x1n" type="text" pattern="[a-z0-9_]{1,30}" autocapitalize="none" autocomplete="off">'
                   '<label for="va-x1v">Value</label><input id="va-x1v" type="password" autocomplete="off" spellcheck="false">'
                   '<label for="va-x2n">Field name</label><input id="va-x2n" type="text" pattern="[a-z0-9_]{1,30}" autocapitalize="none" autocomplete="off">'
                   '<label for="va-x2v">Value</label><input id="va-x2v" type="password" autocomplete="off" spellcheck="false"></details>'
                   '<label class="check"><input id="va-nouser" type="checkbox"> This website asks for a password only (no user ID)</label>'
                   '<label class="check"><input id="va-ask" type="checkbox"> Ask my phone every time (do not save the password)</label>'
                   '<div class="actions"><button class="primary" type="submit">Seal and save</button></div><p id="vault-msg" class="msg" role="status" aria-live="polite" hidden></p></form></section>') % (
                esc(' and '.join(m['label'] for m in paired)), esc(keys))
        elif can:
            add = '<section class="card wide"><h2>Add login</h2><p class="empty">Pair a machine first. A login is sealed for the machines that are paired when you save it.</p></section>'
        audit = ''.join('<tr><td class="small">%s</td><td>%s</td><td>%s</td><td>%s</td><td class="small">%s</td></tr>' % (
            esc(D().when(a['at'])), esc(a['event'].replace('_', ' ')), esc(a['site'] or '—'), esc(a['machine'] or '—'), esc(' · '.join(x for x in (a['origin'], a['detail'], a['task']) if x))) for a in v.audit())
        return ('<div class="grid">%s%s<p id="vault-page-msg" class="msg wide" role="status" aria-live="polite" hidden></p>'
                '<section class="card wide"><h2>Machines</h2><p class="small">A machine can open a saved login only after you approve the sign-in with your passkey, and it checks that approval itself.</p>%s</section>'
                '<section class="card wide"><h2>Saved logins</h2>%s</section>%s%s'
                '<section class="card wide"><h2>Vault activity</h2>%s<p class="sub">No password, code, user ID or sealed data is ever logged.</p></section>'
                '<section class="card wide"><h2>What this protects, and what it does not</h2><p class="small">The assistant never sees a password and cannot have one typed without your Face ID. '
                'This server stores only sealed data. Limit: this page is served by the server, so if the server itself were taken over, a password you enter here during that time could be captured. '
                'Logins already saved stay sealed.</p></section></div>') % (
            need, ('<section class="card wide attention"><h2>Waiting for you</h2><ul class="plain">%s</ul></section>' % waiting) if waiting else '',
            machines_html, logins_html, self.vault_import_cards(can, paired), add, ('<table><tr><th>When</th><th>Event</th><th>Login</th><th>Machine</th><th>Details</th></tr>%s</table>' % audit) if audit else '<p class="empty">Nothing yet.</p>')

    def page_vault_approve(self, rid, sid):
        try:
            r = self.signin_vault.view(rid)
        except ValueError:
            return '<section class="card"><p class="empty">No such sign-in request.</p></section>'
        can = self.vault_can_act(sid)
        if r['point'] and r['state'] in ('waiting_owner', 'needs_ok', 'needs_code') + DPT.WORKING:
            return DPT.page(r, self.signin_vault.point.view(rid), can, D().ROOT)
        left = max(0, int((r['expires'] or 0) - self.now()))
        data = esc(json.dumps({k: r[k] for k in ('id', 'entry', 'machine', 'machine_key', 'mode', 'state')}))
        tip = self.signin_vault.advice(r) if r['state'] in ('failed', 'refused') else None     # 0.45.2: what to do next, when the reason is known
        final = {'signed_in': ('ok', 'Signed in on your %s.' % r['machine_label']), 'failed': ('bad', tip or 'The site did not accept the sign-in. %s' % r['reason']),
                 'refused': ('bad', tip or 'Your %s refused to type this login: %s' % (r['machine_label'], r['reason'])), 'expired': ('warn', 'This request expired. Nothing more was typed.' if r['point'] else 'This request expired. Nothing was typed.'),
                 'declined': ('warn', 'You stopped this request. Nothing more was typed.' if r['point'] else 'You declined this request. Nothing was typed.'), 'filling': ('', 'Signing in…'), 'preparing': ('', 'Preparing…'),
                 'second_step': ('ok', r.get('message') or 'The site took the password and shows one more screen. The assistant finishes it with you in the chat.')}.get(r['state'])
        pk = r['mode'] == 'passkey'
        body = ('<div class="kv"><b>Login</b><span>%s <span class="sub">(%s)</span></span><b>%s</b><span><code class="wrap">%s</code></span><b>Machine</b><span>%s</span>'
                '<b>Asked for by</b><span>%s</span><b>%s</b><span>%s</span></div>') % (
            esc(r['label']), esc(r['site']), 'Signs in on' if pk else 'Will be typed on', esc(r['origin'] or '—'), esc(r['machine_label']),
            esc(r['task']) if r['task'] else '<span class="sub">the assistant gave no reason</span>', 'Google' if r.get('google') else 'Passkey' if pk else 'Password',
            'presses the site\'s Google button and picks the Google account saved with this login; nothing is typed' if r.get('google')
            else ('the %s\'s own passkey for <code>%s</code>; kept on that machine only, used once after you approve' % (esc(r['machine_label']), esc(r['rp_id']))) if pk
            else 'you enter it below for this one sign-in' if r['mode'] == 'ask' else 'sealed; opened only on that machine after you approve')
        if r.get('unsaved') and not pk:
            # 0.59.4: a sign-in on the open page, on an address that is not saved with this login (the machine's "any address" switch is on).
            body += ('<div class="msg bad" role="alert"><b>This address is not saved with this login.</b> The page that is open on your %s is on '
                     '<code class="wrap">%s</code>. If you approve, the saved password is typed there. Approve only if that is the website you mean: '
                     'read the address letter by letter, because a look-alike address would get the real password.</div>') % (esc(r['machine_label']), esc(r['unsaved']))
        elif r.get('here') and not pk:
            body += '<div class="sub">On the page that is open in that browser now (the saved sign-in address was not loaded again).</div>'
        if r.get('fills'):
            body += '<div class="kv">' + ''.join('<b>Also fills</b><span>%s: <b>%s</b>%s</span>' % (esc(f['label']), esc(f['value']),
                    (' <span class="sub">(you said "%s")</span>' % esc(f['said'])) if f.get('said') else '') for f in r['fills']) + '</div>'
        if r.get('sealed_extras'):
            body += '<div class="kv"><b>Also types</b><span>%s (sealed, like the password)</span></div>' % esc(', '.join(r['sealed_extras']))
        if r.get('map_text'):
            body += '<p class="sub">How it signs in: %s</p>' % esc(r['map_text'])
        final = final if r['state'] != 'consulting' else ('', r.get('message') or 'Approved. Working through one more screen…')
        controls = ''
        if r['state'] == 'waiting_owner' and r.get('step') == 'check':
            # 1.6.1 (ALDI): a box only a person may tick holds the site's sign-in button.
            body += ('<p class="msg warn">%s shows an "I am human" box. Tick it in the PROCURATOR browser window on your %s first (at the computer or by '
                     'remote desktop), then approve. The vault never ticks it.</p>') % (esc(r['label']), esc(r['machine_label']))
        if final:
            controls = '<p class="msg %s" role="status">%s</p>' % (final[0], esc(final[1]))
        elif not can:
            controls = '<p class="msg warn">Approving needs a passkey sign-in. <a href="%s/signin?next=/vault/approve/%s">Sign in with a passkey</a>.</p>' % (D().ROOT, esc(r['id']))
        else:
            ask = ('<p class="small">Your iPhone first offers this dashboard\'s own login: tap User ID, then <b>Passwords</b>, and pick the login for %s.</p>' % esc(r['label'])
                   + '<label for="vo-user">User ID</label><input id="vo-user" type="text" autocomplete="username" autocapitalize="none" spellcheck="false">'
                   '<label for="vo-pass">Password</label><input id="vo-pass" type="password" autocomplete="current-password" spellcheck="false">') if r['mode'] == 'ask' else ''
            controls = ('<form id="vault-approve-form"%s>%s<p class="sub">%s</p><div class="actions"><button class="primary" type="submit" id="vault-approve-btn">Approve with passkey</button>'
                        '<button class="danger" type="button" id="vault-decline-btn">Decline</button></div></form>'
                        '<form id="vault-code-form"%s><label for="vc-code">One-time code from the site</label><input id="vc-code" type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="12">'
                        '<div class="actions"><button class="primary" type="submit">Send code</button></div></form>'
                        '<div id="vault-choice"%s><p class="sub" id="vch-q">Where should the site send your one-time code?</p><div class="actions" id="vch-ways">%s</div></div>') % (
                ' hidden' if r['state'] in ('needs_code', 'needs_choice') else '', ask,
                'Check the address above. Approve only if you asked for this.%s' % ((' About %d s left.' % left) if left else ''),
                '' if r['state'] == 'needs_code' else ' hidden',
                '' if r['state'] == 'needs_choice' else ' hidden',
                ''.join('<button class="primary" type="button" data-choice="%s">%s</button>' % (esc(w['id']), esc(w['label'])) for w in (r.get('choices') or [])))
        return ('<section class="card wide" id="vault-approve" data-request="%s"><h2>Sign-in request</h2>%s<p id="vault-msg" class="msg" role="status" aria-live="polite" tabindex="-1" hidden></p>%s'
                '<p class="sub"><a href="%s/vault">Vault</a></p></section>') % (data, body, controls, D().ROOT)


CSS = '''
ul.vault li{justify-content:space-between;align-items:flex-start}ul.vault li>div{flex:1 1 220px;min-width:0}
code.code-big{font-size:16px;font-weight:700;letter-spacing:.04em}
#vault-add input[type=text],#vault-add input[type=url],#vault-add input[type=password],#vault-approve input[type=text],#vault-approve input[type=password]{width:100%;font:inherit;padding:8px 10px;border:1px solid var(--line);border-radius:9px;background:var(--bg);color:var(--fg)}
label.check{display:flex;gap:8px;align-items:center;color:var(--fg);font-size:14px;margin-top:10px}
'''

JS = r'''
(function(){
// 0.45.0 sign-in vault: sealing in the browser, pairing approval, sign-in approval. A password or code leaves this page only sealed.
const csrf=document.querySelector('meta[name=csrf]')?.content||'';
const base='/assistant/dashboard';
const $=(s,r)=>(r||document).querySelector(s);
const enc=s=>new TextEncoder().encode(s);
const b2u=b=>btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
const u2b=s=>Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')+'==='.slice((s.length+3)%4)),c=>c.charCodeAt(0));
const hex=n=>{const a=new Uint8Array(n);crypto.getRandomValues(a);return [...a].map(x=>x.toString(16).padStart(2,'0')).join('');};
function say(el,t,k){if(!el)return;el.textContent=t;el.className='msg '+(k||'');el.hidden=!t;if(t&&el.focus&&k==='bad')el.focus();}
async function post(path,body){
 let r;try{r=await fetch(base+'/api'+path,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-Procurator-CSRF':csrf},body:JSON.stringify(body)});}
 catch{throw new Error('No answer from the server (connection lost). Nothing was sent twice; try again.');}
 let j={};try{j=await r.json();}catch{}
 if(r.status===401)throw new Error('You are signed out. Sign in again with your passkey.');
 if(!r.ok||j.ok===false)throw new Error(j.error||('Request failed ('+r.status+')'));
 return j;}
const canon=o=>JSON.stringify(Object.fromEntries(Object.keys(o).sort().map(k=>[k,o[k]])));
// Seal `data` for one machine: one-time ECDH key, HKDF-SHA-256 (salt = both public keys), AES-256-GCM with the purpose as AAD.
async function seal(machineKey,aad,data){
 const mk=u2b(machineKey);
 const pub=await crypto.subtle.importKey('raw',mk,{name:'ECDH',namedCurve:'P-256'},false,[]);
 const eph=await crypto.subtle.generateKey({name:'ECDH',namedCurve:'P-256'},true,['deriveBits']);
 const ephRaw=new Uint8Array(await crypto.subtle.exportKey('raw',eph.publicKey));
 const shared=await crypto.subtle.deriveBits({name:'ECDH',public:pub},eph.privateKey,256);
 const salt=new Uint8Array(ephRaw.length+mk.length);salt.set(ephRaw);salt.set(mk,ephRaw.length);
 const hk=await crypto.subtle.importKey('raw',shared,'HKDF',false,['deriveKey']);
 const key=await crypto.subtle.deriveKey({name:'HKDF',hash:'SHA-256',salt,info:enc('procurator-vault-v1')},hk,{name:'AES-GCM',length:256},false,['encrypt']);
 const iv=crypto.getRandomValues(new Uint8Array(12));
 const ct=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:enc(canon(aad))},key,enc(JSON.stringify(data)));
 return JSON.stringify({v:1,eph:b2u(ephRaw),iv:b2u(iv),ct:b2u(ct),aad});}
window.__procuratorVaultSeal=seal;   // the browser test battery seals with the page's own code
// 0.57.4: the Machines page's join buttons (dashboard_setup.JS) and the Phone page's (dashboard_phone.JS) use these. 0.59.0: set here, before
// anything below can return: it stood on the last line, which only a page with a sign-in to approve (#vault-approve) ever reached.
window.procuratorVault={post,pubGet,asResp};
function pubGet(o){const p=o.publicKey;return{publicKey:{...p,challenge:u2b(p.challenge),allowCredentials:(p.allowCredentials||[]).map(c=>({...c,id:u2b(c.id)}))}};}
function asResp(c){const r=c.response;return{credential_id:b2u(c.rawId),response:{clientDataJSON:b2u(r.clientDataJSON),authenticatorData:b2u(r.authenticatorData),signature:b2u(r.signature),userHandle:r.userHandle?b2u(r.userHandle):undefined}};}
const originOf=u=>{const x=new URL(u);if(x.protocol!=='https:'&&!/^(127\.0\.0\.1|localhost)$/.test(x.hostname))throw new Error('Addresses must start with https://');return x.origin;};

// ---- pairing: the owner compared the code on the machine with the one shown here
// ---- 0.57.4: approve or decline a password import; copy logins to another computer
document.addEventListener('click',async e=>{const b=e.target.closest('button[data-vault-import],button[data-vault-import-decline],button[data-vault-copy]');if(!b||b.disabled)return;b.disabled=true;const out=$('#vault-page-msg');
 try{let j;
  if(b.dataset.vaultImportDecline){j=await post('/vault/import/'+b.dataset.vaultImportDecline+'/decline',{});}
  else if(b.dataset.vaultImport){const m=b.dataset.vaultImport;const o=await post('/vault/import/'+m+'/begin',{});const c=await navigator.credentials.get(pubGet(o));
   j=await post('/vault/import/'+m+'/finish',{ceremony:o.ceremony,...asResp(c)});}
  else{const p=JSON.parse(b.dataset.vaultCopy);say(out,'Copying… the computer opens and seals each login (up to a minute).','');const o=await post('/vault/copy/begin',p);
   const c=await navigator.credentials.get(pubGet(o));j=await post('/vault/copy/finish',{...p,ceremony:o.ceremony,...asResp(c)});}
  say(out,j.message,'ok');setTimeout(()=>location.reload(),2500);}
 catch(err){say(out,err.message,'bad');b.disabled=false;}});
// 0.57.5: Import on / Pair: the computer opens a page itself (no terminal)
document.addEventListener('click',async e=>{const b=e.target.closest('button[data-vault-open]');if(!b||b.disabled)return;b.disabled=true;const out=$('#vault-page-msg');
 try{say(out,'Asking the computer to open the page…','');const j=await post('/vault/'+b.dataset.vaultOpen+'/open',{});say(out,j.message,'ok');
  // wait here for what the computer sends (the import to approve, or the pairing code), then show it
  const [kind,name]=b.dataset.vaultOpen.split('/'),until=Date.now()+20*60000;
  const wait=async()=>{if(Date.now()>until)return;try{const r=await fetch(base+'/api/vault',{credentials:'same-origin',cache:'no-store'});const v=await r.json();
   const m=(v.machines||[]).find(x=>x.name===name);if(m&&(kind==='import'?m.import_offer:m.waiting)){location.reload();return;}}catch(e){}setTimeout(wait,4000);};setTimeout(wait,4000);}
 catch(err){say(out,err.message,'bad');b.disabled=false;}});
// imports approved and still being sealed: ask the server to save what arrived, every 3 s, until finished
for(const el of document.querySelectorAll('[data-vault-import-progress]')){const m=el.dataset.vaultImportProgress;
 const tick=async()=>{try{const j=await post('/vault/import/'+m+'/status',{});el.textContent='Approved. Saved '+j.saved+' of '+j.total+(j.errors&&j.errors.length?' · not saved: '+j.errors.join('; '):'')+(j.error?' · '+j.error:'')+'.';
  // 0.60.0: finished: the page is drawn again, so the saved logins are listed (the owner had to reload it himself). Only when more was saved
  // than this page was drawn with, so it happens once.
  if(!j.finished)setTimeout(tick,3000);else if(j.saved>Number(el.dataset.saved)&&!j.error)setTimeout(()=>location.reload(),2500);}catch(e){setTimeout(tick,6000);}};tick();}
document.addEventListener('click',async e=>{const b=e.target.closest('button[data-vault-pair]');if(!b||b.disabled)return;b.disabled=true;const out=$('#vault-page-msg');
 try{const machine=b.dataset.vaultPair;const o=await post('/vault/pair/begin',{machine});const c=await navigator.credentials.get(pubGet(o));
  const j=await post('/vault/pair/finish',{machine,ceremony:o.ceremony,...asResp(c)});say(out,j.message,'ok');setTimeout(()=>location.reload(),2500);}
 catch(err){say(out,(window.__procuratorPasskeyError||(e=>e.message))(err),'bad');b.disabled=false;}});

// ---- 0.46.0: a site passkey made at a machine; the owner compared the codes
document.addEventListener('click',async e=>{const b=e.target.closest('button[data-vault-passkey],button[data-vault-passkey-decline]');if(!b||b.disabled)return;
 b.disabled=true;const out=$('#vault-page-msg');
 try{let j;
  if(b.dataset.vaultPasskeyDecline){j=await post('/vault/passkey/decline',{machine:b.dataset.vaultPasskeyDecline});say(out,j.message,'warn');}
  else{const machine=b.dataset.vaultPasskey;const o=await post('/vault/passkey/begin',{machine});const c=await navigator.credentials.get(pubGet(o));
   j=await post('/vault/passkey/finish',{machine,ceremony:o.ceremony,...asResp(c)});say(out,j.message,'ok');}
  setTimeout(()=>location.reload(),2500);}
 catch(err){say(out,(window.__procuratorPasskeyError||(e=>e.message))(err),'bad');b.disabled=false;}});

// ---- 0.51.14: "Add to all machines" fills the form with a saved login's name and addresses (never a password)
document.addEventListener('click',e=>{const b=e.target.closest('button[data-vault-refill]');if(!b)return;e.preventDefault();
 let d={};try{d=JSON.parse(b.dataset.vaultRefill)}catch(_){return}
 const set=(id,v)=>{const el=$(id);if(el)el.value=v||''};set('#va-site',d.site);set('#va-label',d.label);set('#va-url',d.url);set('#va-more',d.more);
 const f=$('#vault-add');if(f){f.scrollIntoView({behavior:'smooth',block:'start'});const m=$('#vault-msg');if(m){m.hidden=false;m.className='msg';
  m.textContent='Now let your iPhone fill the user ID and password for '+(d.label||d.site)+', then tap Seal and save. It replaces the old copy and is sealed for every paired machine.'}
  setTimeout(()=>{const u=$('#va-user');if(u)u.focus()},400)}});

// ---- add a login: sealed here for every paired machine, then sent
const add=$('#vault-add');
if(add)add.addEventListener('submit',async e=>{e.preventDefault();if(add.dataset.busy)return;const out=$('#vault-msg'),btn=$('button[type=submit]',add);
 const pass=$('#va-pass'),user=$('#va-user'),ask=$('#va-ask').checked;
 try{
  const site=$('#va-site').value.trim().toLowerCase(),login_url=$('#va-url').value.trim();
  const origins=[...new Set([originOf(login_url),...$('#va-more').value.split(/\s+/).filter(Boolean).map(originOf)])];
  if(origins.length>3)throw new Error('At most three addresses.');
  if(!ask&&!pass.value)throw new Error('Fill the password (your iPhone can do it), or tick "Ask my phone every time".');
  const nouser=$('#va-nouser').checked,uid=user.value.trim();
  if(!ask&&!uid&&!nouser)throw new Error('Fill the User ID too: tap it, then Passwords, and pick this website\'s login. If the website asks for a password only, tick that box.');
  add.dataset.busy='1';btn.disabled=true;say(out,'Sealing on this device…','');
  const id=hex(8),machines=JSON.parse(add.dataset.machines),sealed={},extras={};
  for(const k of ['1','2']){const n=$('#va-x'+k+'n'),v=$('#va-x'+k+'v');if(!n||!n.value.trim())continue;
   if(!/^[a-z0-9_]{1,30}$/.test(n.value.trim()))throw new Error('Extra field names: lowercase letters, digits and _ (for example pin).');
   if(!v.value)throw new Error('Fill the value of the extra field '+n.value.trim()+'.');extras[n.value.trim()]=v.value;}
  if(ask&&Object.keys(extras).length)throw new Error('Private extra fields need a saved login (untick "Ask my phone every time").');
  for(const m of machines)sealed[m.name]=await seal(m.key,{v:1,kind:ask?'meta':'login',entry:id,machine:m.name},
    {v:1,site,origins,login_url,...(ask?{}:{username:nouser?'':uid,password:pass.value,...(nouser?{no_user:true}:{}),...(Object.keys(extras).length?{extras}:{})})});
  const j=await post('/vault/entries',{id,site,label:$('#va-label').value.trim(),login_url,origins,mode:ask?'ask':'stored',sealed,secret_names:Object.keys(extras)});
  pass.value='';user.value='';for(const k of ['1','2']){const v=$('#va-x'+k+'v');if(v)v.value='';}
  say(out,j.message,'ok');setTimeout(()=>location.reload(),1800);
 }catch(err){say(out,err.message,'bad');}
 finally{delete add.dataset.busy;btn.disabled=false;}});

// ---- approve one sign-in
const box=$('#vault-approve');if(!box)return;
const R=JSON.parse(box.dataset.request),msg=$('#vault-msg'),form=$('#vault-approve-form'),codeForm=$('#vault-code-form');
// 0.51.17: the site asks where to send its code: the site's own choices as buttons; one tap sends the choice once.
const chBox=$('#vault-choice');
function showChoices(list){if(!chBox)return;const ways=$('#vch-ways');ways.innerHTML='';for(const w of list||[]){const b=document.createElement('button');b.className='primary';b.type='button';b.dataset.choice=w.id;b.textContent=w.label;ways.appendChild(b);}chBox.hidden=false;}
if(chBox)chBox.addEventListener('click',async e=>{const b=e.target.closest('button[data-choice]');if(!b||busy)return;busy=true;for(const x of chBox.querySelectorAll('button'))x.disabled=true;
 say(msg,'Asking the site to send the code by: '+b.textContent+'…','');
 try{const j=await post('/vault/requests/'+R.id+'/choose',{choice:b.dataset.choice});chBox.hidden=true;done(j);}
 catch(err){say(msg,err.message,'bad');for(const x of chBox.querySelectorAll('button'))x.disabled=false;}finally{busy=false;}});
function done(j){
 if(j.state==='needs_choice'){say(msg,j.message||'Choose where the site sends your code.','warn');if(form)form.hidden=true;if(codeForm)codeForm.hidden=true;showChoices(j.choices);return;}
 // 0.51.6: after the password the site showed one more screen and the vault is working through it: follow it here.
 if(j.state==='second_step'){say(msg,j.message||'The site shows one more screen. The assistant finishes it with you in the chat.','ok');if(form)form.hidden=true;if(codeForm)codeForm.hidden=true;return;}
 if(j.state==='consulting'){say(msg,j.message||'Working through one more screen…','');if(form)form.hidden=true;
  let n=0;const tick=async()=>{n++;try{const v=(await (await fetch(base+'/api/vault/requests/'+R.id,{credentials:'same-origin'})).json()).request;
   if(v&&v.state!=='consulting'){done({state:v.state,reason:v.reason,message:v.message||'',choices:v.choices||[]});return;}}catch(e){}
   if(n<60)setTimeout(tick,2000);};setTimeout(tick,2000);return;}
 say(msg,j.message+(j.reason&&j.state!=='signed_in'&&j.state!=='needs_code'?' ('+j.reason.replace(/_/g,' ')+')':''),j.state==='signed_in'?'ok':j.state==='needs_code'?'warn':'bad');
 if(form)form.hidden=true;if(codeForm)codeForm.hidden=j.state!=='needs_code';if(j.state==='needs_code')$('#vc-code').focus();}
let busy=false;
if(form)form.addEventListener('submit',async e=>{e.preventDefault();if(busy)return;busy=true;const btn=$('#vault-approve-btn');btn.disabled=true;
 const user=$('#vo-user'),pass=$('#vo-pass');
 try{
  let once;
  if(R.mode==='ask'){if(!pass.value)throw new Error('Fill the password (your iPhone can do it).');
   once=await seal(R.machine_key,{v:1,kind:'once',entry:R.entry,machine:R.machine,request:R.id},{username:user.value,password:pass.value});}
  const o=await post('/vault/requests/'+R.id+'/approve/begin',once?{once}:{});
  const c=await navigator.credentials.get(pubGet(o));
  if(pass){pass.value='';user.value='';}
  say(msg,'Approved. Signing in on your '+R.machine+'…','');
  done(await post('/vault/requests/'+R.id+'/approve',{ceremony:o.ceremony,...asResp(c)}));
 }catch(err){say(msg,(window.__procuratorPasskeyError||(e=>e.message))(err),'bad');btn.disabled=false;}
 finally{busy=false;}});
const dec=$('#vault-decline-btn');if(dec)dec.addEventListener('click',async()=>{if(busy)return;busy=true;dec.disabled=true;
 try{const j=await post('/vault/requests/'+R.id+'/decline',{});say(msg,j.message,'warn');if(form)form.hidden=true;}catch(err){say(msg,err.message,'bad');dec.disabled=false;}finally{busy=false;}});
if(codeForm)codeForm.addEventListener('submit',async e=>{e.preventDefault();if(busy)return;const code=$('#vc-code');if(!/^[A-Za-z0-9-]{1,12}$/.test(code.value.trim())){say(msg,'Enter the code exactly as you received it.','bad');return;}
 busy=true;const btn=$('button[type=submit]',codeForm);btn.disabled=true;
 try{const sealed=await seal(R.machine_key,{v:1,kind:'code',entry:R.entry,machine:R.machine,request:R.id},{code:code.value.trim()});code.value='';
  done(await post('/vault/requests/'+R.id+'/code',{sealed}));}
 catch(err){say(msg,err.message,'bad');}finally{busy=false;btn.disabled=false;}});
})();
'''


CSS += DPT.CSS      # 0.60.0: the approval page of a sign-in on a picture
JS += DPT.JS
