"""0.51.2: the remote connector (connector_http.py): discovery, registration (DCR and CIMD), passkey consent, PKCE, token rotation,
the five tools with their matter, health and daily-limit filters, the kill switch. A real loopback server; invented data only."""
import base64
import hashlib
import http.client
import json
import os
import re
import secrets
import tempfile
import unittest
import urllib.parse

import aichats as A
import connector_http as C
import memory_index as M
import passkeys as PK
from test_memory_index import FakeMatters
from test_webauthn import FakeSessions, SoftKey

ORIGIN, RP = 'https://assistant.example.com', 'assistant.example.com'
CLAUDE_CB = 'https://claude.ai/api/mcp/auth_callback'
T0 = 1_790_000_000.0


class FakeBroker:
    def __init__(self, d, clock):
        self.memindex = M.MemoryIndex(os.path.join(d, 'm.sqlite3'), health=lambda t: 'HEALTHMARK' in t, matters=FakeMatters(), now=clock)
        self.aichats = A.ChatStore(os.path.join(d, 'aichats.sqlite3'), memindex=self.memindex, now=clock)
        self.memindex.aichat_text = self.aichats.text_for_ref
        self.calls = []

    def agent_health_text(self, text):
        return 'BLOODWORK' in text   # the broker's taint check catches what the index let through

    def call(self, action, a, privileged):
        self.calls.append((action, a, privileged))
        if action == 'mcp_request':
            return {'request_id': 'abcd1234', 'status': 'waiting_for_owner'}
        return {'request_id': a.get('id'), 'status': 'waiting_for_owner'}


def pkce():
    v = secrets.token_urlsafe(48)
    return v, base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b'=').decode()


class Connector(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.t = [T0]
        clock = lambda: self.t[0]
        self.docs = {}
        self.store = C.Store(os.path.join(d, 'connector.sqlite3'), now=clock, cimd=self.fake_cimd)
        sess = FakeSessions(os.path.join(d, 'dash.sqlite3'))
        self.pk = PK.Passkeys(sess, ORIGIN)
        self.key = SoftKey(origin=ORIGIN, rp=RP)
        tok = self.pk.enroll_link()
        o = self.pk.begin_enroll(tok)
        self.pk.finish_enroll(o['ceremony'], self.key.create(o), 'Test phone')
        self.broker = FakeBroker(d, clock)
        self.notes = []
        self.conn = C.Connector(self.store, self.broker, self.pk, ORIGIN, telegram=self.notes.append)
        self.server = C.Server(('127.0.0.1', 0), C.handler_for(self.conn))
        import threading
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_address[1]
        mi = self.broker.memindex
        mi.put('note', 'n1', 'The lease deposit for the Orlando apartment is due on the first.', 'Lease deposit', T0 - 3600)
        mi.put('note', 'n2', 'The lease renewal letter for the dispute file.', 'Lease dispute letter', T0 - 3600, matter='lease-dispute')
        mi.put('note', 'n3', 'Lease clinic visit with BLOODWORK results attached.', 'Lease clinic', T0 - 3600)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def fake_cimd(self, url):
        if url not in self.docs:
            raise C.OAuthError('invalid_client', 'not found')
        return self.docs[url]

    # ------------------------------------------------------------ http helpers
    def req(self, method, path, body=None, headers=None, form=False):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        h = dict(headers or {})
        data = None
        if body is not None:
            if form:
                data = urllib.parse.urlencode(body).encode(); h.setdefault('Content-Type', 'application/x-www-form-urlencoded')
            else:
                data = json.dumps(body).encode(); h.setdefault('Content-Type', 'application/json')
        c.request(method, path, data, h)
        r = c.getresponse()
        raw = r.read()
        c.close()
        try:
            out = json.loads(raw) if raw else None
        except ValueError:
            out = raw.decode()
        return r.status, out, dict(r.getheaders())

    def register(self, uris=(CLAUDE_CB,), name='Claude'):
        st, out, _ = self.req('POST', '/assistant/oauth/register', {'redirect_uris': list(uris), 'client_name': name,
                                                                    'token_endpoint_auth_method': 'none'})
        self.assertEqual(st, 201, out)
        return out['client_id']

    def authorize(self, cid, redirect=CLAUDE_CB, state='st-1', extra=None):
        v, ch = pkce()
        q = {'response_type': 'code', 'client_id': cid, 'redirect_uri': redirect, 'code_challenge': ch, 'code_challenge_method': 'S256',
             'state': state, 'scope': 'procurator offline_access', 'resource': ORIGIN + '/assistant/mcp', **(extra or {})}
        st, page, hd = self.req('GET', '/assistant/oauth/authorize?' + urllib.parse.urlencode(q))
        return st, page, hd, v

    def consent(self, pid, origin=ORIGIN, key=None):
        hd = {'Origin': origin}
        st, o, _ = self.req('POST', '/assistant/oauth/consent', {'pending': pid, 'step': 'begin'}, hd)
        self.assertEqual(st, 200, o)
        cred, resp = (key or self.key).get(o)
        return self.req('POST', '/assistant/oauth/consent', {'pending': pid, 'step': 'finish', 'ceremony': o['ceremony'],
                                                             'credential_id': cred, 'response': resp}, hd)

    def connect(self, redirect=CLAUDE_CB, cid=None):
        cid = cid or self.register([redirect])
        st, page, _, v = self.authorize(cid, redirect)
        self.assertEqual(st, 200, page)
        pid = re.search(r'data-pending="([^"]+)"', page).group(1)
        st, out, _ = self.consent(pid)
        self.assertEqual(st, 200, out)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(out['go']).query)
        self.assertEqual(q['state'], ['st-1']); self.assertEqual(q['iss'], [ORIGIN + '/assistant/oauth'])
        st, tok, _ = self.req('POST', '/assistant/oauth/token', {'grant_type': 'authorization_code', 'code': q['code'][0], 'client_id': cid,
                                                                 'redirect_uri': redirect, 'code_verifier': v,
                                                                 'resource': ORIGIN + '/assistant/mcp'}, form=True)
        self.assertEqual(st, 200, tok)
        return cid, tok

    def rpc(self, token, method, params=None, rid=1):
        return self.req('POST', '/assistant/mcp', {'jsonrpc': '2.0', 'id': rid, 'method': method, 'params': params or {}},
                        {'Authorization': 'Bearer ' + token, 'Accept': 'application/json, text/event-stream'})

    def tool(self, token, name, args):
        st, out, _ = self.rpc(token, 'tools/call', {'name': name, 'arguments': args})
        self.assertEqual(st, 200, out)
        return out['result']

    # ------------------------------------------------------------ discovery
    def test_discovery_documents(self):
        st, prm, hd = self.req('GET', '/.well-known/oauth-protected-resource/assistant/mcp')
        self.assertEqual(st, 200)
        self.assertEqual(prm['resource'], ORIGIN + '/assistant/mcp'); self.assertEqual(prm['authorization_servers'], [ORIGIN + '/assistant/oauth'])
        for p in ('/.well-known/oauth-authorization-server/assistant/oauth', '/.well-known/openid-configuration/assistant/oauth',
                  '/assistant/oauth/.well-known/openid-configuration', '/.well-known/oauth-authorization-server'):
            st, asm, _ = self.req('GET', p)
            self.assertEqual(st, 200, p)
            self.assertEqual(asm['issuer'], ORIGIN + '/assistant/oauth')
            self.assertEqual(asm['code_challenge_methods_supported'], ['S256'])
            self.assertTrue(asm['client_id_metadata_document_supported']); self.assertIn('none', asm['token_endpoint_auth_methods_supported'])
            self.assertTrue(asm['authorization_response_iss_parameter_supported']); self.assertIn('offline_access', asm['scopes_supported'])
        st, out, hd = self.req('POST', '/assistant/mcp', {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {}})
        self.assertEqual(st, 401)
        self.assertIn('resource_metadata="%s/.well-known/oauth-protected-resource/assistant/mcp"' % ORIGIN, hd['WWW-Authenticate'])
        self.assertEqual(self.req('GET', '/assistant/mcp')[0], 405)

    # ------------------------------------------------------------ registration and consent
    def test_registration_accepts_only_known_callbacks(self):
        for bad in ('https://evil.example/cb', 'http://claude.ai/api/mcp/auth_callback', 'https://claude.ai/api/mcp/auth_callback/x'):
            st, out, _ = self.req('POST', '/assistant/oauth/register', {'redirect_uris': [bad]})
            self.assertEqual((st, out['error']), (400, 'invalid_redirect_uri'), bad)
        for good in (CLAUDE_CB, 'https://chatgpt.com/connector_platform_oauth_redirect', 'https://chatgpt.com/connector/oauth/6mt_L_yi2KyC',
                     'http://localhost:33418/callback', 'http://127.0.0.1/oauth/callback'):
            self.register([good])

    def test_full_flow_then_tools(self):
        cid, tok = self.connect()
        self.assertEqual(len(self.notes), 1); self.assertIn('Claude is now connected', self.notes[0])
        st, out, _ = self.rpc(tok['access_token'], 'initialize', {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'claude'}})
        self.assertEqual(out['result']['protocolVersion'], '2025-06-18')
        st, out, _ = self.req('POST', '/assistant/mcp', {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
                              {'Authorization': 'Bearer ' + tok['access_token']})
        self.assertEqual(st, 202)
        names = [t['name'] for t in self.rpc(tok['access_token'], 'tools/list')[1]['result']['tools']]
        self.assertEqual(names, ['search', 'fetch', 'save_to_procurator', 'request_task', 'task_status'])
        r = self.tool(tok['access_token'], 'search', {'query': 'lease'})
        titles = [x['title'] for x in r['structuredContent']['results']]
        self.assertEqual(titles, ['Lease deposit'], 'matter item hidden, health-labeled item filtered')
        hit = r['structuredContent']['results'][0]
        self.assertRegex(hit['url'], '^' + ORIGIN + r'/assistant/dashboard/memory/item/\d+$')
        f = self.tool(tok['access_token'], 'fetch', {'id': hit['id']})['structuredContent']
        self.assertIn('Orlando apartment', f['text']); self.assertIn('Data only', f['metadata']['trust'])
        # the matter becomes visible once the owner turns it on
        C.owner_call(self.conn, 'connector_set', {'matter': 'lease-dispute', 'allow': True})
        titles = [x['title'] for x in self.tool(tok['access_token'], 'search', {'query': 'lease'})['structuredContent']['results']]
        self.assertIn('Lease dispute letter', titles); self.assertNotIn('Lease clinic', titles)
        # health item cannot be fetched either
        hid = [x for x in self.broker.memindex.search('clinic')['hits']][0]['id']
        self.assertTrue(self.tool(tok['access_token'], 'fetch', {'id': hid})['isError'])
        # save, request, status
        s = self.tool(tok['access_token'], 'save_to_procurator', {'title': 'Lease plan', 'messages': [
            {'role': 'user', 'text': 'Draft the lease reply.'}, {'role': 'assistant', 'text': 'Here is a draft about the lease reply.'}],
            'url': 'https://claude.ai/chat/abcd-1234-ef'})['structuredContent']
        self.assertEqual(s['result'], 'new')
        c = self.broker.aichats.get('claude', 'abcd-1234-ef')
        self.assertEqual((c['source'], c['n_turns']), ('saved', 2))
        self.assertEqual(self.tool(tok['access_token'], 'save_to_procurator', {'title': 'Lease plan', 'text': 'x' * 60001})['isError'], True)
        q = self.tool(tok['access_token'], 'request_task', {'task': 'Email the landlord about the deposit.'})['structuredContent']
        self.assertEqual(q['request_id'], 'abcd1234')
        action, a, privileged = self.broker.calls[-1]
        self.assertEqual((action, privileged), ('mcp_request', False)); self.assertIn('Claude (remote connector', a['client'])
        st = C.owner_call(self.conn, 'connector_status', {})
        self.assertEqual(st['connections'][0]['today']['search'], 2)
        self.assertTrue(any(x['tool'] == 'save_to_procurator' and x['note'] == 'Lease plan' for x in st['recent_calls']))

    def test_passkey_binding_and_origin(self):
        cid = self.register()
        pa = re.search(r'data-pending="([^"]+)"', self.authorize(cid)[1]).group(1)
        pb = re.search(r'data-pending="([^"]+)"', self.authorize(cid)[1]).group(1)
        st, out, _ = self.req('POST', '/assistant/oauth/consent', {'pending': pa, 'step': 'begin'}, {'Origin': 'https://evil.example'})
        self.assertEqual(st, 403)
        st, o, _ = self.req('POST', '/assistant/oauth/consent', {'pending': pa, 'step': 'begin'}, {'Origin': ORIGIN})
        cred, resp = self.key.get(o)
        st, out, _ = self.req('POST', '/assistant/oauth/consent', {'pending': pb, 'step': 'finish', 'ceremony': o['ceremony'],
                                                                   'credential_id': cred, 'response': resp}, {'Origin': ORIGIN})
        self.assertEqual(st, 400); self.assertIn('different approval', out['error'])
        st, out, _ = self.consent(pa, key=SoftKey(origin=ORIGIN, rp=RP))
        self.assertEqual(st, 400, 'a passkey that is not enrolled')
        st, out, _ = self.req('POST', '/assistant/oauth/consent', {'pending': pb, 'step': 'deny'}, {'Origin': ORIGIN})
        self.assertIn('error=access_denied', out['go'])
        self.assertEqual(self.req('POST', '/assistant/oauth/consent', {'pending': pb, 'step': 'begin'}, {'Origin': ORIGIN})[0], 400, 'declined: used')

    def test_authorize_errors(self):
        cid = self.register()
        st, page, _, _ = self.authorize(cid, 'https://chatgpt.com/connector_platform_oauth_redirect')
        self.assertEqual(st, 400, 'callback the client did not register: shown, never redirected')
        st, page, _, _ = self.authorize('nope' * 5)
        self.assertEqual(st, 400)
        st, _, hd, _ = self.authorize(cid, extra={'code_challenge_method': 'plain'})
        self.assertEqual(st, 302); self.assertIn('error=invalid_request', hd['Location']); self.assertIn('state=st-1', hd['Location'])
        st, _, hd, _ = self.authorize(cid, extra={'resource': 'https://other.example/mcp'})
        self.assertIn('error=invalid_target', hd['Location'])
        C.owner_call(self.conn, 'connector_set', {'on': False})
        st, _, hd, _ = self.authorize(cid)
        self.assertIn('error=temporarily_unavailable', hd['Location'])

    def test_codes_are_single_use_and_pkce_checked(self):
        cid = self.register()
        st, page, _, v = self.authorize(cid)
        pid = re.search(r'data-pending="([^"]+)"', page).group(1)
        code = urllib.parse.parse_qs(urllib.parse.urlsplit(self.consent(pid)[1]['go']).query)['code'][0]
        base = {'grant_type': 'authorization_code', 'code': code, 'client_id': cid, 'redirect_uri': CLAUDE_CB}
        st, out, _ = self.req('POST', '/assistant/oauth/token', {**base, 'code_verifier': 'x' * 50}, form=True)
        self.assertEqual((st, out['error']), (400, 'invalid_grant'))
        st, out, _ = self.req('POST', '/assistant/oauth/token', {**base, 'code_verifier': v}, form=True)
        self.assertEqual(out['error'], 'invalid_grant', 'a code that failed once is spent')
        # a code used twice withdraws the tokens it produced
        st, page, _, v = self.authorize(cid)
        pid = re.search(r'data-pending="([^"]+)"', page).group(1)
        code = urllib.parse.parse_qs(urllib.parse.urlsplit(self.consent(pid)[1]['go']).query)['code'][0]
        good = {'grant_type': 'authorization_code', 'code': code, 'client_id': cid, 'redirect_uri': CLAUDE_CB, 'code_verifier': v}
        st, tok, _ = self.req('POST', '/assistant/oauth/token', good, form=True)
        self.assertEqual(self.rpc(tok['access_token'], 'ping')[0], 200)
        st, out, _ = self.req('POST', '/assistant/oauth/token', good, form=True)
        self.assertEqual(out['error'], 'invalid_grant')
        self.assertEqual(self.rpc(tok['access_token'], 'ping')[0], 401)
        # expiry: 61 seconds later a fresh code is refused
        cid2 = self.register()
        st, page, _, v2 = self.authorize(cid2)
        pid = re.search(r'data-pending="([^"]+)"', page).group(1)
        code = urllib.parse.parse_qs(urllib.parse.urlsplit(self.consent(pid)[1]['go']).query)['code'][0]
        self.t[0] += 61
        st, out, _ = self.req('POST', '/assistant/oauth/token', {'grant_type': 'authorization_code', 'code': code, 'client_id': cid2,
                                                                 'redirect_uri': CLAUDE_CB, 'code_verifier': v2}, form=True)
        self.assertEqual(out['error'], 'invalid_grant')

    def test_refresh_rotation_retry_grace_and_theft(self):
        cid, tok = self.connect()
        r1 = tok['refresh_token']
        st, t2, _ = self.req('POST', '/assistant/oauth/token', {'grant_type': 'refresh_token', 'refresh_token': r1, 'client_id': cid}, form=True)
        self.assertEqual(st, 200); self.assertNotEqual(t2['refresh_token'], r1)
        self.t[0] += 10   # a retry of the same refresh: a new pair, and the pair it superseded is gone
        st, t3, _ = self.req('POST', '/assistant/oauth/token', {'grant_type': 'refresh_token', 'refresh_token': r1, 'client_id': cid}, form=True)
        self.assertEqual(st, 200)
        self.assertEqual(self.rpc(t2['access_token'], 'ping')[0], 401)
        self.assertEqual(self.rpc(t3['access_token'], 'ping')[0], 200)
        self.t[0] += 120  # used again much later: the connection closes and the owner hears it
        st, out, _ = self.req('POST', '/assistant/oauth/token', {'grant_type': 'refresh_token', 'refresh_token': r1, 'client_id': cid}, form=True)
        self.assertEqual(out['error'], 'invalid_grant')
        self.assertIn('was closed', self.notes[-1])
        self.assertEqual(self.rpc(t3['access_token'], 'ping')[0], 401)
        st, out, _ = self.req('POST', '/assistant/oauth/token', {'grant_type': 'refresh_token', 'refresh_token': t3['refresh_token']}, form=True)
        self.assertEqual(out['error'], 'invalid_grant')

    def test_access_token_expiry_revoke_and_kill_switch(self):
        cid, tok = self.connect()
        a = tok['access_token']
        C.owner_call(self.conn, 'connector_set', {'on': False})
        st, out, hd = self.rpc(a, 'ping')
        self.assertEqual(st, 503)
        C.owner_call(self.conn, 'connector_set', {'on': True})
        self.assertEqual(self.rpc(a, 'ping')[0], 200)
        self.t[0] += 3601
        st, out, hd = self.rpc(a, 'ping')
        self.assertEqual(st, 401); self.assertIn('error="invalid_token"', hd['WWW-Authenticate'])
        st, t2, _ = self.req('POST', '/assistant/oauth/token', {'grant_type': 'refresh_token', 'refresh_token': tok['refresh_token'], 'client_id': cid}, form=True)
        self.assertEqual(self.rpc(t2['access_token'], 'ping')[0], 200)
        gid = C.owner_call(self.conn, 'connector_status', {})['connections'][0]['id']
        self.assertIn('Revoked', C.owner_call(self.conn, 'connector_revoke', {'id': gid})['message'])
        self.assertEqual(self.rpc(t2['access_token'], 'ping')[0], 401)
        with self.assertRaises(ValueError):
            C.owner_call(self.conn, 'connector_revoke', {'id': gid})

    def test_app_revocation_endpoint(self):
        cid, tok = self.connect()
        self.assertEqual(self.req('POST', '/assistant/oauth/revoke', {'token': tok['refresh_token']}, form=True)[0], 200)
        self.assertEqual(self.rpc(tok['access_token'], 'ping')[0], 401)
        self.assertEqual(self.req('POST', '/assistant/oauth/revoke', {'token': 'unknown'}, form=True)[0], 200)

    def test_daily_limits(self):
        cid, tok = self.connect()
        old = dict(C.DAILY)
        C.DAILY['search'] = 2
        try:
            self.tool(tok['access_token'], 'search', {'query': 'lease'})
            self.tool(tok['access_token'], 'search', {'query': 'lease'})
            r = self.tool(tok['access_token'], 'search', {'query': 'lease'})
            self.assertTrue(r['isError']); self.assertIn('daily limit', r['content'][0]['text'])
            self.t[0] += 86400   # the next day (and a refreshed token: the hour-long access token expired)
            st, t2, _ = self.req('POST', '/assistant/oauth/token', {'grant_type': 'refresh_token', 'refresh_token': tok['refresh_token'], 'client_id': cid}, form=True)
            self.assertFalse(self.tool(t2['access_token'], 'search', {'query': 'lease'}).get('isError'))
        finally:
            C.DAILY.clear(); C.DAILY.update(old)

    def test_client_id_metadata_documents(self):
        url = 'https://claude.ai/oauth/mcp-client-metadata'
        self.docs[url] = {'client_id': url, 'client_name': 'Claude', 'redirect_uris': [CLAUDE_CB], 'token_endpoint_auth_method': 'none'}
        self.connect(cid=url)
        # ChatGPT documents may list one chatgpt.com callback while the app returns to the other
        gpt = 'https://chatgpt.com/oauth/abc123/client.json'
        self.docs[gpt] = {'client_id': gpt, 'client_name': 'ChatGPT', 'redirect_uris': ['https://chatgpt.com/connector/oauth/abc123']}
        self.connect(redirect='https://chatgpt.com/connector_platform_oauth_redirect', cid=gpt)
        self.docs['https://claude.ai/oauth/liar'] = {'client_id': 'https://claude.ai/oauth/other', 'redirect_uris': [CLAUDE_CB]}
        self.assertEqual(self.authorize('https://claude.ai/oauth/liar')[0], 400)
        self.assertEqual(self.authorize('https://evil.example/client.json')[0], 400)
        with self.assertRaises(C.OAuthError):
            C.fetch_cimd('https://evil.example/client.json')
        with self.assertRaises(C.OAuthError):
            C.fetch_cimd('http://claude.ai/x')

    def test_loopback_any_port_and_warning(self):
        cid = self.register(['http://localhost/callback'], name='Claude Code')
        st, page, _, _ = self.authorize(cid, 'http://localhost:51234/callback')
        self.assertEqual(st, 200)
        self.assertIn('program on your own computer', page); self.assertIn('Claude Code', page)
        self.assertEqual(self.authorize(cid, 'http://localhost:51234/other')[0], 400)

    def test_rpc_details(self):
        cid, tok = self.connect()
        st, out, _ = self.req('POST', '/assistant/mcp', [{'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}, {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
                                                         {'jsonrpc': '2.0', 'id': 2, 'method': 'nope'}], {'Authorization': 'Bearer ' + tok['access_token']})
        self.assertEqual([x.get('id') for x in out], [1, 2]); self.assertEqual(out[1]['error']['code'], -32601)
        st, out, _ = self.req('POST', '/assistant/mcp', {'jsonrpc': '2.0', 'id': 1, 'method': 'ping'},
                              {'Authorization': 'Bearer ' + tok['access_token'], 'Origin': 'https://evil.example'})
        self.assertEqual(st, 403)
        st, out, _ = self.rpc(tok['access_token'], 'initialize', {'protocolVersion': '1999-01-01'})
        self.assertEqual(out['result']['protocolVersion'], C.PROTOCOLS[0])
        self.assertEqual(self.rpc(tok['access_token'], 'tools/call', {'name': 'drop_tables', 'arguments': {}})[1]['error']['code'], -32602)


if __name__ == '__main__':
    unittest.main()
