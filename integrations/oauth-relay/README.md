# PROCURATOR OAuth relay and the shared Google app (0.57.4)

One fixed sign-in return address for every PROCURATOR server, so one Google app (the Primaris Research Group app) can serve them all. The relay only forwards the browser back to the server that started the sign-in. It never sees a token. The code is exchanged on the server, with that server's own PKCE verifier.

## 1. The relay droplet (once)
1. DigitalOcean: create the smallest Ubuntu 24.04 droplet (1 GB is enough) with your SSH key.
2. Namecheap › assistant.example.com › Advanced DNS: add an **A record**, host `auth`, value the droplet's IPv4. Wait until `dig +short auth.assistant.example.com` shows it.
3. Copy this folder to the droplet and run `sudo bash install-relay.sh auth.assistant.example.com`.
4. Check: `curl https://auth.assistant.example.com/health` answers `{"ok":true}`.

## 2. The Google app (Google Cloud console, the PRG project)
1. **APIs & Services › Library:** enable the Gmail API, Google Calendar API, Google Tasks API, People API and Google Drive API.
2. **OAuth consent screen:**
   - user type **External**;
   - app name "PROCURATOR";
   - support email, plus the homepage and privacy policy on assistant.example.com;
   - authorized domain `assistant.example.com`;
   - scopes: `openid`, `email`, `profile`, `calendar`, `contacts.readonly`, `tasks`, `gmail.send`, `drive.file`. All are sensitive; none is restricted, so no CASA assessment.
3. **Publishing: press Publish app** (status "In production"). Do not leave it in Testing: there, every sign-in expires after 7 days and the user must connect Google again each week. A published app that is not yet verified shows an "unverified app" screen once (Advanced › Continue) and is capped at 100 users, which is enough for the pilot (decided Dec 11: about 20 users for 4–6 weeks). Submit for verification later (scope justifications and a demo video; it takes weeks), when the pilot nears 80 users.
4. **Credentials › Create credentials › OAuth client ID:** type **Web application**, name "PROCURATOR shared". Authorized redirect URI: `https://auth.assistant.example.com/oauth/callback` (only that one).
5. On the release machine: `python3 bin/set-shared-oauth.py --relay https://auth.assistant.example.com --google-client-id <client id>` (it asks for the secret). The file `config/oauth-shared.json` ships with the release.

## What each server does
- With `config/oauth-shared.json` and no client of its own, Settings › Connections › Google starts the sign-in with the shared client. Before the first sign-in, and then once a week, the server registers with the relay. The relay checks that the server answers at its own address with a proof made from the server's secret, then remembers that address.
- A server with its own client (`bin/set-oauth-client.sh google`) keeps using it, with its own return address.

## Limits
- The shared client's secret travels with every release, as with any self-hosted app that shares one web client. Rotate it in Google Cloud if needed, then ship a release.
- Until Google verifies the app, users see the "unverified app" screen and the app is capped at 100 users.
- If the relay is down, Google sign-in stops for servers on the shared app, but tokens they already hold keep working.
