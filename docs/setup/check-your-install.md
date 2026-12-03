---
title: Check your install
product: core
release: 0.56.1
status: tested
audience: owner
---
# Check your install

A healthy box shows the same few things every time. Check them after installing, after an upgrade, and whenever something feels off.

## In the dashboard
Send `/panel` to your bot for a sign-in link, or open the dashboard with your passkey.

| Where | Healthy | If not |
|---|---|---|
| **Setup** | AI model key *ready*, Telegram *paired to you*; the rest *optional* or *needed* with one next step each | Follow the step shown on that line |
| **Overview › Needs your attention** | Empty, or only things you expect (a card waiting, a machine to update) | Open the item; each says what to do |
| **Machines** | Each computer *online*, *up to date*, vault *paired* if you use it | *update needed*: run that computer's installer again. *offline*: see [Several computers](several-computers.md) |
| **Usage** | Today's cost within your budget | Lower effort or switch the model with `/ai` |

## In the chat
- Say hi. A reply within a few seconds means the gateway, the model key and the chat bot work.
- Ask "which computers can you use?". The answer lists each machine and its state.
- `/manual status` shows what is proven, tested and not proven in your release.

## On the server (operators)
Open the server's console or `ssh root@YOUR_SERVER`, then:

```bash
cd /opt/procurator && ./bin/assistant status      # the gateway container and its health
systemctl status procurator-web --no-pager        # the web broker (also procurator-mail, procurator-voice)
journalctl -u procurator-web -n 50 --no-pager     # its last 50 log lines
```

A running gateway reports *healthy*; each broker reports *active (running)*. An error in the last log lines names the part that failed.

The project's deploy test battery (`bin/test-deployment.sh`, about 40 checks of services, sockets, the owner-only gates, the never-list and each computer's version) is written for the maintainers' own deploy route. **Not in this release:** running it against a box set up with `install.sh`.

## Not in this release
A `procurator doctor` command and a support bundle. Until then, the dashboard and the deploy test above are the checks.
