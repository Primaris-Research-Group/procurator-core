#!/usr/bin/env python3
"""Build the one-file home browser installers, with browser_worker.py the Node driver (web-plugin/runner.cjs) and the vault's machine side (1.3.0) embedded:
  dist/install-procurator-browser-wsl.sh   Windows PC (inside Ubuntu on WSL2)
  dist/install-procurator-browser-mac.sh   Mac (1.2.0, web 0.35.0)
Run after changing the worker, the driver or a template:
  python3 integrations/browser-worker/bundle.py"""
import base64, gzip, io, os, re, tarfile, textwrap, time

HERE = os.path.dirname(os.path.abspath(__file__))


def droplet():
    # Dec 3 (distribution), as the builder's installer since 0.47.7: the server the installer connects to is PROCURATOR_HOST,
    # else config/local.env (the admin's own file, never committed or exported), else '' (the installer then reuses the
    # server this machine already has, or asks).
    if os.environ.get('PROCURATOR_HOST'):
        return os.environ['PROCURATOR_HOST'].strip()
    try:
        for line in open(os.path.join(HERE, '..', '..', 'config', 'local.env')):
            if line.startswith('PROCURATOR_HOST='):
                return line.split('=', 1)[1].strip().strip('"').strip("'")
    except OSError:
        pass
    return ''
worker = open(os.path.join(HERE, 'browser_worker.py'), 'rb').read()
runner = open(os.path.join(HERE, '..', 'web-plugin', 'runner.cjs'), 'rb').read()
version = re.search(rb"VERSION = '([^']+)'", worker).group(1).decode()
# 1.3.0: the vault's machine side travels as one small archive: its module, the passkey verifier it shares with the dashboard,
# and the driver that types. Built with fixed times so the installer only changes when a file does.
buf = io.BytesIO()
with gzip.GzipFile(fileobj=buf, mode='wb', mtime=0) as gz, tarfile.open(fileobj=gz, mode='w') as tar:
    for name, src in (('vault_machine.py', os.path.join(HERE, 'vault_machine.py')), ('webauthn.py', os.path.join(HERE, '..', 'web', 'webauthn.py')),
                      ('vault_driver.cjs', os.path.join(HERE, 'vault_driver.cjs')),
                      ('signin_map.cjs', os.path.join(HERE, 'signin_map.cjs')),
                      # 1.5.0: the Okta adapter the driver loads
                      ('okta_flow.cjs', os.path.join(HERE, 'okta_flow.cjs')), ('okta_steps.cjs', os.path.join(HERE, 'okta_steps.cjs'))):
        data = open(src, 'rb').read()
        info = tarfile.TarInfo(name); info.size, info.mode, info.mtime = len(data), 0o600, 0
        tar.addfile(info, io.BytesIO(data))
vault = buf.getvalue()
wrap = lambda b: '\n'.join(textwrap.wrap(base64.b64encode(b).decode(), 76))
# The header carries the release date from RELEASE.json, not today's date, so the bundles regenerate byte for byte on any day
# (CI's "installer bundles are fresh" check). Outside a release tree the date falls back to today.
try:
    import json
    RELEASED = json.load(open(os.path.join(HERE, '..', '..', 'RELEASE.json')))['released']
except (OSError, KeyError, ValueError):
    RELEASED = time.strftime('%Y-%m-%d')
os.makedirs(os.path.join(HERE, 'dist'), exist_ok=True)
for template, name in (('install-wsl.sh.in', 'install-procurator-browser-wsl.sh'), ('install-mac.sh.in', 'install-procurator-browser-mac.sh')):
    out = (open(os.path.join(HERE, template)).read().replace('__HOST__', droplet()).replace('__WORKER_B64__', wrap(worker)).replace('__RUNNER_B64__', wrap(runner)).replace('__VAULT_B64__', wrap(vault))
           .replace('__VERSION__', version).replace('__DATE__', RELEASED))
    path = os.path.join(HERE, 'dist', name)
    with open(path, 'w', newline='\n') as f:
        f.write(out)
    os.chmod(path, 0o755)
    print('wrote', path, '(browser worker', version + ')')
