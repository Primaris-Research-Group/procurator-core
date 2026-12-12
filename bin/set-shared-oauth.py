#!/usr/bin/env python3
"""Write config/oauth-shared.json: the publisher's shared sign-in app (0.57.4, plan C1). Run by the PUBLISHER when preparing a
release (or on a server that should use the shared app before a release ships it), not by each user.

    python3 bin/set-shared-oauth.py --relay https://auth.assistant.example.com --google-client-id ID.apps.googleusercontent.com
    (the client secret is asked for, hidden)

The shared client's secret ships with every server, as it does for any self-hosted app that uses one shared web client. What
protects a sign-in is the server's own PKCE verifier, the relay's registration check and Google's consent screen. If the secret
must be rotated: make a new secret in Google Cloud, run this again, ship the release; the old secret is then deleted in Google
Cloud. A server with its own client (bin/set-oauth-client.sh google) never uses this file.
"""
import argparse
import getpass
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main(argv=None):
    ap = argparse.ArgumentParser(description='write config/oauth-shared.json')
    ap.add_argument('--relay', required=True)
    ap.add_argument('--google-client-id', required=True)
    ap.add_argument('--out', default=str(ROOT / 'config' / 'oauth-shared.json'))
    a = ap.parse_args(argv)
    if not re.fullmatch(r'https://[a-z0-9.-]+', a.relay.rstrip('/')):
        print('--relay is https://host (no path)'); return 2
    if not re.fullmatch(r'[0-9]+-[a-z0-9]+\.apps\.googleusercontent\.com', a.google_client_id):
        print('That does not look like a Google OAuth client id (NNN-xxxx.apps.googleusercontent.com)'); return 2
    secret = os.environ.get('PROCURATOR_SHARED_GOOGLE_SECRET') or getpass.getpass('Google client secret (hidden): ').strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]{16,80}', secret):
        print('That does not look like a client secret.'); return 2
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix('.tmp')
    tmp.write_text(json.dumps({'relay': a.relay.rstrip('/'), 'google': {'client_id': a.google_client_id, 'client_secret': secret}}, indent=1) + '\n')
    os.chmod(tmp, 0o644)
    os.replace(tmp, out)
    print('Wrote %s. Servers with this file sign in to Google through %s.' % (out, a.relay))
    return 0


if __name__ == '__main__':
    sys.exit(main())
