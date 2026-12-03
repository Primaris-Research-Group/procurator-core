# Mac browser node: Phase 0 spike

Answers the questions in `claude/PROCURATOR_MAC_BROWSER_NODE_BUILD_PLAN_2026-11-15.md` §3 and picks the sign-in route.

Run on the Mac, in Terminal, from the repo:

```bash
bash integrations/browser-worker/mac-spike/run-spike.sh
```

Recommended: add one real agent site so Q2 is tested on HTTPS too (the local test site is plain http, where Chrome may wait for a click before filling):

```bash
bash integrations/browser-worker/mac-spike/run-spike.sh --real https://www.hotels.com/login
```

For a real site, import its login into the spike Chrome when asked (export from your everyday Chrome, keep only that row, delete the file after). `--submit` also presses Sign in there.

What happens:
1. A local fake site starts on `localhost:8765` with a random one-time password.
2. A separate Chrome opens with its own profile (your everyday Chrome is untouched) at the password import page. You import the generated file once.
3. The script checks, for one-page and two-page sign-ins, whether Chrome fills the login while the driver is attached: on load, after a click in the field, or after picking the first suggestion.
4. It restarts that Chrome and checks the sign-in survived.
5. It writes `~/Procurator/browser/spike/result.json` (lengths and yes/no only, no passwords), prints the route (B: Chrome's password manager, A: Mac keychain vault), and deletes the spike profile (`--keep` keeps it).

Send `result.json` to the build team.
