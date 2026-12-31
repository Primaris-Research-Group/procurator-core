#!/usr/bin/env python3
"""Build the one-file home browser installers, with browser_worker.py the Node driver (web-plugin/runner.cjs) and the vault's machine side (1.3.0) embedded:
  dist/install-procurator-browser-wsl.sh   Windows PC (inside Ubuntu on WSL2)
  dist/install-procurator-browser-mac.sh   Mac (1.2.0, web 0.35.0)
Run after changing the worker, the driver or a template:
  python3 integrations/browser-worker/bundle.py"""
import base64, gzip, io, os, re, sys, tarfile, textwrap, time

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


def sync_hands():
    """1.9.9: hands.cjs (a picture, the mouse, the keys) is used by both drivers. The vault driver loads the file; runner.cjs travels
    as one file, so it carries a copy between hands:begin and hands:end. hands.test.cjs holds the two equal."""
    path = os.path.join(HERE, '..', 'web-plugin', 'runner.cjs')
    src, run = open(os.path.join(HERE, 'hands.cjs'), encoding='utf-8').read().strip(), open(path, encoding='utf-8').read()
    a, b = run.index('/* hands:begin'), run.index('/* hands:end */')
    new = run[:run.index('\n', a) + 1] + src + '\n' + run[b:]
    if new != run:
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(new)
        print('wrote', path, '(the hands block)')


sync_hands()
if '--hands' in sys.argv:
    sys.exit(0)
worker = open(os.path.join(HERE, 'browser_worker.py'), 'rb').read()
runner = open(os.path.join(HERE, '..', 'web-plugin', 'runner.cjs'), 'rb').read()
version = re.search(rb"VERSION = '([^']+)'", worker).group(1).decode()
# 1.3.0: the vault's machine side travels as one small archive: its module, the passkey verifier it shares with the dashboard,
# and the driver that types. Built with fixed times so the installer only changes when a file does.
buf = io.BytesIO()
with gzip.GzipFile(fileobj=buf, mode='wb', mtime=0) as gz, tarfile.open(fileobj=gz, mode='w') as tar:
    for name, src in (('vault_machine.py', os.path.join(HERE, 'vault_machine.py')), ('vault_import.py', os.path.join(HERE, 'vault_import.py')), ('webauthn.py', os.path.join(HERE, '..', 'web', 'webauthn.py')),
                      ('vault_driver.cjs', os.path.join(HERE, 'vault_driver.cjs')),
                      # 1.9.9: a picture, the mouse and the keys; and the sign-in at marks the owner approved on a picture
                      ('hands.cjs', os.path.join(HERE, 'hands.cjs')), ('point_vault.cjs', os.path.join(HERE, 'point_vault.cjs')),
                      ('signin_map.cjs', os.path.join(HERE, 'signin_map.cjs')),
                      # 1.9.2: sign-in pages in Spanish; the phrases are the server's own table
                      ('signin_words.cjs', os.path.join(HERE, 'signin_words.cjs')), ('signin_words.json', os.path.join(HERE, '..', 'web', 'signin_words.json')),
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
# 0.57.5 (worker 1.8.1): the Windows installer, one double-click file. A short cmd header starts Windows PowerShell on the part of
# this same file after the #PS1START line, which carries the WSL installer above (base64) and runs it inside Ubuntu.
wsl = open(os.path.join(HERE, 'dist', 'install-procurator-browser-wsl.sh'), 'rb').read()
HEADER = (
    '@echo off\r\n'
    'rem PROCURATOR for Windows %s: sets up this PC as a home browser for your PROCURATOR server. Double-click to run.\r\n'
    'setlocal\r\n'
    'set "PROCURATOR_SELF=%%~f0"\r\n'
    'set "PROCURATOR_ARGS=%%*"\r\n'
    'powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$t=[IO.File]::ReadAllText($env:PROCURATOR_SELF);$i=$t.IndexOf(\'#\'+\'PS1START\');& ([ScriptBlock]::Create($t.Substring($i)))"\r\n'
    'set rc=%%errorlevel%%\r\n'
    'echo.\r\n'
    'pause\r\n'
    'exit /b %%rc%%\r\n') % version
ps = open(os.path.join(HERE, 'winpkg', 'procurator-windows.ps1.in')).read().replace('__VERSION__', version)
first, rest = ps.split('\n', 1)
ps = first + '\n$InstallerB64 = \'' + base64.b64encode(wsl).decode() + '\'\n' + rest
path = os.path.join(HERE, 'dist', 'PROCURATOR-for-Windows.cmd')
with open(path, 'wb') as f:
    f.write(HEADER.encode() + ps.replace('\r\n', '\n').replace('\n', '\r\n').encode())
print('wrote', path, '(browser worker', version + ')')

