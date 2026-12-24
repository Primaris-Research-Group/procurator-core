"""Turning phone calls and voicemail on for the first time on a server (0.59.1). Root only.

Until now a new server had every part of the phone service except the settings, and nothing that wrote them: the Phone page could
connect Twilio and buy a number, but "Use this number" asks the phone service to answer first, and the phone service could not
start before the number was saved. This module writes them, from the Phone page ("Turn on calls") or the console:

    sudo procurator calls on --cell +16145550123 [--number +1…]      sudo procurator calls status      sudo procurator calls off
    sudo procurator calls orders on|off          (the owner may call and give orders by voice; on unless turned off)
    sudo procurator calls greeting both|one      (the voicemail greeting offers the other language; both unless changed)

What "on" does, in this order:
  1. check, changing nothing: the Twilio account (paid, active), the number (yours, with voice, not routed to an app), the
     owner's cell, the owner's Telegram pairing, the OpenAI key (a real spoken sentence, no call), no call in progress;
  2. keep a copy of every file it will change;
  3. install OpenClaw's phone plugin (@openclaw/voice-call) at the gateway's own version, with the end-of-call fix;
  4. write the phone settings: build() below, which is the owner server's settings built by the same scripts
     (stage-phone-assignments, stage-realtime-voice, voice-config-update), applied through OpenClaw's own `config set`, so its
     schema checks them;
  5. restart the assistant and the call bridge;
  6. check that a request Twilio did not sign is refused, here and from the internet;
  7. only then point the Twilio number at this server.
A step that fails puts every file back, restarts the assistant as it was, and leaves Twilio alone.

Nothing here places a call or changes an approval rule: calls still need their /callapprove line, the raw voice_call tool stays
denied, and the "phone" agent that listens on a call has two tools and no others. What the owner orders by phone is carried out by the
owner's own assistant under its usual approvals (integrations/voice-plugin/owner-line.mjs).
"""
import argparse
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import phone_setup as PS

PLUGIN = '@openclaw/voice-call'
PORT = 3334                                      # the gateway's phone service (compose.voice.yaml publishes it on loopback only)
BRIDGE_PORT = 3335                               # integrations/voice-http/bridge.py
WEBHOOK = PS.WEBHOOK_PATH
CONTAINER_STATE = '/home/node/.openclaw'
GATEWAY_UID = 1000
VOICE_TOOLS = ('phone_prepare_call', 'phone_review_call', 'phone_call_status', 'phone_read_call', 'phone_list_calls', 'phone_call_me')
PHONE_AGENT_TOOLS = ('phone_line_info', 'phone_press_keys')
BUSY = ('attempting', 'uncertain', 'initiated', 'hangup_requested')
UNIT = 'procurator-voice-setup'
STALE_AFTER = 1500                               # a "working" status older than this is a run that was cut off

STEPS = {'check': 'Checking Twilio, your number and the voice (no call is placed)',
         'plugin': 'Installing the phone service',
         'settings': 'Writing the phone settings',
         'restart': 'Restarting the assistant (about 3 minutes; Telegram does not answer meanwhile)',
         'verify': 'Checking that only Twilio can reach the phone service',
         'twilio': 'Pointing your number at this server',
         'undo': 'Something did not work: putting everything back as it was',
         'off': 'Turning calls off'}


class VoiceError(PS.PhoneError):
    """A message the owner can act on. Never holds a key or a token."""


# ---------------------------------------------------------------- the settings (pure: a config in, a config out)
def _bin(root, name):
    spec = importlib.util.spec_from_file_location(re.sub(r'\W', '_', name), Path(root) / 'bin' / name)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@contextlib.contextmanager
def _environment(**kw):
    old = {k: os.environ.get(k) for k in kw}
    os.environ.update({k: str(v) for k, v in kw.items()})
    try:
        yield
    finally:
        for k, v in old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def _owner_language(path):
    try:
        return 'es' if json.loads(Path(path).read_text()).get('language') == 'es' else 'en'
    except (OSError, ValueError, AttributeError):
        return 'en'


def main_model(config):
    return (((config.get('agents') or {}).get('defaults') or {}).get('model') or {}).get('primary') or 'anthropic/claude-sonnet-5-5'


def build(current, line, cell, public_base, root, owner_file=None, log=None):
    """The whole gateway config with the phone service on. `current` is not changed. The tuned values (what the voice says, how
    long it waits, what the phone agent may do) are not repeated here: they come from the same three scripts the first server
    was set up and kept up to date with."""
    root = Path(root)
    c = json.loads(json.dumps(current))
    plugins = c.setdefault('plugins', {})
    entries = plugins.setdefault('entries', {})
    paths = plugins.setdefault('load', {}).setdefault('paths', [])
    ours = next((p.rsplit('/', 1)[0] for p in paths if str(p).endswith('/web-plugin')), str(root / 'integrations'))
    if ours + '/voice-plugin' not in paths:
        paths.append(ours + '/voice-plugin')
    entries.setdefault('procurator-voice', {})['enabled'] = True
    fresh = not (entries.get('voice-call') or {}).get('config')
    vc = entries.setdefault('voice-call', {})
    vc['enabled'] = True
    v = vc.setdefault('config', {})
    # The account id and token are never in this file: the plugin reads TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN (gateway.env).
    v.update(enabled=True, provider='twilio', fromNumber=line, publicUrl=public_base.rstrip('/') + WEBHOOK,
             serve={'port': PORT, 'bind': '0.0.0.0', 'path': WEBHOOK})
    v.setdefault('sessionScope', 'per-call')     # every call starts empty: one caller's words never reach the next one's call
    v.setdefault('agentId', 'phone')
    v.setdefault('outbound', {}).setdefault('defaultMode', 'conversation')
    agents = c.setdefault('agents', {}).setdefault('entries', {})
    agents.setdefault('main', {'name': 'main'})  # the assistant itself; without it the phone agent would be the only one listed
    phone = agents.setdefault('phone', {'name': 'PROCURATOR Phone Assistant', 'workspace': CONTAINER_STATE + '/workspace-phone',
                                        'tools': {'allow': ['phone_line_info']}})
    tools = c.setdefault('tools', {})
    deny = tools.setdefault('deny', [])
    if 'voice_call' not in deny:
        deny.append('voice_call')                # the model never holds the raw call tool
    with _environment(PROCURATOR_VOICE_LINE=line, PROCURATOR_OWNER_FILE=str(owner_file or root / 'config' / 'owner.json')):
        if fresh:
            c = _bin(root, 'stage-phone-assignments.py').build_config(c)
            c = _bin(root, 'stage-realtime-voice.py').build_config(c)
            v = c['plugins']['entries']['voice-call']['config']
            v['reports']['summaryModel'] = main_model(c)   # the one model voice-config-update lets the summary run on
            if _owner_language(owner_file or root / 'config' / 'owner.json') == 'es':
                v['reports']['enabled'] = False            # OpenClaw's own report is English only; PROCURATOR's goes out in Spanish
        elif sorted(phone.get('tools', {}).get('allow') or []) != sorted(PHONE_AGENT_TOOLS):
            raise VoiceError('The phone assistant\'s tools on this server were changed by hand. Nothing was changed.')
        with tempfile.TemporaryDirectory() as d:           # the update script works on a file; give it a private copy
            f = Path(d) / 'openclaw.json'
            f.write_text(json.dumps(c))
            os.chmod(f, 0o600)
            (Path(d) / 'procurator-voice').mkdir()
            (Path(d) / 'procurator-voice' / 'settings.json').write_text(json.dumps({'testNumber': cell}))
            r = subprocess.run([sys.executable, str(root / 'bin' / 'voice-config-update.py'), str(f)], capture_output=True, text=True,
                               timeout=60, env={**os.environ, 'PROCURATOR_VOICE_BRIDGE_SETTINGS': str(Path(d) / 'none.json')})
            if r.returncode:
                raise VoiceError('The phone settings could not be prepared on this server. Nothing was changed.')
            if log:
                log(r.stdout)
            c = json.loads(f.read_text())
    also = c['tools'].setdefault('alsoAllow', [])
    # The phone agent's own two tools are named here too: the gateway's profile applies to every agent, so a tool missing from this list
    # is missing for the phone agent as well, and on an incoming call it would have none and stop. The plugin still hands them to the
    # phone agent only (voice-plugin core.mjs, assignments.mjs).
    also += [t for t in VOICE_TOOLS + PHONE_AGENT_TOOLS if t not in also]
    problems = audit(c, line)
    if problems:
        raise VoiceError('The phone settings did not pass their safety check (%s). Nothing was changed.' % problems[0])
    return c


def audit(c, line):
    """What must be true of any phone settings this module writes. Returns the problems, first one first."""
    e = (c.get('plugins') or {}).get('entries') or {}
    v = (e.get('voice-call') or {}).get('config') or {}
    phone = ((c.get('agents') or {}).get('entries') or {}).get('phone') or {}
    rt = v.get('realtime') or {}
    bad = []
    if v.get('provider') != 'twilio' or v.get('fromNumber') != line:
        bad.append('the number')
    if v.get('skipSignatureVerification'):
        bad.append('Twilio\'s signature is not checked')
    if set((phone.get('tools') or {}).get('allow') or []) != set(PHONE_AGENT_TOOLS):
        bad.append('the phone assistant\'s tools')
    if 'voice_call' not in ((c.get('tools') or {}).get('deny') or []):
        bad.append('the raw call tool')
    if v.get('agentId') != 'phone' and not (v.get('agentId') is None):
        bad.append('who answers calls')
    if not rt.get('enabled') or (rt.get('agentContext') or {}).get('enabled'):
        bad.append('the voice')
    if re.search(r'"(authToken|accountSid)"', json.dumps(v)) or re.search(r'\bsk-[A-Za-z0-9_-]{20,}', json.dumps(v)):
        bad.append('a key in the settings file')
    return bad


def batch(current, target):
    """The settings to hand to `config set --batch-file`: only the parts that changed."""
    def at(c, path):
        for k in path:
            c = c.get(k) if isinstance(c, dict) else None
        return c
    out = []
    for path in (('plugins', 'load', 'paths'), ('plugins', 'entries', 'procurator-voice'), ('plugins', 'entries', 'voice-call'),
                 ('agents', 'entries', 'main'), ('agents', 'entries', 'phone'), ('tools', 'alsoAllow'), ('tools', 'deny')):
        want = at(target, path)
        if want is not None and want != at(current, path):
            out.append({'path': '.'.join(path), 'value': want})
    return out


CALLS_OFF = [{'path': 'plugins.entries.voice-call.enabled', 'value': False}, {'path': 'plugins.entries.procurator-voice.enabled', 'value': False}]


def is_on(config):
    """Is the phone service on in this gateway config? (also asked by bin/configure-gateway.py, so an upgrade keeps it on)"""
    try:
        e = config['plugins']['entries']
        return bool((e.get('voice-call') or {}).get('enabled', True) and e['voice-call']['config'].get('fromNumber')
                    and (e.get('procurator-voice') or {}).get('enabled', True) and 'procurator-voice' in e)
    except (KeyError, TypeError, AttributeError):
        return False


# ---------------------------------------------------------------- the server
class Host:
    """Everything this module does to the server. Tests replace `run`, `docker_node`, `probe` and the Twilio opener."""

    def __init__(self, box, voice=None, bridge=None, web=None, instance=None, opener=None, probe=None, sleep=time.sleep, now=time.time):
        import setup_core as SC
        self.SC, self.box, self.root = SC, box, Path(box.root)
        self.voice = Path(voice or SC.STATE_VOICE)
        self.bridge = Path(bridge or os.environ.get('PROCURATOR_VOICE_HTTP_STATE', '/var/lib/procurator-voice-http'))
        self.web = Path(web or SC.STATE_WEB)
        self.instance = Path(instance or SC.INSTANCE_ENV)
        self.opener, self._probe, self.sleep, self.now = opener, probe, sleep, now
        self.config = self.root / 'state' / 'openclaw.json'
        self.phone = self.root / 'state' / 'procurator-voice'
        self.progress_file = self.web / 'setup' / 'voice-progress.json'

    # -- progress, for the page
    def progress(self, state, step=None, **more):
        d = {'state': state, 'step': step, 'text': STEPS.get(step), 'at': int(self.now()), **more}
        self.progress_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        _write(self.progress_file, json.dumps(d), 0o600)
        print('calls: %s' % (more.get('error') or more.get('message') or STEPS.get(step) or state), flush=True)

    # -- reading
    def read_config(self):
        try:
            return json.loads(self.config.read_text())
        except (OSError, ValueError):
            raise VoiceError('The assistant is not set up on this server yet. Finish the setup page first.') from None

    def public_base(self):
        env = self.SC.read_env(self.instance)
        base = env.get('PROCURATOR_PUBLIC_BASE') or ('https://' + env['DOMAIN'] if env.get('DOMAIN') else '')
        if not base.startswith('https://'):
            raise VoiceError('This server has no public https address yet, and Twilio needs one. Run the installer again with --domain.')
        return base.rstrip('/')

    def openai(self):
        """{'api_key','model'} for the voice check, from the phone voice's own copy or the gateway's environment files."""
        try:
            d = json.loads((self.voice / 'openai.json').read_text())
            if str(d.get('api_key', '')).startswith('sk-'):
                return {'api_key': d['api_key'], 'model': 'gpt-realtime-2.1'}
        except (OSError, ValueError):
            pass
        for f in (self.voice / 'gateway.env', self.box.env):
            k = self.SC.read_env(f).get('OPENAI_API_KEY', '')
            if k.startswith('sk-'):
                return {'api_key': k, 'model': 'gpt-realtime-2.1'}
        raise VoiceError('Calls speak with OpenAI\'s voice, and no OpenAI key is saved. Save one on Settings › API keys › OpenAI, then turn calls on.')

    def call_open(self):
        """True while an approved call may still be connected (the same journal check the end-of-call fix uses)."""
        if self.SC.call_in_progress(self.box) or self.SC.owner_call_open(self.root):
            return True
        try:
            j = json.loads((self.phone / 'tests.json').read_text())
        except (OSError, ValueError):
            return False
        return any(r.get('status') in BUSY for r in j.get('records') or [] if isinstance(r, dict))

    # -- the gateway
    def docker_node(self, script, stdin='', args=(), timeout=60):
        """Run a Node program inside the gateway (a new server has no Node of its own). The program travels as an argument and
        the data, a key among it, only on standard input."""
        r = subprocess.run(['docker', 'exec', '-i', self.SC.GATEWAY_CONTAINER, 'node', '--input-type=module', '-e', script, '--'] + list(args),
                           input=stdin, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout

    def check_voice(self):
        creds = self.openai()
        try:
            rc, out = self.docker_node((self.root / 'bin' / 'check-openai-voice-session.mjs').read_text(), json.dumps(creds))
            receipt = json.loads(out.strip().splitlines()[-1])
        except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
            raise VoiceError('The voice check did not finish. The assistant must be running; try again in a few minutes. Nothing was changed.') from None
        if rc == 0 and receipt.get('passed') is True and receipt.get('audioBytes', 0) > 0:
            return
        why = str(receipt.get('error') or '')
        if why in ('credit_balance_exhausted', 'insufficient_quota') or 'limit_exceeded' in why:
            raise VoiceError('Your OpenAI account has no credit left (or reached its limit), so calls could not speak. Add credit at '
                             'platform.openai.com › Billing, then turn calls on again. Nothing was changed.')
        if why == 'http_401' or why == 'invalid_api_key':
            raise VoiceError('OpenAI did not accept the saved key. Save a new one on Settings › API keys › OpenAI. Nothing was changed.')
        if why.startswith('model_') or why in ('http_403', 'http_404'):
            raise VoiceError('This OpenAI key cannot use the realtime voice (gpt-realtime-2.1). Check the project\'s model access at '
                             'platform.openai.com. Nothing was changed.')
        raise VoiceError('OpenAI\'s voice did not answer the check. Try again in a few minutes. Nothing was changed.')

    def image_version(self):
        m = re.search(r':(\d{4}\.\d{1,2}\.\d{1,2})(?:[-@]|$)', self.SC.read_env(self.box.env).get('OPENCLAW_IMAGE', ''))
        return m.group(1) if m else ''

    def installed(self):
        """package.json of the installed phone plugin, wherever this OpenClaw keeps it, or None."""
        found = []
        for pat in ('npm/projects/*/node_modules/@openclaw/voice-call/package.json', 'extensions/voice-call/package.json',
                    'extensions/node_modules/@openclaw/voice-call/package.json'):
            found += [p for p in (self.root / 'state').glob(pat) if '.openclaw-install-stage' not in str(p)]
        return found[0] if found else None

    def install_plugin(self):
        if self.installed():
            return False
        want = self.image_version()
        try:
            self.box.cli(['dist/index.js', 'plugins', 'install', PLUGIN + ('@' + want if want else ''), '--pin', '--no-enable'], timeout=300)
        except self.SC.SetupError:               # its own words are in the journal (setup_core.Box.run)
            pass
        if not self.installed():
            raise VoiceError('The phone service could not be downloaded (this server must reach registry.npmjs.org). Try again in a few minutes.')
        return True

    def patch_endcall(self):
        """The end-of-call fix (bin/patch-openclaw-endcall.mjs), on the file on this server's disk before the restart, so one
        restart is enough. Code it does not recognise is left alone, and the page says so."""
        pkg = self.installed()
        files = sorted(pkg.parent.glob('dist/**/realtime-handler-*.mjs')) if pkg else []
        files = [f for f in files if 'async executeEndCallTool(params)' in f.read_text(errors='replace')]
        if len(files) != 1:
            return False
        f = files[0]
        inside = CONTAINER_STATE + '/' + str(f.relative_to(self.root / 'state'))
        patcher = (self.root / 'bin' / 'patch-openclaw-endcall.mjs').read_text()
        rc, out = self.docker_node(PATCH_JS % json.dumps(patcher), args=[inside])
        if rc != 0 or not out.strip():
            return False
        try:
            r = json.loads(out)
        except ValueError:
            return False
        if r.get('state') == 'patched':
            return True
        if r.get('state') != 'patchable' or 'PROCURATOR-PATCH endcall-playout' not in str(r.get('text')):
            return False
        keep = f.with_name(f.name + '.orig-0.8.11')
        if not keep.exists():
            shutil.copy2(f, keep)
        _write(f, r['text'], f.stat().st_mode & 0o777, like=f)
        return True

    def apply(self, items):
        """OpenClaw's own `config set`, so its schema accepts or refuses the batch as one. It refuses an empty batch, and there is
        nothing to do then (0.59.3: a second try, with the settings already there, stopped at exactly that)."""
        if not items:
            return
        f = self.root / 'state' / 'procurator-voice-setup.json'
        _write(f, json.dumps(items), 0o600, uid=GATEWAY_UID)
        try:
            self.box.cli(['dist/index.js', 'config', 'set', '--batch-file', CONTAINER_STATE + '/' + f.name], timeout=180)
        finally:
            f.unlink(missing_ok=True)

    def compose(self, *args, timeout=420):
        return self.box.run(['docker', 'compose'] + self.SC.compose_args(self.root) + list(args), timeout=timeout)

    def restart_gateway(self):
        self.compose('up', '-d', '--no-build', '--force-recreate', '--wait', '--wait-timeout', '360', 'openclaw-gateway')

    def bridge_service(self, verb):
        self.box.run(['systemctl', verb, 'procurator-voice-http.service'], timeout=60)

    def probe(self, url):
        return (self._probe or PS._probe)(url)

    def wait_refused(self, url, tries=30):
        """Wait until the phone service answers there, and answers 401 to a request Twilio did not sign."""
        code = None
        for _ in range(tries):
            code = self.probe(url)
            if code == 401:
                return 401
            if code == 200:
                break                             # it answers a stranger: never wire a number to that
            self.sleep(4)
        return code

    # -- files
    def write_files(self, line, cell, lang):
        s = PS.saved(self.voice)
        import api_keys as AK
        env = self.voice / 'gateway.env'
        AK.env_set(env, 'TWILIO_ACCOUNT_SID', s['account_sid'])
        AK.env_set(env, 'TWILIO_AUTH_TOKEN', s['auth_token'])
        if not AK.env_has(env, 'OPENAI_API_KEY'):
            AK.env_set(env, 'OPENAI_API_KEY', self.openai()['api_key'])
        self.phone.mkdir(mode=0o700, parents=True, exist_ok=True)
        _own(self.phone, GATEWAY_UID, GATEWAY_UID)
        ws = self.root / 'state' / 'workspace-phone'
        ws.mkdir(mode=0o700, parents=True, exist_ok=True)
        _own(ws, GATEWAY_UID, GATEWAY_UID)
        old = _json(self.phone / 'settings.json')
        _write(self.phone / 'settings.json', json.dumps({**old, 'testNumber': cell, 'maxDurationSeconds': 60, 'voiceMode': 'openai-realtime'}, indent=1),
               0o600, uid=GATEWAY_UID)
        gid = _gid('procurator-voice-http')
        uid = _uid('procurator-voice-http')
        self.bridge.mkdir(mode=0o750, parents=True, exist_ok=True)
        _own(self.bridge, 0, gid)
        adm = self.bridge / 'admissions'
        adm.mkdir(mode=0o700, exist_ok=True)
        _own(adm, uid, gid)
        _write(self.bridge / 'settings.json', json.dumps({**_json(self.bridge / 'settings.json'), 'testNumber': cell, 'fromNumber': line,
                                                          'receptionEnabled': True, 'language': lang}, indent=1), 0o640, uid=0, gid=gid)
        self.SC.write_env(self.instance, {'PROCURATOR_VOICE_LINE': line})

    def tracked(self):
        return {'openclaw.json': self.config, 'gateway.env': self.voice / 'gateway.env', 'phone.json': self.phone / 'settings.json',
                'bridge.json': self.bridge / 'settings.json', 'instance.env': self.instance, 'twilio.json': self.voice / 'twilio.json'}

    def backup(self):
        d = self.voice / ('before-calls-' + time.strftime('%Y%m%dT%H%M%SZ', time.gmtime(self.now())))
        d.mkdir(mode=0o700, parents=True, exist_ok=True)
        have = []
        for name, p in self.tracked().items():
            if p.exists():
                shutil.copy2(p, d / name)
                st = p.stat()
                have.append([name, st.st_uid, st.st_gid, st.st_mode & 0o777])
        _write(d / 'files.json', json.dumps(have), 0o600)
        return d

    def restore(self, d):
        have = {n: (u, g, m) for n, u, g, m in json.loads((d / 'files.json').read_text())}
        for name, p in self.tracked().items():
            if name in have:
                u, g, m = have[name]
                _write(p, (d / name).read_text(), m, uid=u, gid=g)
            else:
                p.unlink(missing_ok=True)

    def language(self):
        return _owner_language(self.box.owner_file)


PATCH_JS = r"""
import fs from 'node:fs';
const src=fs.readFileSync(process.argv.at(-1),'utf8');
const mod=await import('data:text/javascript;base64,'+Buffer.from(%s).toString('base64'));
const st=mod.inspect(src);
process.stdout.write(JSON.stringify({state:st.state,text:st.state==='patchable'?mod.patch(src):undefined}));
"""


def _json(p):
    try:
        d = json.loads(Path(p).read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _own(p, uid, gid):
    try:
        os.chown(p, uid, gid)
    except (PermissionError, OSError):
        pass


def _uid(name):
    import pwd
    try:
        return pwd.getpwnam(name).pw_uid
    except KeyError:
        return 0


def _gid(name):
    import grp
    try:
        return grp.getgrnam(name).gr_gid
    except KeyError:
        return 0


def _write(path, text, mode, uid=None, gid=None, like=None):
    path = Path(path)
    if like is not None:
        st = Path(like).stat()
        uid, gid = st.st_uid, st.st_gid
    fd, tmp = tempfile.mkstemp(prefix='.voice-', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'w') as f:
            f.write(text)
            f.flush(); os.fsync(f.fileno())
        os.chmod(tmp, mode)
        if uid is not None:
            _own(tmp, uid, gid if gid is not None else uid)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


# ---------------------------------------------------------------- checks that change nothing
def cell_number(value):
    d = re.sub(r'\D', '', str(value or ''))
    d = '1' + d if len(d) == 10 else d
    n = '+' + d
    if not PS.US_NUMBER.fullmatch(n):
        raise VoiceError('Write your own cell phone number, a US number with its area code: (614) 555-0123.')
    return n


def check_number(host, number, takeover=False):
    """Quick checks with Twilio: the page asks for these at once, and the run repeats them."""
    s = PS.saved(host.voice)
    t = PS.client(host.voice, host.opener)
    acct = t.account()
    if acct['trial']:
        raise VoiceError('This is a Twilio trial account. Twilio plays its own message on trial calls and connects only numbers you '
                         'verified, so calls cannot work yet. Add a payment method (Twilio Console › Upgrade), press "Connect and '
                         'check" here again, then turn calls on.')
    if acct['status'] and acct['status'] != 'active':
        raise VoiceError('Your Twilio account is %s, not active.' % acct['status'])
    owned = {n['number']: n for n in t.numbers()}
    line = number or s.get('from_number') or (next(iter(owned)) if len(owned) == 1 else None)
    if not line:
        raise VoiceError('Choose the assistant\'s number first (step 2).')
    n = owned.get(line)
    if not n:
        raise VoiceError('%s is not on the connected Twilio account.' % PS.pretty(line))
    if not n['voice']:
        raise VoiceError('%s cannot take voice calls. Choose another number.' % PS.pretty(line))
    if n['routed_elsewhere']:
        raise VoiceError('%s is routed to a Twilio app or trunk. Remove that in the Twilio Console first.' % PS.pretty(line))
    url = host.public_base() + WEBHOOK
    other = re.match(r'https?://([^/]+)' + re.escape(WEBHOOK), n['webhook'] or '')
    if other and n['webhook'] != url and not takeover:
        raise VoiceError('%s already answers for another PROCURATOR server (%s). Turning it on here takes it away from that server. '
                         'Use another number, or tick "Move it here".' % (PS.pretty(line), other.group(1)))
    return line


def preflight(host, number, cell, takeover=False):
    config = host.read_config()
    if not host.SC.owner_configured(host.box.owner_file):
        raise VoiceError('Pair Telegram first (the setup page): calls are approved and reported there.')
    cell = cell_number(cell)
    line = check_number(host, number, takeover)
    if cell == line:
        raise VoiceError('That is the assistant\'s own number. Write your own cell phone.')
    here = host.SC.gateway_line(host.box)
    if here and here != line:
        raise VoiceError('Calls are already on here with %s. Turn calls off first, then turn them on with the new number.' % PS.pretty(here))
    host.openai()
    if host.call_open():
        raise VoiceError('A phone call is in progress (or could not be checked). Try again after it.')
    return config, line, cell


# ---------------------------------------------------------------- on and off
def activate(host, number, cell, takeover=False):
    host.progress('working', 'check')
    try:
        config, line, cell = preflight(host, number, cell, takeover)
        if not host.box.gateway_running():
            raise VoiceError('The assistant is not running. Start it first (sudo procurator doctor shows why).')
        host.check_voice()
        target = build(config, line, cell, host.public_base(), host.root, host.box.owner_file)
    except PS.PhoneError as e:
        host.progress('failed', 'check', error=str(e))
        raise
    except host.SC.SetupError as e:
        host.progress('failed', 'check', error=str(e))
        raise VoiceError(str(e)) from None
    keep = host.backup()
    step, note = 'plugin', None
    try:
        host.progress('working', step)
        host.install_plugin()
        fixed = host.patch_endcall()
        step = 'settings'
        host.progress('working', step)
        host.write_files(line, cell, host.language())
        now = host.read_config()                 # the plugin install writes its own record into the config
        host.apply(batch(now, build(now, line, cell, host.public_base(), host.root, host.box.owner_file)))
        step = 'restart'
        host.progress('working', step)
        host.restart_gateway()
        host.bridge_service('restart')
        step = 'verify'
        host.progress('working', step)
        for url in ('http://127.0.0.1:%d%s' % (BRIDGE_PORT, WEBHOOK), host.public_base() + WEBHOOK):
            code = host.wait_refused(url)
            if code != 401:
                raise VoiceError(('The phone service did not start on this server (answer: %s).' if '127.0.0.1' in url else
                                  'The phone service runs, but this server\'s public address does not reach it (answer: %s).') % code)
        step = 'twilio'
        host.progress('working', step)
        PS.wire(line, host.public_base(), state=host.voice, opener=host.opener, probe=host.probe, gateway_line=line)
        if not fixed:
            note = 'The fix that keeps the voice from being cut off at the end of a call was not applied (this version of the phone service is not known).'
    except BaseException as e:
        why = str(e) if isinstance(e, (PS.PhoneError, host.SC.SetupError)) else 'An unexpected error (%s).' % type(e).__name__
        undo(host, keep, why)
        raise VoiceError(why) from None
    host.progress('on', None, line=line, cell_last4=cell[-4:], note=note,
                  message='Calls are on. %s rings your assistant.' % PS.pretty(line))
    return {'line': line, 'note': note}


def undo(host, keep, why):
    """Every file back, the assistant restarted as it was. Twilio was not changed: pointing the number is the last step, and
    phone_setup.set_webhook reads it back."""
    host.progress('working', 'undo')
    was_on = is_on(_json(keep / 'openclaw.json'))
    clean, tail = True, 'Everything is back as it was.'
    try:
        host.box.stop_gateway()
    except Exception:
        clean = False
    try:
        host.restore(keep)
        host.restart_gateway()
        if not was_on and is_on(host.read_config()):
            # 0.59.3: OpenClaw takes a settings file that shrank to under half for a damaged one and puts its own backup back when it
            # starts ("Config auto-restored from backup"; seen on 2026.10.9), and the backup had calls on. Its own command is believed.
            host.apply(CALLS_OFF)
            host.restart_gateway()
            tail = 'Calls are off, as before.'
        clean = was_on or not is_on(host.read_config())
    except Exception:
        clean = False
    try:
        host.bridge_service('stop' if not (host.bridge / 'settings.json').exists() else 'restart')
    except Exception:
        pass
    host.progress('failed', None, error=why, restored=clean, backup=str(keep),
                  tail=tail if clean else 'The assistant could not be put back by itself. Copies: %s' % keep)


def deactivate(host):
    """Calls off: the number goes back to what it did before, the phone service stops. Twilio stays connected (texts use it)."""
    config = host.read_config()
    line = host.SC.gateway_line(host.box)
    if not is_on(config):
        host.progress('off', None, message='Calls are off.')
        return {'line': None}
    if host.call_open():
        raise VoiceError('A phone call is in progress (or could not be checked). Try again after it.')
    host.progress('working', 'off')
    try:
        returned = PS.unwire(line, host.public_base(), state=host.voice, opener=host.opener)
        host.apply(CALLS_OFF)
        host.restart_gateway()
        host.bridge_service('stop')
        s = _json(host.bridge / 'settings.json')
        if s:
            s['receptionEnabled'] = False
            _write(host.bridge / 'settings.json', json.dumps(s, indent=1), 0o640, like=host.bridge / 'settings.json')
    except (PS.PhoneError, host.SC.SetupError) as e:
        host.progress('failed', None, error=str(e))
        raise VoiceError(str(e)) from None
    host.progress('off', None, line=line, message='Calls are off. %s' % returned)
    return {'line': line}


def options(root=None):
    """{'orders': bool, 'both': bool}: both on unless the owner turned them off. No secrets."""
    import setup_core as SC
    s = _json(Path(root or SC.INSTALL_DIR) / 'state' / 'procurator-voice' / 'settings.json')
    return {'orders': s.get('ownerOrders') is not False, 'both': s.get('greetBoth') is not False}


def set_options(host, orders=None, both=None):
    """Orders by phone, and the greeting in both languages. The phone plugin reads its file on every call, so nothing restarts but the
    small call bridge (it keeps the owner's own daily limit)."""
    f = host.phone / 'settings.json'
    s = _json(f)
    if not s.get('testNumber'):
        raise VoiceError('Turn on calls first (step 3).')
    for key, value in (('ownerOrders', orders), ('greetBoth', both)):
        if isinstance(value, bool):
            s[key] = value
    _write(f, json.dumps(s, indent=1), 0o600, like=f)
    b = host.bridge / 'settings.json'
    d = _json(b)
    if d and isinstance(orders, bool) and d.get('ownerOrders', True) is not orders:
        d['ownerOrders'] = orders
        _write(b, json.dumps(d, indent=1), 0o640, like=b)
        if is_on(_json(host.config)):
            host.bridge_service('restart')
    return options(host.root)


def status(web=None, root=None, now=time.time):
    """For the page: on, off, working or failed, with the last run's words. Reads files only."""
    import setup_core as SC
    root = Path(root or SC.INSTALL_DIR)
    p = _json(Path(web or SC.STATE_WEB) / 'setup' / 'voice-progress.json')
    on = is_on(_json(root / 'state' / 'openclaw.json'))
    if p.get('state') == 'working' and now() - float(p.get('at') or 0) < STALE_AFTER:
        return {'state': 'working', 'text': p.get('text')}
    out = {'state': 'on' if on else 'off', **options(root)}
    if p.get('state') == 'working':
        out['error'] = 'The last try did not finish (the server may have restarted). Try again.'
    elif p.get('state') == 'failed':
        out['error_parts'] = [x for x in (p.get('error'), p.get('tail')) if x]        # the page translates each by itself
        out['error'] = ' '.join(out['error_parts'])
    if on and p.get('state') == 'on' and p.get('note'):
        out['note'] = p['note']
    return out


def start(host, verb, **kw):
    """Run it on its own (systemd-run), so neither the page's time limit nor the web service's restart cuts it off."""
    p = _json(host.progress_file)
    if p.get('state') == 'working' and host.now() - float(p.get('at') or 0) < STALE_AFTER:
        raise VoiceError('The phone service is already being set up. Wait for it to finish.')
    args = ['/usr/bin/python3', str(host.root / 'integrations' / 'web' / 'voice_setup.py'), verb]
    if verb == 'on':
        args += ['--cell', kw['cell'], '--number', kw['number']] + (['--move'] if kw.get('takeover') else [])
    host.progress('working', 'check' if verb == 'on' else 'off')
    try:
        host.box.run(['systemd-run', '--unit', '%s-%d' % (UNIT, int(host.now())), '--collect', '--no-block', '--working-directory', str(host.root),
                      '--setenv=PROCURATOR_INSTALL_DIR=%s' % host.root] + args, timeout=60)
    except host.SC.SetupError as e:
        host.progress('failed', None, error=str(e))
        raise
    return {'state': 'working'}


def main(argv=None):
    ap = argparse.ArgumentParser(prog='procurator calls', description='Phone calls and voicemail: on, off or status.')
    ap.add_argument('verb', choices=['on', 'off', 'status', 'orders', 'greeting'])
    ap.add_argument('value', nargs='?', choices=['on', 'off', 'both', 'one'], help='for "orders" (on, off) and "greeting" (both, one)')
    ap.add_argument('--cell', help='your own cell phone, +1 and 10 digits')
    ap.add_argument('--number', default=None, help='the assistant\'s Twilio number (default: the one chosen on the Phone page)')
    ap.add_argument('--move', action='store_true', help='take the number from another PROCURATOR server that uses it')
    a = ap.parse_args(argv)
    import setup_core as SC
    if a.verb == 'status':
        s = status()
        print('Calls: %s%s' % (s['state'], ' · ' + s['error'] if s.get('error') else ''))
        if s['state'] == 'on':
            print('Orders by phone from your own cell: %s · greeting in %s' % ('on' if s['orders'] else 'off', 'both languages' if s['both'] else 'one language'))
        return 0
    if os.geteuid() != 0:
        print('Run it with sudo.')
        return 1
    host = Host(SC.Box())
    try:
        if a.verb in ('orders', 'greeting'):
            if a.value not in (('on', 'off') if a.verb == 'orders' else ('both', 'one')):
                print('Write: sudo procurator calls %s' % ('orders on|off' if a.verb == 'orders' else 'greeting both|one'))
                return 1
            o = set_options(host, **({'orders': a.value == 'on'} if a.verb == 'orders' else {'both': a.value == 'both'}))
            print('Orders by phone: %s · greeting in %s.' % ('on' if o['orders'] else 'off', 'both languages' if o['both'] else 'one language'))
        elif a.verb == 'on':
            if not a.cell:
                cur = _json(host.phone / 'settings.json').get('testNumber')
                if not cur:
                    print('Add your own cell phone: sudo procurator calls on --cell +16145550123')
                    return 1
                a.cell = cur
            r = activate(host, a.number, a.cell, a.move)
            print('Calls are on: %s. Test: /calltest in Telegram.' % PS.pretty(r['line']))
        else:
            deactivate(host)
    except VoiceError as e:
        print('Not done: %s' % e)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
