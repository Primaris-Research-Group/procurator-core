"""0.57.5: Settings › API keys and Settings › Your details for forms (owner facts). Both replace terminal scripts
(bin/set-web-key.sh, set-api-key.sh, connect-browserbase.py, connect-openai-voice.py, set-owner-fact.sh). Changing either
needs a passkey sign-in; saved values are never shown back."""
from html import escape as _esc

import api_keys
import vault as owner_vault


def esc(s):
    return _esc(str(s), quote=True)


class KeysViews:
    def keys_init(self, db_dir):
        self.api_keys = api_keys.Keys(self.setup_applier, state=db_dir)
        self.owner_facts = owner_vault.Vault(db_dir)

    def keys_api(self, method, parts, body, sid):
        if not parts or parts[0] not in ('keys', 'facts'):
            return None
        if method == 'GET':
            if parts == ['keys']:
                return self.api_keys.status()
            if parts == ['facts']:
                return {'keys': self.owner_facts.keys(), 'suggested': owner_vault.SUGGESTED}
            return None
        self.need_passkey(sid)
        try:
            if parts == ['keys', 'restart']:
                return self.api_keys.restart()
            if len(parts) == 2 and parts[0] == 'keys':
                return self.api_keys.save(parts[1], body.get('value'))
            if len(parts) == 3 and parts[0] == 'keys' and parts[2] == 'remove':
                return self.api_keys.remove(parts[1])
            if parts == ['facts', 'set']:
                key = str(body.get('key') or body.get('custom') or '').strip().lower()
                if key and not key.startswith('owner.'):
                    key = 'owner.' + key
                self.owner_facts.set(key, str(body.get('value') or ''))
                return {'message': 'Saved %s. The assistant can now fill it in on forms ({{%s}}); it never sees the value.' % (key, key)}
            if parts == ['facts', 'remove']:
                self.owner_facts.remove(str(body.get('key') or ''))
                return {'message': 'Removed.'}
        except api_keys.KeyError_ as e:
            raise ValueError(str(e))
        raise ValueError('Not found.')

    def keys_card(self, sid):
        st = self.api_keys.status()
        try:
            can = self.vault_can_act(sid)
        except Exception:
            can = False
        rows = []
        for k in st['keys']:
            state = ('<span class="chip ok">saved</span> <button class="small danger" data-post="/keys/%s/remove" data-confirm="Remove the %s key?">Remove</button>' % (esc(k['name']), esc(k['label']))
                     if k['saved'] else '<span class="chip">not set</span>') if can else ('<span class="chip ok">saved</span>' if k['saved'] else '<span class="chip">not set</span>')
            form = ('<form class="inline" data-post="/keys/%s" data-msg="#keys-msg"><input type="password" name="value" autocomplete="off" spellcheck="false" '
                    'aria-label="%s key" placeholder="paste the %s key" style="width:260px"><button class="primary">Check and save</button></form>' % (
                        esc(k['name']), esc(k['label']), esc(k['label']))) if can else ''
            rows.append('<li><b>%s</b> %s<div class="sub">For %s. Get it: %s.%s</div>%s</li>' % (
                esc(k['label']), state, esc(k['for']), esc(k['get']), ' The assistant reads it after a restart.' if k['restart'] else '', form))
        pend = st.get('restart_pending')
        restart = ('<div class="msg warn">New key%s waiting: %s. <button class="primary" data-post="/keys/restart" data-confirm="Restart the assistant now? It takes about 3 minutes and is refused during a phone call.">Restart the assistant</button></div>' % (
            '' if len(pend.get('keys', [])) == 1 else 's', esc(', '.join(pend.get('keys', []))))) if pend and can else ''
        need = '' if can else '<p class="msg warn">Adding or removing keys needs a passkey sign-in.</p>'
        return ('<section class="card wide" id="keys"><h2>API keys</h2><p class="small">Optional services. Each key is checked with its provider when that is free, '
                'saved only on this server, and never shown again. All optional: PROCURATOR works without them.</p>%s%s<ul class="plain">%s</ul>'
                '<p id="keys-msg" class="msg" role="status" aria-live="polite" hidden></p></section>') % (need, restart, ''.join(rows))

    def facts_card(self, sid):
        try:
            can = self.vault_can_act(sid)
        except Exception:
            can = False
        have = self.owner_facts.keys()
        opts = ''.join('<option value="%s">%s%s</option>' % (esc(k), esc(k), ' (saved)' if k in have else '') for k in owner_vault.SUGGESTED)
        saved = ''.join('<li><code>%s</code> %s</li>' % (esc(k), ('<button class="small danger" data-post="/facts/remove" data-body=\'{"key":"%s"}\'>Remove</button>' % esc(k)) if can else '')
                        for k in have) or '<li class="empty">none saved yet</li>'
        form = ('<form class="inline" data-post="/facts/set" data-msg="#facts-msg"><div><label>Detail</label><select name="key" aria-label="Which detail">%s</select></div>'
                '<div><label>Value</label><input type="text" name="value" autocomplete="off" aria-label="Value" style="width:220px"></div><button class="primary">Save</button></form>' % opts) if can else \
            '<p class="msg warn">Saving details needs a passkey sign-in.</p>'
        return ('<section class="card wide" id="facts"><h2>Your details for forms</h2><p class="small">Your phone number, address, date of birth or insurance member ID, for '
                'the forms the assistant fills in. The assistant sees only the names (it types {{owner.phone}}); the value is filled in by this server at the last step '
                'and hidden in everything it reads back. Card numbers, SSNs, passwords and codes are never stored.</p><ul class="plain">%s</ul>%s'
                '<p id="facts-msg" class="msg" role="status" aria-live="polite" hidden></p></section>') % (saved, form)
