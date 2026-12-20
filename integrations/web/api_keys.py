"""0.57.5: Settings › API keys. Every optional service key is entered on the dashboard (passkey sign-in), checked with the
provider where that costs nothing, and saved where the part that uses it reads it. Nothing is typed in a terminal, and a saved
value is never shown again (the page says "saved" and the last 4 characters at most).

Where each key goes (the same places the old scripts wrote):
  web       /var/lib/procurator-web/keys/NAME.key            the browser broker (written here: this process owns that folder)
  bb        /var/lib/procurator-web/browserbase.env          the cloud browser (written here)
  admin     <install>/state/procurator-admin/keys/NAME.key   read by the assistant's own tools (root applier: key_save)
  gateway   /var/lib/procurator-voice/gateway.env VAR=...    the gateway's environment (root applier: key_save); used after a
            restart of the assistant, which the owner starts with one button (gateway_restart; refused during a phone call)
Replaces bin/set-web-key.sh, bin/set-api-key.sh, bin/connect-browserbase.py and bin/connect-openai-voice.py for owners.
"""
import base64
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

STATE = Path(os.environ.get('PROCURATOR_WEB_STATE', '/var/lib/procurator-web'))
VOICE = Path(os.environ.get('PROCURATOR_VOICE_STATE', '/var/lib/procurator-voice'))
INSTALL = Path(os.environ.get('PROCURATOR_INSTALL_DIR', '/opt/procurator'))
REALTIME = 'gpt-realtime-2.1'

# name: label, what it is for, where it goes, its format, (gateway variable)
KEYS = {
    'openai': {'label': 'OpenAI', 'for': 'GPT chat models (/ai sol, terra, astra), the phone-call voice, and page reading when Claude is busy',
               'where': ('web', 'gateway'), 'var': 'OPENAI_API_KEY', 'fmt': r'sk-[A-Za-z0-9_-]{20,500}', 'get': 'platform.openai.com › API keys'},
    'gemini': {'label': 'Google Gemini', 'for': 'Google Search answers (google_search), and a last-resort chat model when Anthropic and OpenAI both refuse',
               'where': ('web', 'gateway'), 'var': 'GEMINI_API_KEY', 'fmt': r'[A-Za-z0-9_.-]{20,200}', 'get': 'aistudio.google.com › Get API key (use a project with billing)'},
    'browserbase': {'label': 'Browserbase', 'for': 'the cloud browser, for public sites when no computer of yours fits', 'where': ('bb',),
                    'fmt': r'bb_[A-Za-z0-9_-]{10,200}', 'get': 'browserbase.com › Settings › API keys'},
    'places': {'label': 'Google Places', 'for': 'business listings with phone numbers and hours (without it: OpenStreetMap)', 'where': ('web',),
               'fmt': r'AIza[A-Za-z0-9_-]{30,40}', 'get': 'console.cloud.google.com › Places API (New) › Credentials'},
    'routes': {'label': 'Google Routes', 'for': 'travel times with traffic and directions (maps_travel_time, maps_directions); the Places key also works if its project has the Routes API on', 'where': ('web',),
               'fmt': r'AIza[A-Za-z0-9_-]{30,40}', 'get': 'console.cloud.google.com › Routes API › Credentials'},
    'finnhub': {'label': 'Finnhub', 'for': 'backup stock quotes', 'where': ('admin',), 'fmt': r'[A-Za-z0-9_.-]{8,200}', 'get': 'finnhub.io (free key)'},
    'youtube': {'label': 'YouTube Data', 'for': 'YouTube search', 'where': ('admin',), 'fmt': r'[A-Za-z0-9_.-]{8,200}', 'get': 'console.cloud.google.com › YouTube Data API v3'},
    'duffel': {'label': 'Duffel', 'for': 'flight offers (read-only)', 'where': ('web',), 'fmt': r'[A-Za-z0-9_-]{20,300}', 'get': 'duffel.com › Developers › Access tokens'},
    'travelpayouts': {'label': 'Travelpayouts', 'for': 'fare calendar (cheapest days and months)', 'where': ('web',), 'fmt': r'[A-Za-z0-9]{20,64}', 'get': 'travelpayouts.com (free token)'},
    'simplefin': {'label': 'SimpleFIN Bridge', 'for': 'read-only account balances (paste the SETUP token; it is claimed once)', 'where': ('web',),
                  'fmt': r'[A-Za-z0-9+/=]{20,2000}', 'get': 'bridge.simplefin.org › create a setup token'},
    'courtlistener': {'label': 'CourtListener', 'for': 'case text by citation (cite_fetch)', 'where': ('web',), 'fmt': r'[A-Za-z0-9]{20,100}', 'get': 'courtlistener.com › Profile › Developer Tools'},
}


class KeyError_(ValueError):
    pass


def _http(opener, url, headers=None, data=None, method=None, timeout=20):
    req = urllib.request.Request(url, data=data, headers=dict(headers or {}, **{'User-Agent': 'PROCURATOR key check'}), method=method)
    try:
        with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
            return r.status, r.read(200001)
    except urllib.error.HTTPError as e:
        code = e.code
        e.close()
        return code, b''
    except Exception:
        raise KeyError_('This server could not reach the provider to check the key. Nothing was saved; try again in a minute.') from None


def check(name, value, opener=None):
    """Checks the key with its provider where that is free. Returns (value to store, note). Raises KeyError_ with the reason."""
    if name == 'openai':
        code, _ = _http(opener, 'https://api.openai.com/v1/models/' + REALTIME, {'Authorization': 'Bearer ' + value})
        if code == 401:
            raise KeyError_('OpenAI did not accept this key. Copy an active secret key (sk-...) again.')
        if code == 200:
            return value, 'OpenAI accepted it; phone-call voice (%s) is available.' % REALTIME
        if code in (403, 404):
            code2, _ = _http(opener, 'https://api.openai.com/v1/models', {'Authorization': 'Bearer ' + value})
            if code2 == 200:
                return value, 'OpenAI accepted it, but this project cannot use the phone-call voice (%s); chat models work.' % REALTIME
        raise KeyError_('OpenAI answered %s; nothing was saved.' % code)
    if name == 'gemini':
        code, _ = _http(opener, 'https://generativelanguage.googleapis.com/v1beta/models?pageSize=1', {'x-goog-api-key': value})
        if code == 200:
            return value, 'Google accepted it.'
        raise KeyError_('Google did not accept this key (answer %s). Copy it again from AI Studio.' % code)
    if name == 'browserbase':
        code, body = _http(opener, 'https://api.browserbase.com/v1/projects', {'X-BB-API-Key': value})
        try:
            ok = code == 200 and isinstance(json.loads(body), list) and json.loads(body)
        except ValueError:
            ok = False
        if ok:
            return value, 'Browserbase accepted it.'
        raise KeyError_('Browserbase did not accept this key (answer %s).' % code)
    if name == 'finnhub':
        code, body = _http(opener, 'https://finnhub.io/api/v1/quote?symbol=AAPL', {'X-Finnhub-Token': value})
        if code == 200:
            return value, 'Finnhub accepted it.'
        raise KeyError_('Finnhub did not accept this key (answer %s).' % code)
    if name == 'youtube':
        code, _ = _http(opener, 'https://www.googleapis.com/youtube/v3/videos?part=id&id=jNQXAC9IVRw&key=' + urllib.request.quote(value))
        if code == 200:
            return value, 'YouTube accepted it.'
        raise KeyError_('YouTube did not accept this key (answer %s). Turn on the YouTube Data API v3 for its project.' % code)
    if name == 'simplefin':
        try:
            claim = base64.b64decode(value, validate=True).decode().strip()
        except Exception:
            claim = ''
        if not claim.startswith('https://'):
            raise KeyError_('That is not a SimpleFIN setup token.')
        code, body = _http(opener, claim, data=b'', method='POST', timeout=30)
        access = body.decode(errors='replace').strip()
        if code != 200 or not access.startswith('https://'):
            raise KeyError_('SimpleFIN did not give an access address for this setup token (it works only once; make a new one).')
        return access, 'Claimed: SimpleFIN gave a read-only access address; the setup token is used up.'
    return value, 'Saved (this provider is checked the first time PROCURATOR uses it).'


def _private_write(path, text, uid=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name('.' + path.name + '.tmp')
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        f.write(text)
    if uid is not None:
        try:
            os.chown(tmp, uid, uid)
        except OSError:
            pass
    os.replace(tmp, path)


def env_set(path, var, value):
    """VAR=value in an environment file (value None removes it). Other lines are kept."""
    path = Path(path)
    lines = path.read_text().splitlines() if path.exists() else []
    lines = [ln for ln in lines if not ln.startswith(var + '=')]
    if value is not None:
        if not re.fullmatch(r'[A-Za-z0-9_.+/=:-]{1,2000}', value):
            raise KeyError_('That key has characters a key cannot have.')
        lines.append('%s=%s' % (var, value))
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    _private_write(path, ('\n'.join(lines) + '\n') if lines else '')


def env_has(path, var):
    try:
        return any(ln.startswith(var + '=') and len(ln) > len(var) + 1 for ln in Path(path).read_text().splitlines())
    except OSError:
        return False


# ---------------------------------------------------------------- the root applier's part (setup_core.apply_request)
def root_save(name, value, install=None, voice=None):
    """key_save (as root): the admin key file or the gateway variable. value None removes it."""
    k = KEYS.get(name)
    if not k:
        raise KeyError_('Unknown key.')
    if value is not None and not re.fullmatch(k['fmt'], value or ''):
        raise KeyError_('That does not look like a %s key.' % k['label'])
    out = {'ok': True}
    if 'admin' in k['where']:
        p = Path(install or INSTALL) / 'state' / 'procurator-admin' / 'keys' / (name + '.key')
        p.parent.mkdir(parents=True, exist_ok=True)
        for d in (p.parent,):
            try:
                os.chown(d, 1000, 1000); os.chmod(d, 0o700)
            except OSError:
                pass
        if value is None:
            p.unlink(missing_ok=True)
        else:
            _private_write(p, value, uid=1000)
    if 'gateway' in k['where']:
        v = Path(voice or VOICE)
        v.mkdir(parents=True, exist_ok=True, mode=0o700)
        env_set(v / 'gateway.env', k['var'], value)
        if name == 'openai':                       # the phone voice's own copy (bin/connect-openai-voice.py wrote both)
            if value is None:
                (v / 'openai.json').unlink(missing_ok=True)
            else:
                _private_write(v / 'openai.json', json.dumps({'api_key': value, 'model': REALTIME}, indent=2) + '\n')
        out['restart'] = True
    return out


class Keys:
    """The dashboard's side. applier(action, payload) is setup_core.FileApplier (root)."""

    def __init__(self, applier, state=None, install=None, voice=None, opener=None, now=time.time):
        self.applier, self.state, self.install, self.voice = applier, Path(state or STATE), Path(install or INSTALL), Path(voice or VOICE)
        self.opener, self.now = opener, now

    def _web(self, name):
        return self.state / 'keys' / (name + '.key')

    def saved(self, name):
        k = KEYS[name]
        w = k['where']
        if 'web' in w and not (self._web(name).is_file() and self._web(name).stat().st_size > 1):
            return False
        if 'bb' in w and not env_has(self.state / 'browserbase.env', 'BROWSERBASE_API_KEY'):
            return False
        if 'admin' in w and not (self.install / 'state' / 'procurator-admin' / 'keys' / (name + '.key')).is_file():
            return False
        if 'gateway' in w and not env_has(self.voice / 'gateway.env', k['var']):
            return False
        return True

    def pending(self):
        try:
            return json.loads((self.state / 'keys-restart.json').read_text())
        except (OSError, ValueError):
            return None

    def status(self):
        return {'keys': [{'name': n, 'label': k['label'], 'for': k['for'], 'get': k['get'], 'saved': self.saved(n),
                          'restart': 'gateway' in k['where']} for n, k in KEYS.items()], 'restart_pending': self.pending()}

    def save(self, name, value):
        k = KEYS.get(name)
        if not k:
            raise KeyError_('Unknown key.')
        value = str(value or '').strip()
        if not re.fullmatch(k['fmt'], value):
            raise KeyError_('That does not look like a %s key. Copy the whole key (%s).' % (k['label'], k['get']))
        store, note = check(name, value, self.opener)
        w = k['where']
        if 'web' in w:
            _private_write(self._web(name), store + '\n')
        if 'bb' in w:
            _private_write(self.state / 'browserbase.env', 'BROWSERBASE_API_KEY=%s\n' % store)
        restart = False
        if 'admin' in w or 'gateway' in w:
            r = self.applier('key_save', {'name': name, 'value': store})
            restart = bool(r.get('restart'))
        if restart:
            _private_write(self.state / 'keys-restart.json', json.dumps({'since': int(self.now()), 'keys': sorted(set((self.pending() or {}).get('keys', [])) | {name})}))
        store = value = None
        return {'message': '%s key saved. %s%s' % (k['label'], note, ' Restart the assistant (button below) to start using it.' if restart else ''),
                'restart_pending': self.pending()}

    def remove(self, name):
        k = KEYS.get(name)
        if not k:
            raise KeyError_('Unknown key.')
        if 'web' in k['where']:
            self._web(name).unlink(missing_ok=True)
        if 'bb' in k['where']:
            (self.state / 'browserbase.env').unlink(missing_ok=True)
        if 'admin' in k['where'] or 'gateway' in k['where']:
            if self.applier('key_save', {'name': name, 'value': None}).get('restart'):
                _private_write(self.state / 'keys-restart.json', json.dumps({'since': int(self.now()), 'keys': sorted(set((self.pending() or {}).get('keys', [])) | {name})}))
        return {'message': '%s key removed.' % k['label'], 'restart_pending': self.pending()}

    def restart(self):
        out = self.applier('gateway_restart', {})
        (self.state / 'keys-restart.json').unlink(missing_ok=True)
        return {'message': out.get('message') or 'The assistant is restarting (about 3 minutes). Telegram answers again when it is back.'}
