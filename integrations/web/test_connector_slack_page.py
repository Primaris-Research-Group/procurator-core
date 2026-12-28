"""The Slack card on the dashboard's Settings page (dashboard_slack.py): the real dashboard over HTTP, with a real passkey sign-in or
without one, against the fake Slack of test_connector_slack. No internet; every token is invented."""
import contextlib
import html
import io
import json
import os
import re
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import patch

import dashboard_slack
import page_i18n
import slack_reader
import test_dashboard as TD
import test_dashboard_passkeys as TP
from slack_reader import SCOPES, SlackError
from test_connector_slack import OTHER, TOKEN, FakeSlack, inside, message, refused

NEWER = 'xoxp-' + '-'.join(['5' * 12, '6' * 12, 'next' * 8])
MANUAL = Path(__file__).resolve().parents[1] / 'web-plugin' / 'manual' / 'slack.md'
ALL = ','.join(('identify',) + SCOPES)
EVIL = '<img src=x onerror=alert(1)>"\'&'


class Base(unittest.TestCase):
    maxDiff = None
    req, login, enroll, csrf_from, public = TD.Tests.req, TD.Tests.login, TP.Passkeys.enroll, TP.Passkeys.csrf_from, TP.Passkeys.public

    def setUp(self):
        TD.Tests.setUp(self)                     # the dashboard with its sample data; none of that class's tests
        self.root = Path(self.tmp.name)
        env = patch.dict(os.environ, {'PROCURATOR_SECRETS': str(self.root / 'secrets')})
        env.start()
        self.addCleanup(env.stop)
        self.dir = self.root / 'secrets' / 'slack'
        self.fake = FakeSlack()
        self.addCleanup(self.fake.close)
        self.fake.scopes = ALL
        self.fake.teams = {OTHER: {'team_id': 'T0CLUB001', 'team': 'Book Club', 'user': 'ana'}}
        self.slack = self.b.slack_reader()
        self.slack.api, self.slack.sleep = self.fake.url, lambda s: None
        self.said = []                           # every answer the dashboard gave

    def post(self, what, **body):
        status, out = self.req('/api/slack/' + what, body)
        self.said.append(out)
        return status, out.get('message') or out.get('error')

    def ok(self, what, **body):
        status, text = self.post(what, **body)
        self.assertEqual(status, 200, text)
        return text

    def no(self, what, **body):
        status, text = self.post(what, **body)
        self.assertEqual(status, 400, text)
        return text

    def card(self):
        page = self.req('/settings')[1]
        return re.search(r'<section class="card wide" id="slack">.*?</section>', page, re.S).group(0)

    def files(self):
        return {p.name: p.read_text() for p in self.dir.iterdir()} if self.dir.exists() else {}

    def put(self, alias, data, mode=0o600):
        self.dir.mkdir(parents=True, exist_ok=True)
        f = self.dir / (alias + '.json')
        f.write_text(data if isinstance(data, str) else json.dumps(data))
        f.chmod(mode)


class Connecting(Base):
    def setUp(self):
        super().setUp()
        self.enroll()

    def test_connect_test_replace_disconnect(self):
        card = self.card()
        self.assertIn('<details open><summary><b>Connect a workspace', card)
        self.assertNotIn('data-post="/slack/test"', card)
        # connect
        said = self.ok('connect', workspace=' Work ', token='  %s\n' % TOKEN)
        self.assertEqual(said, 'Connected. work is the workspace Acme, signed in as owner.')
        self.assertEqual(json.loads(self.files()['work.json']), {'token': TOKEN, 'team_id': 'T0ACME001', 'team': 'Acme', 'user': 'owner'})
        self.assertEqual((list(self.files()), (self.dir / 'work.json').stat().st_mode & 0o777, self.dir.stat().st_mode & 0o777), (['work.json'], 0o600, 0o700))
        self.assertEqual([(m, h['Authorization']) for m, _, h in self.fake.seen], [('auth.test', 'Bearer ' + TOKEN)])
        card = self.card()
        for words in ('<b>work</b>', '<span>Acme</span>', 'signed in as owner', said):
            self.assertIn(words, card)
        # slack_read uses it at once
        self.fake.history['C0GENERAL'] = [message(0, 'hello')]
        self.assertEqual(inside(self.b.call('slack_read', {'op': 'read', 'channel': 'general'})['messages'][0]['text']), 'hello')
        self.assertEqual([k[0] for k in self.slack._names], ['work'])
        # test
        self.assertEqual(self.ok('test', workspace='work'), 'Slack accepts the sign-in. work is the workspace Acme, signed in as owner.')
        self.fake.answers['auth.test'] = [refused('token_revoked')]
        self.assertIn('no longer works (token_revoked)', self.no('test', workspace='work'))
        # replace: the same workspace, a new token; the names read with the old one are forgotten
        self.ok('connect', workspace='work', token=NEWER)
        self.assertEqual((list(self.files()), json.loads(self.files()['work.json'])['token'], self.slack._names), (['work.json'], NEWER, {}))
        self.b.call('slack_read', {'op': 'people'})
        self.assertEqual(self.fake.seen[-1][2]['Authorization'], 'Bearer ' + NEWER)
        # another workspace cannot take the name; under its own name it can come in
        before = self.files()
        self.assertIn('in use for another workspace', self.no('connect', workspace='work', token=OTHER))
        self.assertEqual(self.files(), before)
        self.assertIn('Book Club', self.ok('connect', workspace='club', token=OTHER))
        self.assertEqual(sorted(self.files()), ['club.json', 'work.json'])
        # disconnect
        self.fake.seen.clear()
        said = self.ok('disconnect', workspace='work')
        self.assertIn('Deleting the app in Slack ends the token', said)
        self.assertEqual((list(self.files()), self.slack._names, self.fake.seen), (['club.json'], {}, []))
        card = self.card()
        self.assertIn(said, card)
        self.assertNotIn('<b>work</b>', card)
        self.assertIn('<b>club</b>', card)
        self.assertIn('No Slack workspace called work', self.b.model_error(self.refusal({'op': 'people', 'workspace': 'work'})))
        self.assertIn('not connected any more', self.no('disconnect', workspace='work'))
        self.assertIn('not connected any more', self.no('test', workspace='work'))

    def refusal(self, args):
        with self.assertRaises(ValueError) as e:
            self.b.call('slack_read', args)
        return e.exception

    def test_what_slack_or_the_owner_gets_wrong_saves_nothing(self):
        for token, answer, want in (
                (TOKEN, refused('invalid_auth'), 'does not accept this token (invalid_auth)'),
                (TOKEN, refused('token_revoked'), 'does not accept this token (token_revoked)'),
                (TOKEN, (500, {}, b'x'), 'HTTP 500'), (TOKEN, (302, {'Location': self.fake.url + 'x'}, b''), 'redirect'),
                (TOKEN, (429, {'Retry-After': '30'}, b''), 'Try again in 30 seconds'), (TOKEN, (200, {}, {'ok': True, 'team': 'Acme'}), 'did not say which workspace'),
                (TOKEN, (200, {'X-OAuth-Scopes': ALL + ',chat:write'}, {'ok': True, 'team_id': 'T0ACME001'}), 'can change things in Slack (chat:write)'),
                (TOKEN, (200, {'X-OAuth-Scopes': 'channels:read, admin.users:read, files:write:user'}, {'ok': True, 'team_id': 'T0ACME001'}),
                 '(admin.users:read, files:write:user)')):
            self.fake.answers['auth.test'] = [answer]
            self.assertIn(want, self.no('connect', workspace='work', token=token))
            self.assertEqual(self.files(), {}, want)
            self.slack._until.clear()
        self.fake.seen.clear()
        for token in ('xoxb-' + TOKEN[5:], 'xoxe.' + TOKEN, 'hello', '', None, 7, TOKEN + ' ' + TOKEN):
            self.assertIn('starts with xoxp-', self.no('connect', workspace='work', token=token))
        for name in ('', None, 'my work', '../work', 'a' * 41, '-a', '.work', TOKEN, TOKEN[:30], ['work']):
            self.assertIn('The short name takes', self.no('connect', workspace=name, token=TOKEN))
        self.assertEqual((self.files(), self.fake.seen), ({}, []), 'refused here, with nothing sent to Slack')

    def test_missing_permissions_are_named_and_no_header_is_said(self):
        self.fake.scopes = ', '.join(s for s in SCOPES if s not in ('im:history', 'search:read.im'))
        said = self.ok('connect', workspace='work', token=TOKEN)
        self.assertIn('lacks permissions: im:history, search:read.im. ', said)
        self.assertIn(said, self.card())
        self.fake.scopes = None
        self.assertIn('could not be checked', self.ok('test', workspace='work'))
        self.fake.scopes = ALL + ',chat:write'
        self.assertIn('can now change things in Slack (chat:write)', self.no('test', workspace='work'))
        self.assertIn('work.json', self.files())

    def test_a_file_made_by_hand_is_shown_and_not_taken_over(self):
        self.put('work', {'token': TOKEN})
        self.put('open', {'token': TOKEN}, mode=0o644)
        self.put('bad', '[')
        card = self.card()
        for words in ('Test Slack says which workspace it is', 'mode 600', 'missing or damaged'):
            self.assertIn(words, card)
        self.assertIn('the workspace Acme', self.ok('test', workspace='work'))
        before = self.files()
        for name in ('work', 'open', 'bad'):
            self.assertIn('Disconnect it first', self.no('connect', workspace=name, token=NEWER))
        self.assertEqual(self.files(), before)
        for name in ('work', 'open', 'bad'):
            self.ok('disconnect', workspace=name)
        self.assertEqual(self.files(), {})

    def test_a_save_that_fails_leaves_the_old_file(self):
        self.ok('connect', workspace='work', token=TOKEN)
        before = self.files()
        with patch.object(slack_reader.os, 'replace', side_effect=OSError(28, TOKEN)):
            self.assertIn('could not save the file (OSError). Nothing was saved.', self.no('connect', workspace='work', token=NEWER))
        self.assertEqual(self.files(), before, 'the old token, and no half-written file beside it')


class WhoMayDoIt(Base):
    def test_without_a_passkey_connect_and_disconnect_are_refused_and_change_nothing(self):
        self.put('club', {'token': OTHER, 'team_id': 'T0CLUB001', 'team': 'Book Club', 'user': 'ana'})
        before = self.files()
        for what, body in (('connect', {'workspace': 'work', 'token': TOKEN}), ('connect', {'workspace': 'club', 'token': OTHER}), ('disconnect', {'workspace': 'club'})):
            self.assertEqual(self.req('/api/slack/' + what, body)[0], 401, 'not signed in at all')
        self.login()                             # the link from Telegram: signed in, but not with a passkey
        for what, body in (('connect', {'workspace': 'work', 'token': TOKEN}), ('connect', {'workspace': 'club', 'token': OTHER}), ('disconnect', {'workspace': 'club'})):
            self.assertIn('needs a passkey sign-in', self.no(what, **body))
        self.assertEqual((self.files(), self.fake.seen), (before, []))
        card = self.card()
        self.assertRegex(card, r'data-post="/slack/disconnect"[^>]* disabled>')
        self.assertRegex(card, r'<button class="primary" disabled>Check and connect')
        self.assertIn('Sign in with your passkey', card)
        self.assertIn('Book Club', self.ok('test', workspace='club'))

    def test_loading_settings_sends_slack_nothing(self):
        self.enroll()
        for alias, token in (('work', TOKEN), ('club', OTHER)):
            self.ok('connect', workspace=alias, token=token)
        self.fake.seen.clear()
        for _ in range(2):
            card = self.card()
        self.assertIn('Book Club', card)
        self.req('/api/settings')
        self.assertEqual(self.fake.seen, [])

    def test_slack_read_cannot_connect_or_disconnect(self):
        self.put('work', {'token': TOKEN, 'team_id': 'T0ACME001'})
        before = self.files()
        for op in ('connect', 'disconnect', 'test', 'connected', '_write', '_saved', '_forget'):
            with self.assertRaisesRegex(SlackError, 'op is one of'):
                self.b.call('slack_read', {'op': op, 'workspace': 'work', 'name': 'club', 'alias': 'work', 'token': OTHER})
        for action in ('slack_connect', 'slack_test', 'slack_disconnect'):
            for privileged in (False, True):
                with self.assertRaises(ValueError):
                    self.b.call(action, {'workspace': 'work', 'token': OTHER}, privileged)
        self.assertEqual((self.files(), self.fake.seen), (before, []))

    def test_one_reader_for_both_and_slack_is_not_in_the_connections_list(self):
        with patch.object(self.slack, 'call', return_value='the same one') as call:
            self.assertEqual(self.b.call('slack_read', {'op': 'people'}), 'the same one')
        call.assert_called_once()
        self.login()
        page = self.req('/settings')[1]
        connections = re.search(r'<h2>Connections</h2>.*?</section>', page, re.S).group(0)
        self.assertIn('LinkedIn', connections)
        self.assertNotIn('Slack', connections)
        self.assertLess(page.index('<h2>Google</h2>'), page.index('<h2>Slack</h2>'))


class NothingLeaks(Base):
    def test_no_token_in_the_page_an_answer_an_error_or_a_log(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.enroll()
            pages = []
            self.fake.teams[TOKEN] = {'team': 'Acme ' + OTHER, 'user': TOKEN}         # Slack's own answer may hold anything
            self.ok('connect', workspace='work', token=TOKEN)
            pages.append(self.req('/settings')[1])
            self.ok('test', workspace='work')
            for answer in (refused('token_revoked', needed=TOKEN), refused(TOKEN), refused('missing_scope', needed=TOKEN), (500, {}, TOKEN.encode()),
                           (200, {}, TOKEN.encode()), (302, {'Location': self.fake.url + TOKEN}, b''), (429, {'Retry-After': '99'}, TOKEN.encode()),
                           (200, {'X-OAuth-Scopes': TOKEN + ':write'}, {'ok': True, 'team_id': TOKEN})):
                for what in ('connect', 'test'):
                    self.fake.answers['auth.test'] = [answer]
                    self.no(what, workspace='work', token=TOKEN)
                    self.slack._until.clear()
            self.no('connect', workspace=TOKEN, token=TOKEN)
            self.no('connect', workspace='work', token=TOKEN + '!')
            self.no('test', workspace=TOKEN)
            self.no('disconnect', workspace=TOKEN)
            with patch.object(self.slack, '_write', side_effect=RuntimeError(TOKEN)):
                self.assertEqual(self.post('connect', workspace='work', token=TOKEN)[0], 500)
            self.put('odd', {'token': 'x' + TOKEN, 'team': TOKEN})
            pages.append(self.req('/settings')[1])
            self.fake.close()
            self.no('test', workspace='work')
            self.ok('disconnect', workspace='work')
            pages.append(self.req('/settings')[1])
        everything = '\n'.join(pages) + json.dumps(self.said) + out.getvalue() + err.getvalue()
        self.assertIn('[token removed]', pages[0])
        for part in (TOKEN, TOKEN[5:], 'fake' * 8, 'demo' * 8, 'xoxp-1', 'xoxp-3'):
            self.assertNotIn(part, everything)
        for p in self.root.rglob('*'):
            if p.is_file() and p.parent != self.dir:
                self.assertNotIn(TOKEN.encode(), p.read_bytes(), p.name)

    def test_html_in_a_team_name_is_escaped(self):
        self.enroll()
        self.fake.teams[TOKEN] = {'team': EVIL, 'user': EVIL}
        self.ok('connect', workspace='work', token=TOKEN)
        card = self.card()
        self.assertNotIn('<img', card)
        self.assertEqual(card.count(html.escape(EVIL)), 4, 'the list and the last answer, the team and the user in each')
        self.assertNotIn('<img', page_i18n.page(card, 'es'))
        self.put('hand', {'token': TOKEN, 'team': EVIL * 9, 'user': [EVIL]})
        self.assertNotIn('<img', self.card())


class Manifest(unittest.TestCase):
    def test_the_link_and_the_text_to_copy_hold_the_scopes_of_the_guide_and_none_that_writes(self):
        class Dash(dashboard_slack.SlackViews):
            broker = unittest.mock.Mock(**{'slack_reader.return_value.connected.return_value': []})
            now = staticmethod(lambda: 0)
        card = Dash()._slack_card(None)
        link = html.unescape(re.search(r'href="(https://api\.slack\.com/apps\?[^"]+)"', card).group(1))
        head, _, encoded = link.partition('&manifest_json=')
        self.assertEqual(head, 'https://api.slack.com/apps?new_app=1')
        self.assertRegex(encoded, r'^[A-Za-z0-9._~%-]+$')
        text = urllib.parse.unquote(encoded)
        manifest = json.loads(text)
        scopes = manifest['oauth_config']['scopes']['user']
        self.assertEqual(manifest, {'display_information': {'name': 'PROCURATOR'}, 'oauth_config': {'scopes': {'user': scopes}}})
        guide = re.search(r'these \*\*User Token Scopes\*\*: ([^\n]*?)\. ', MANUAL.read_text(encoding='utf8')).group(1).split(', ')
        self.assertEqual((len(scopes), len(set(scopes)), sorted(scopes)), (13, 13, sorted(guide)))
        declared = json.loads((Path(__file__).with_name('connectors') / 'slack.json').read_text())['auth']['scopes']
        self.assertEqual(sorted(scopes), sorted(declared))
        for s in scopes:
            self.assertRegex(s, r':(read|history)(\.|$)')
            self.assertIsNone(slack_reader.WRITES.fullmatch(s))
        # the Copy button names an element, and that element holds the same text
        target = re.search(r'data-copy="([^"]+)"', card).group(1)
        self.assertEqual(html.unescape(re.search(r'id="%s">(.*?)</' % re.escape(target), card, re.S).group(1)), text)


class Spanish(Base):
    NAMES = {'Slack', 'work', 'hand', 'bad', 'Acme'}     # names, not words of ours

    def left(self, body):
        """The words of a card that the Spanish catalogue does not know."""
        cat = page_i18n.pages('es')
        for en, _ in cat.html:
            body = body.replace(en, '')
        out = []
        for m in page_i18n.TOKEN.finditer(body):
            t = m.group(0)
            for w in [t] if not t.startswith('<') else [a.group(3) or a.group(4) or '' for a in page_i18n.ATTR.finditer(t)]:
                k = cat.key(html.unescape(w))
                if page_i18n.WORD.search(w) and cat.phrase(k) is None and k not in self.NAMES | {'acme'}:
                    out.append(k)
        return out

    def test_no_english_left_on_the_card_or_in_its_answers(self):
        self.login()
        self.assertEqual(self.left(self.card()), [])                # nothing connected, no passkey
        self.no('disconnect', workspace='work')
        self.enroll()
        self.fake.scopes = None
        self.ok('connect', workspace='work', token=TOKEN)
        self.ok('test', workspace='work')
        self.assertEqual(self.left(self.card()), [])
        self.fake.scopes = 'users:read'
        self.ok('test', workspace='work')
        self.ok('connect', workspace='work', token=TOKEN)
        self.put('hand', {'token': TOKEN})
        for i, (data, mode) in enumerate((('[', 0o600), ({'token': TOKEN}, 0o644), ({'token': 'x'}, 0o600))):
            self.put('bad', data, mode)
            self.no('test', workspace='bad')
            self.assertEqual(self.left(self.card()), [], i)
        self.fake.scopes = ALL
        self.ok('connect', workspace='work', token=TOKEN)
        self.ok('test', workspace='work')
        self.no('connect', workspace='hand', token=TOKEN)
        self.no('connect', workspace='work', token=OTHER)
        self.no('connect', workspace='', token=TOKEN)
        self.no('connect', workspace='work', token='hello')
        with patch.object(slack_reader.os, 'replace', side_effect=OSError()):
            self.no('connect', workspace='work', token=TOKEN)
        with patch.object(Path, 'unlink', side_effect=OSError()):
            self.no('disconnect', workspace='work')
        for answer in (refused('invalid_auth'), refused('token_revoked'), refused('missing_scope', needed='users:read'), refused('missing_scope'),
                       refused('feature_not_enabled'), refused('access_denied'), refused('team_access_not_granted'), refused('not_allowed_token_type'),
                       refused('something_new'), (500, {}, b''), (200, {}, b'x'), (302, {'Location': '/'}, b''), (429, {'Retry-After': '30'}, b''),
                       (200, {}, {'ok': True, 'team_id': 'x'}), (200, {'X-OAuth-Scopes': 'chat:write'}, {'ok': True}),
                       (200, {'X-OAuth-Scopes': '"odd:write"'}, {'ok': True})):
            for what in ('connect', 'test'):
                self.fake.answers['auth.test'] = [answer]
                self.post(what, workspace='work', token=TOKEN)
                self.slack._until.clear()
        self.ok('disconnect', workspace='work')
        self.assertEqual(self.left(self.card()), [])
        self.no('disconnect', workspace='work')
        self.fake.close()
        self.no('connect', workspace='work', token=TOKEN)
        self.assertGreater(len(self.said), 50)
        for out in self.said:
            text = out.get('message') or out.get('error')
            es = page_i18n.answer(json.dumps(out), 'es')
            shown = json.loads(es).get('message') or json.loads(es).get('error')
            self.assertIsNotNone(page_i18n.pages('es').phrase(' '.join(text.split())), text)
            self.assertNotRegex(shown, r'(?i)\b(the|this|that|its|is|was|not|again|which|cannot|saved)\b')

    def test_a_spanish_owner_gets_the_page_and_the_answers_in_spanish(self):
        self.enroll()
        with patch.object(page_i18n.i18n, 'language', return_value='es'):
            self.assertIn('Conectado. work es el espacio de trabajo Acme', self.ok('connect', workspace='work', token=TOKEN))
            card = self.card()
        for words in ('Comprobar y conectar', 'Probar Slack', 'sesión de owner', 'Conectado. work es'):
            self.assertIn(words, card)
        self.assertIn(html.escape(dashboard_slack.MANIFEST), card, 'the text for Slack stays as it is')


if __name__ == '__main__':
    unittest.main()
