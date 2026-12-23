#!/usr/bin/env python3
"""Save this server's Google client (0.60.0): sudo procurator google-client

Asks for the client ID and the client secret of a "Web application" client made in Google Cloud › Clients, and saves them where the
dashboard's Connect Google reads them. The secret is not shown while it is typed, and never printed. The same form is on
Settings › Connections › Google. Prints the address Google Cloud must have under "Authorized redirect URIs"."""
import getpass
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'integrations' / 'web'))


def main(ask=input, hidden=getpass.getpass, state=None):
    import setup_core
    from accounts import GOOGLE_OAUTH
    from oauth_store import OAuthError, OAuthStore
    if state is None and os.geteuid() != 0:
        print('Run it with sudo.')
        return 1
    env = setup_core.read_env(setup_core.INSTANCE_ENV)
    base = env.get('PROCURATOR_PUBLIC_BASE') or ('https://' + env['DOMAIN'] if env.get('DOMAIN') else '')
    if base:
        print('In Google Cloud, the client needs this address under "Authorized redirect URIs":\n  %s/assistant/dashboard/oauth/callback' % base.rstrip('/'))
    state = Path(state or setup_core.STATE_WEB)
    store = OAuthStore(str(state / 'google-client-check.sqlite3'), secrets_dir=state / 'secrets', providers={'google': GOOGLE_OAUTH})
    try:
        store.save_client('google', ask('Client ID: '), hidden('Client secret (hidden while you type): '))
    except OAuthError as e:
        print('Not saved: %s' % e)
        return 1
    finally:
        for f in state.glob('google-client-check.sqlite3*'):
            f.unlink(missing_ok=True)
    print('Saved. Next: dashboard › Settings › Connections › Google › Connect Google.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
