"""Dashboard › Accounts and Settings › Connections: one Google card (0.60.0). It takes the owner from nothing to a working Google in
three steps on one page: the server's Google client (once per server), Connect, Test Google. It was a console script for the first step,
a bare "Connect" in a list for the second, and nothing at all for the third.

The client's secret is saved in the server's secrets folder (oauth_store.save_client) and is never shown again. Saving it and
disconnecting need a passkey sign-in, like every other key."""
import html

import google_api as G

APIS = ','.join(dict.fromkeys(api for _, api, _ in G.FEATURES.values()))
ENABLE = 'https://console.cloud.google.com/flows/enableapi?apiid=' + APIS


def esc(s):
    return html.escape(str(s), quote=True)


class GoogleViews:
    """Mixin for dashboard.Dashboard (uses broker, need_passkey and vault_can_act)."""

    def google_store(self):
        return self.broker.social_parts()['oauth']

    @staticmethod
    def google_return_address():
        import owner_config
        return owner_config.public_base().rstrip('/') + '/assistant/dashboard/oauth/callback'

    def google_api_views(self, method, parts, body, sid):
        if method != 'POST' or not parts or parts[0] != 'google':
            return None
        if parts == ['google', 'client']:
            self.need_passkey(sid)
            self.google_store().save_client('google', str(body.get('client_id') or ''), str(body.get('client_secret') or ''))
            return {'message': 'Saved. Now press Connect Google.'}
        if parts == ['google', 'test']:
            r = self.broker.call('google_test', {}, True)
            self._google_test = r
            bad = [c['name'] for c in r['checks'] if not c['ok']]
            return {'message': 'Google works: every check passed.' if not bad else 'Some Google checks did not pass; the card says why.'}
        return None

    def google_card(self, sid=None):
        try:
            return self._google_card(sid)
        except Exception as e:                   # never let this card break the page
            return '<section class="card wide"><h2>Google</h2><p class="msg bad">%s</p></section>' % esc(type(e).__name__)

    def _google_card(self, sid):
        store = self.google_store()
        st = self.broker.call('google_status', {}, True)
        can = '' if sid is None or self.vault_can_act(sid) else ' disabled'
        head = ('<section class="card wide" id="google"><h2>Google</h2><p class="sub">One sign-in turns on Calendar, Tasks, Contacts, Drive, Docs and sending from Gmail. '
                'Reading Gmail uses an app password instead (Accounts page).</p><div class="msg" id="google-msg" role="status" aria-live="polite" hidden></div>')
        sa = self.server_accounts() or {}
        if sa.get('calendar') and not st['connected']:
            return head + '<p>Google is already connected on this server by its own program (bin/connect-google.py). Nothing to do here.</p></section>'
        ready = store.status('google') == 'ready'
        own = bool(store.own_client_id('google'))
        client = ('<details%s><summary><b>1. This server\'s Google client</b> %s</summary><ol class="steps">'
                  '<li>Open <a href="https://console.cloud.google.com/projectcreate" target="_blank" rel="noopener">Google Cloud ↗</a> with the Google account that will own it, and make a project.</li>'
                  '<li><a href="%s" target="_blank" rel="noopener">Switch on the six services it uses ↗</a> (Calendar, Tasks, People, Gmail, Drive, Docs).</li>'
                  '<li>Google Auth Platform › Get started: any app name, audience <b>External</b>. Then Audience › <b>Publish app</b>. If it stays in testing, Google ends the connection after 7 days.</li>'
                  '<li>Clients › Create client › <b>Web application</b>. Under Authorized redirect URIs paste this address:<br><code class="big" style="white-space:normal;overflow-wrap:anywhere">%s</code> <button class="small" type="button" data-copy="%s">Copy</button></li>'
                  '<li>Paste the client ID and the client secret here. The secret is kept only on this server and is not shown again.</li></ol>'
                  '<form class="inline" data-post="/google/client" data-msg="#google-msg" autocomplete="off"><div><label for="google-cid">Client ID</label>'
                  '<input id="google-cid" name="client_id" required spellcheck="false" autocomplete="off" placeholder="….apps.googleusercontent.com"></div>'
                  '<div><label for="google-sec">Client secret</label><input id="google-sec" name="client_secret" type="password" required spellcheck="false" autocomplete="new-password"></div>'
                  '<button class="%s"%s>Save the client</button></form>%s</details>') % (
                      '' if ready else ' open', '<span class="chip ok">saved</span>' if own else '<span class="chip ok">ready</span>' if ready else '<span class="chip attention">missing</span>',
                      esc(ENABLE), esc(self.google_return_address()), esc(self.google_return_address()), 'primary' if not ready else '', can,
                      '<p class="msg bad">Sign in with your passkey to save it.</p>' if can else '')
        warn = ('<p class="sub">Google may show "Google hasn\'t verified this app". It is your own app: press Advanced, then "Go to …". Leave every box ticked, or that part will not work.</p>')
        connect = '<button class="%s" data-post="/oauth/begin" data-body=\'{"provider":"google"}\' data-msg="#google-msg"%s>%s</button>'
        if not st['connected']:
            step2 = '<h3>2. Connect</h3>%s<div class="actions">%s</div>' % (warn, connect % ('primary', '' if ready else ' disabled', 'Connect Google'))
            return head + client + step2 + '</section>'
        rows = {c['feature']: c for c in (getattr(self, '_google_test', None) or {}).get('checks', []) if (self._google_test or {}).get('address') == st['address']}
        items = []
        for f, (_, _, name) in G.FEATURES.items():
            c = rows.get(f)
            good = st['features'][f] if c is None else c['ok']
            label = ('allowed' if good else 'not ticked') if c is None else ('works' if good else 'problem')
            items.append('<li><span class="chip %s">%s</span> <span>%s</span>%s</li>' % ('ok' if good else 'attention', label, esc(name), ' <span class="sub">%s</span>' % self.google_why(c['why']) if c and c['why'] else ''))
        missing = [G.FEATURES[f][2] for f, on in st['features'].items() if not on]
        again = ('<p class="msg bad">Some boxes were not ticked. Connect again and leave every box ticked.</p>' if missing else '')
        grants = [g for g in self.broker.call('oauth_list', {}, True)['grants'] if g['provider'] == 'google']
        off = ''.join('<button class="small danger" data-post="/oauth/disconnect" data-body=\'{"grant":"%s"}\' data-msg="#google-msg" data-confirm="Disconnect Google? Calendar, Tasks, Contacts, Drive, Docs and sending from Gmail stop."%s>Disconnect</button>' % (esc(g['id']), can) for g in grants[:1])
        return head + ('<p><span class="chip ok">connected</span> <b>%s</b></p><ul class="plain">%s</ul>%s<div class="actions"><button class="primary" data-post="/google/test" data-body="{}" data-msg="#google-msg">Test Google</button> '
                       '%s %s</div>%s</section>') % (esc(st['address']), ''.join(items), again, connect % ('small', '', 'Connect again'), off, client)

    @staticmethod
    def google_why(text):
        """A check's reason; Google's own switch-on page as a link."""
        head, sep, link = str(text).partition('https://console.cloud.google.com/apis/library/')
        return esc(head) + ('<a href="%s" target="_blank" rel="noopener">Open it ↗</a>' % esc(sep + link) if sep else '')
