---
title: Check your install
product: core
release: 0.57.5
status: tested
audience: owner
---
# Check your install

A healthy box shows the same few things every time. Check them after installing, after an upgrade, and whenever something feels off.

## In the dashboard
Send `/panel` to your bot for a sign-in link, or open the dashboard with your passkey.

| Where | Healthy | If not |
|---|---|---|
| **Setup** | Press **Check everything**: it tests each of the fifteen parts live (keys, HTTPS, Telegram, mail). Server, AI model key, Telegram and passkey say *done*; the rest say *done*, *optional* or *to do* with one next step each | Follow the step shown on that line. *Needs attention* means a part was set up and is now failing or incomplete |
| **Overview › Needs your attention** | Empty, or only things you expect (a card waiting, a machine to update) | Open the item; each says what to do |
| **Machines** | Each computer *online*, *up to date*, vault *paired* if you use it | *update needed*: run that computer's installer again. *offline*: see [Several computers](several-computers.md) |
| **Usage** | Today's cost within your budget | Lower effort or switch the model with `/ai` |

## In the chat
- Say hi. A reply within a few seconds means the gateway, the model key and the chat bot work.
- `/setup` shows the same list as the dashboard's Setup page; `/setup check` runs the live tests.
- Ask "which computers can you use?". The answer lists each machine and its state.
- `/manual status` shows what is proven, tested and not proven in your release.

## On the server (operators)
Open the server's console or `ssh root@YOUR_SERVER`. One command checks every part live and prints the fix for whatever fails:

```bash
sudo procurator doctor
```

For a closer look:

```bash
sudo procurator status                            # the gateway container and its health
systemctl status procurator-web --no-pager        # the web broker (also procurator-mail, procurator-voice)
journalctl -u procurator-web -n 50 --no-pager     # its last 50 log lines
```

A running gateway reports *healthy*; each broker reports *active (running)*. An error in the last log lines names the part that failed.

The project's deploy test battery (`bin/test-deployment.sh`, about 40 checks of services, sockets, the owner-only gates, the never-list and each computer's version) is written for the maintainers' own deploy route. **Not in this release:** running it against a box set up with `install.sh`.

## Status
**Tested.** The Setup page, `/setup`, `procurator setup` and `procurator doctor` (0.57.4) have automated tests and run on the maintainer's server; the Setup page has also taken three new owners from the setup link to a working server (December 22 to 28), with help.

## Not in this release
A support bundle (one file with the versions and logs a helper needs, with your data left out). Until then, `sudo procurator doctor` and the log lines above are what to send when you ask for help.
