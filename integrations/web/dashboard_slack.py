"""Dashboard › Settings: the Slack card, after Google's. It connects a workspace in three steps on one page: a link that opens Slack's
create-app page already filled in, installing the app there, and pasting its User OAuth Token here. Read only: the app asks for the
scopes of slack_reader.SCOPES and no other.

Everything that touches a token is in slack_reader.py (connect, test, disconnect); no page, answer or error holds one. The card is made
from the saved files, so opening Settings sends Slack nothing. Connecting and disconnecting need a passkey sign-in."""
import html
import json
import urllib.parse

import slack_reader

MANIFEST = json.dumps({'display_information': {'name': 'PROCURATOR'}, 'oauth_config': {'scopes': {'user': list(slack_reader.SCOPES)}}}, indent=1)
CREATE = 'https://api.slack.com/apps?new_app=1&manifest_json=' + urllib.parse.quote(MANIFEST, safe='')
APPS = 'https://api.slack.com/apps'
SHOWN = 600         # seconds the last answer stays on the card: the page reloads right after an action


def esc(s):
    return html.escape(str(s), quote=True)


class SlackViews:
    """Mixin for dashboard.Dashboard (uses broker, now, need_passkey and vault_can_act)."""

    def slack_api_views(self, method, parts, body, sid):
        if method != 'POST' or parts not in (['slack', 'connect'], ['slack', 'test'], ['slack', 'disconnect']):
            return None
        op = parts[1]
        if op != 'test':
            self.need_passkey(sid)
        self._slack_said = None
        slack, name = self.broker.slack_reader(), body.get('workspace')
        if op == 'disconnect':
            slack.disconnect(name)
            said = 'Disconnected: %s. Its token and the names in memory are deleted from this server. Deleting the app in Slack ends the token.' % name
        else:
            r = slack.connect(name, body.get('token')) if op == 'connect' else slack.test(name)
            said = '%s %s is the workspace %s, signed in as %s.' % ('Connected.' if op == 'connect' else 'Slack accepts the sign-in.', r['workspace'],
                                                                   r['team'] or '?', r['user'] or '?')
            if r['missing'] is None:
                said += ' Slack did not say which permissions the token has, so they could not be checked.'
            elif r['missing']:
                said += (' The token lacks permissions: %s. What needs them will not work. Add them to the app in Slack (User Token Scopes), install it again and connect again.'
                         % ', '.join(r['missing']))
        self._slack_said = (said, self.now())
        return {'message': said}

    def slack_card(self, sid=None):
        try:
            return self._slack_card(sid)
        except Exception as e:                   # never let this card break the page
            return '<section class="card wide"><h2>Slack</h2><p class="msg bad">%s</p></section>' % esc(type(e).__name__)

    def _slack_card(self, sid):
        have = self.broker.slack_reader().connected()
        can = '' if sid is None or self.vault_can_act(sid) else ' disabled'
        said, at = getattr(self, '_slack_said', None) or ('', 0)
        said = said if self.now() - at < SHOWN else ''
        rows = ''.join('<li><span class="chip %s">%s</span> <b>%s</b> %s <button class="small" data-post="/slack/test" data-body="%s" data-msg="#slack-msg">Test Slack</button> '
                       '<button class="small danger" data-post="/slack/disconnect" data-body="%s" data-msg="#slack-msg" data-confirm="Disconnect this Slack workspace? '
                       'The assistant stops reading it."%s>Disconnect</button></li>' % (
                           'attention' if w.get('problem') else 'ok', 'problem' if w.get('problem') else 'saved', esc(w['workspace']), self.slack_who(w),
                           *(esc(json.dumps({'workspace': w['workspace']})),) * 2, can) for w in have)
        return ('<section class="card wide" id="slack"><h2>Slack</h2><p class="sub">The assistant reads your Slack to answer your questions about it. It only reads: '
                'it cannot send, react or change anything.</p><div class="msg ok" id="slack-msg" role="status" aria-live="polite"%s>%s</div>'
                '<p>In many workspaces an administrator has to approve the app first. What the assistant reads in Slack goes to your AI model, so connect the '
                'workspace of an employer or a hospital only if they allow it.</p>%s'
                '<details%s><summary><b>Connect a workspace</b></summary><ol class="setup-guide">'
                '<li><a href="%s" target="_blank" rel="noopener">Open Slack\'s create-app page, filled in ↗</a> Choose the workspace, check the summary (it asks for %d '
                'permissions, all to read) and press Create.<details><summary>The page is not filled in?</summary><p>Choose Create New App, then From a manifest, and paste '
                'this text:</p><button class="small" type="button" data-copy="slack-manifest">Copy</button><pre id="slack-manifest">%s</pre></details></li>'
                '<li>In Slack, press Install to Workspace and allow it. Then open OAuth &amp; Permissions and copy the User OAuth Token. It starts with xoxp-. Never send it in a chat.</li>'
                '<li>Give the workspace a short name, the one you will use with the assistant, and paste the token. It is kept only on this server and is not shown again. '
                'A name already in the list gets the new token, if it is the same workspace.</li></ol>'
                '<form class="inline" data-post="/slack/connect" data-msg="#slack-msg" autocomplete="off"><div><label for="slack-name">Short name</label>'
                '<input id="slack-name" name="workspace" required maxlength="40" spellcheck="false" autocapitalize="none" autocomplete="off" placeholder="acme"></div>'
                '<div><label for="slack-token">User OAuth Token</label><input id="slack-token" name="token" type="password" required spellcheck="false" autocomplete="new-password"></div>'
                '<button class="primary"%s>Check and connect</button></form>%s</details></section>') % (
                    '' if said else ' hidden', esc(said),
                    ('<ul class="plain">%s</ul><p class="sub">Disconnect deletes the token from this server. To end the token itself, delete the app in Slack: '
                     '<a href="%s" target="_blank" rel="noopener">your Slack apps ↗</a></p>' % (rows, APPS)) if have else '',
                    '' if have else ' open', esc(CREATE), len(slack_reader.SCOPES), esc(MANIFEST), can,
                    '<p class="msg bad">Sign in with your passkey to connect or disconnect.</p>' if can else '')

    @staticmethod
    def slack_who(w):
        if w.get('problem'):
            return '<span class="sub">%s</span>' % esc(w['problem'])
        if not w['team']:
            return '<span class="sub">saved on the server by hand; Test Slack says which workspace it is</span>'
        return '<span>%s</span> <span class="sub">signed in as %s</span>' % (esc(w['team']), esc(w['user'] or '?'))
