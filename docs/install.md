---
title: Install on a server
product: core
release: 0.59.14
status: partly proven
audience: owner
---
# Install PROCURATOR

About 20 minutes, most of it waiting. You need a credit card for the server, a phone with Telegram, and a computer with a browser.

You paste two lines once, in step 2. Everything after that happens on web pages, on your phone, and in an installer you double-click.

| Step | Where | Time |
|---|---|---|
| [1. Rent a small server](#1-rent-a-small-server-5-minutes) | Your provider's website | 5 minutes |
| [2. Run the installer](#2-run-the-installer-10-minutes) | The server's console: two lines to paste | 10 minutes |
| [3. Open the setup link](#3-open-the-setup-link-5-minutes-in-your-browser) | Your browser and your phone | 5 minutes |
| [4. Add your Mac or PC](#4-add-your-mac-or-pc-5-minutes-each) | A downloaded installer and one approval on your phone | 5 minutes each |
| [5. Finish from the Setup guide](#5-finish-from-the-setup-guide) | Your dashboard | As you need each part |

### Which screen is this?

Three screens take part, and they look alike. Check the screen before you paste or open anything.

| What | Which screen | How you know it | Never |
|---|---|---|---|
| The two install lines, and every `sudo procurator …` line | **The server's console**: your provider's website › your server › **Console** | The line starts with `root@` | In the Terminal of your own Mac or PC. If you do it on a Mac by mistake, the installer says so and changes nothing |
| The setup link (four steps) | **Your phone**, or the browser of any computer. The phone is easiest: Telegram and the passkey are there | The page says PROCURATOR, on your server's address | In a chat, an email or a screenshot. Whoever opens it becomes the owner |
| The Mac or Windows installer | **The computer you are adding** | A file you download and double-click. Its window asks for the **join line** | On the server |
| The join line (address, space, code) | **The installer's window** on that computer. You make it on the dashboard: **Machines › Add a computer** | It starts with `https://` and ends with a code | In the server's console |
| Commands that start with `/` | **Telegram**, one per message | Your bot answers | In a console |

## 1. Rent a small server (5 minutes)

Any provider that gives you an **Ubuntu 24.04** server with a public address works. On DigitalOcean: **Create › Droplets › Ubuntu 24.04 › Basic › Regular, 4 GB** ($24/month; choose 8 GB for PROCURATOR-X) › set a root password › **Create Droplet**. Copy its IP address.

You do **not** need your own domain: the installer gives the server a free HTTPS address (`<your-ip>.sslip.io`). If you have one, point an A record at the server and pass `--domain`.

Sizes, ports and what the installer checks before it changes anything: [Requirements](setup/requirements.md).

## 2. Run the installer (10 minutes)

Open the server's console (DigitalOcean: your droplet › **Console**; or `ssh root@YOUR_IP` from a Mac Terminal). The prompt should start with `root@`: these lines install a server, so they do not belong in your own computer's Terminal. Paste them:

```bash
curl -fsSL https://raw.githubusercontent.com/Primaris-Research-Group/procurator-core/main/bin/install.sh -o install.sh
sudo bash install.sh --repo https://github.com/Primaris-Research-Group/procurator-core.git
```

Add `--domain box.yourdomain.com` if you have your own domain. The one-line form works too (`curl -fsSL …/install.sh | sudo bash -s -- --repo …`): the installer runs nothing until all of it has arrived.

**Language / Idioma.** On a new server the installer first asks: 1) English, 2) Español. Everything after that, the setup page included, is in that language. **En español sin preguntas:** añada `--lang es` al final de la segunda línea. Para cambiar después: `/language es` en Telegram, o `sudo procurator language es` en el servidor. [Guía en español](setup/spanish.md#espanol).

It installs Docker, the gateway, the brokers and the dashboard, turns on HTTPS, and ends by printing a **one-time setup link**:

```
  PROCURATOR  ·  installed
  One step left — open this link in your browser:

      https://203-0-113-10.sslip.io/assistant/dashboard/setup/…
```

**The link is a key.** Whoever opens it becomes the owner of the server, so do not photograph it or paste it anywhere. If someone else has seen it, `sudo procurator setup-link` makes a new one, with a code to scan, and the old one stops working.

The installer runs one at a time: a second copy pasted while it works is refused, and nothing is changed twice.

It also installs one command for the server's own chores, `sudo procurator` ([below](#the-procurator-command)).

## 3. Open the setup link (5 minutes, in your browser)

The page has four steps:

1. **Your AI model key.** It links to console.anthropic.com › API keys. Make a key, paste it, and the page checks it.
2. **Your Telegram bot.** The page walks you through @BotFather on your phone: `/newbot`, a name, then a username ending in `bot`. Paste the token BotFather sends, and the page shows your bot's name.
3. **Connect your phone.** Tap **Open my bot in Telegram** on your phone and press **Start**. The page then asks **Is this you?** with the name, user name and photo of the Telegram account that pressed Start. Look at it: a new phone number can open the account of whoever had that number before. Press **Yes** only for your own account; **No** forgets it and starts this step again. After that the bot messages you: *"PROCURATOR is set up and you are its owner."* If the button does nothing on a computer without Telegram, do it on your phone: the page has a code to scan and a line to send by hand.
4. **Your passkey.** The page makes a one-time link and shows it as a button and as a code to scan. Create the passkey **on the phone you will sign in with**, then download your recovery codes. The passkey is what approves vault sign-ins and anything on the dashboard that grants access. **You're set up** appears only when the passkey exists, or when you choose **Finish without a passkey**.

Then say hi to your bot. It asks a few short questions, one at a time: what to call you, how to refer to you, your city, what you do, what you want help with first, and your main email. Say "skip" to pass on any of them. Send `/welcome` any time to redo it.

You never type a pairing code or look up a user id. Whoever presses Start with that one-time link becomes the only person the assistant listens to, and the Telegram channel is then locked to an allow-list containing just you. Do not paste a setup link or a passkey link into a chat: whoever opens it first holds what it gives.

## 4. Add your Mac or PC (5 minutes each)

The assistant browses on your own computers first: your sign-ins stay on them, and you can step in at the screen.

1. On your dashboard, open **Machines › Add a computer** and press **Make a join code** (it works once, for 15 minutes).
2. On the computer, download and run its installer:
    - **Mac:** [PROCURATOR-for-Mac.pkg](https://github.com/Primaris-Research-Group/procurator-core/releases/latest/download/PROCURATOR-for-Mac.pkg). It brings its own Node.js and Python; Google Chrome is the one thing to install first.
    - **Windows:** [PROCURATOR-for-Windows.cmd](https://github.com/Primaris-Research-Group/procurator-core/releases/latest/download/PROCURATOR-for-Windows.cmd). It installs Ubuntu on WSL when the PC has none, then everything the worker needs inside it.
3. Paste the whole join line when the installer asks for it: address, space, code. If something is missing it says what, and asks again. If its window ends with **NOT FINISHED**, this computer is not added yet: open the installer again and paste a new join line.
4. The computer and your dashboard show the same **pairing code**. If they match, approve on your phone. That one approval adds the computer's browser and pairs it with your vault.

These are preview installers and are not signed yet, so macOS and Windows each ask you to confirm once: [Download the installers](setup/downloads.md) shows the two clicks, the checksums, and what the installers do. Step by step, with the shell installers for people who prefer a terminal: [Add a Mac](setup/add-a-mac.md), [Add a Windows PC](setup/add-a-windows-pc.md), [Several computers](setup/several-computers.md), [A shared Windows PC](setup/shared-windows-pc.md).

## 5. Finish from the Setup guide

Your dashboard's **Setup** page is one ordered list of fifteen parts. Each says **done** or gives its one next step, and **Check everything** tests each part live. The same list answers `/setup` in Telegram and `sudo procurator setup` on the server ([Setup](../integrations/web-plugin/manual/setup.md)).

Nothing below needs a terminal unless the row says so.

| Part | Where | What you need |
|---|---|---|
| Email | **Accounts** | iCloud: an app-specific password. Gmail, Yahoo, AOL: an app password. Each card has **Test read** and **Test send**. Details: [Connect accounts](setup/accounts-and-passkeys.md) |
| Google Calendar, Tasks, Contacts, Drive, Docs and sending from Gmail | **Settings › Connections › Google** | A Google sign-in. The server's administrator sets up the sign-in client once ([how](setup/accounts-and-passkeys.md#google-calendar-contacts-and-tasks)) |
| Your passwords | **Vault › Import on …** | An export file from Chrome, Apple Passwords or your password manager, on a paired computer. It is read on that computer only; you approve once with your passkey |
| A second model provider, Google Search, the cloud browser and other service keys | **Settings › API keys** | The key from each provider. It is checked where the provider allows a free check, saved on the server, and never shown again |
| Your details for forms | **Settings › Your details for forms** | Phone, address, date of birth, insurance IDs. The assistant sees only their names; the values are filled in on the server and never shown to the model |
| Phone calls, text messages and voicemail | **Setup › Phone** | Your own Twilio account (not a trial) and number, an OpenAI key for the call's voice, and your own cell number. Then **Turn on calls**, about 5 minutes ([Status](#status)) |
| Claude and ChatGPT working with your assistant | In the AI app: add a custom connector with your server's address | You approve the connection with your passkey. [Remote MCP connector](engineering/13-remote-mcp-connector.md) |
| PROCURATOR-X (code builds) | Its own repository | [Editions](editions.md) |
| Health and other experimental modules | Off by default | [Modules](modules.md) |

## The `procurator` command

On the server's console, for the few jobs that belong there:

| Command | What it does |
|---|---|
| `sudo procurator setup` | The Setup guide's list, with the next step for each part |
| `sudo procurator doctor` | The same with a live check of each part (HTTPS, the AI key, Telegram, mail) and the fix for each failure |
| `sudo procurator setup-link` | A fresh one-time setup link (`--reconfigure` for a new phone or a new bot) |
| `sudo procurator passkey-link` | A one-time link and its code, to add or replace a dashboard passkey |
| `sudo procurator language es` (or `en`) | The language PROCURATOR writes to you in (0.58.8); the same as `/language es` in Telegram |
| `sudo procurator machine add NAME 'KEY'` | Registers a computer from the line its shell installer prints; `machine list`, `machine remove NAME` |
| `sudo procurator machine add NAME 'KEY' --builder` | Registers a PROCURATOR-X builder (the workbench box, or a Windows PC's WSL builder) from the line its installer prints (0.58.6); `machine remove NAME --builder` |
| `sudo procurator status` | The gateway and its health; also `start`, `stop`, `version` |

## Prefer a terminal?

Every step above has one:

- **Setup:** when the installer asks, type `T` and press Enter, or run `sudo python3 /opt/procurator/bin/connect-accounts.py`. You get the same steps with hidden input.
- **Computers:** the shell installers in `integrations/browser-worker/dist/` and `sudo procurator machine add`.
- **Keys:** `bin/set-api-key.sh`, `bin/set-web-key.sh` and `bin/connect-browserbase.py` still work and save to the same places as **Settings › API keys**.

## Status

**Partly proven.**

- **Proven once, by hand.** On Dec 3, 2026 another person's server was installed from this repository (release 0.56.1, a fresh 4 GB server) and was in daily use until a new server replaced it on December 28: Telegram, the dashboard, a Mac, the vault, Gmail and Outlook reading. That run needed four fixes by hand.
- **Tested on every push.** Release 0.57.0 removed all four, and a fresh-install gate (`bin/install-gate.sh`, the `install-gate` workflow) now runs the whole installer, piped, on a new Ubuntu 24.04 machine on every push, checks the setup link, the gateway and the `procurator` command, runs the installer again as an upgrade, and a third time in Spanish.
- **Run by new owners, with the maintainer beside them.** Three people have set up a server from this repository and added a computer to it with a code: a Mac (December 22, 0.58.9) and a Windows PC (December 25, 0.59.3), both in Spanish, and a Windows PC (December 28, 0.59.14, a new server from the public line). What stopped the first two was fixed in 0.59.1 to 0.59.3. Nobody has done it from this guide alone yet.
- **Tested.** The Setup guide, joining a computer with a code, the Mac package, the Windows installer, the password import and the API keys page (0.57.4 and 0.57.5) have automated tests and are deployed on the maintainer's server.
- **Phone calls and Google on a new server.** Calls were turned on from the dashboard on two of those servers: on the first (December 23, 0.59.2) only with hand fixes, on the second (December 25, 0.59.3) at the first try, in about two minutes. The dashboard's Google sign-in worked on all three. An export of a browser's saved passwords was imported into the vault on the third.
- **Not in this release.** A test-call button and an **Update** button.

Everything after the setup link is the same software that runs the maintainers' own servers every day.

## If something goes wrong

- **Anything unclear:** `sudo procurator doctor` checks each part live and prints the fix for whatever fails.
- **`bad substitution`, or a message that this computer is not a server:** the two lines were pasted into your own Mac or PC. Nothing was changed there. Open the server's console and paste them again.
- **The link says it expired or was used:** `sudo procurator setup-link` prints a fresh one.
- **The page doesn't load:** wait a minute (HTTPS certificates are issued on the first visit). If you used your own domain, check that its A record points at the server.
- **The phone asks for a passkey that "does not exist"** (a QR code, or "no passkeys available"): the passkey is on another device or in a password manager this browser cannot reach. See [Enroll a passkey](setup/accounts-and-passkeys.md#enroll-a-passkey).
- **New phone or new bot:** `sudo procurator setup-link --reconfigure`.
- **Health check:** `sudo procurator status`, then `journalctl -u procurator-web -n 50`.
- **Upgrade:** take a snapshot, run the two installer lines again, then restart the assistant (`docker restart -t 60 procurator-openclaw-gateway-1`): the update leaves a running assistant as it is. Nothing in `.env`, `config/` or `state/` is replaced. `/manual releases` in Telegram shows the release that runs. [Upgrade, back up, uninstall](setup/upgrade-and-backup.md).
- **The upgrade stops with "files that were edited by hand on this server":** it names them and changed nothing. Keep a copy of each (`cp FILE FILE.mine`), take the release's file (`git -C /opt/procurator checkout -- FILE`), run the installer again, then put your change back if you still need it.
- **A server installed from 0.56.1 or 0.56.2:** run the two installer lines again. If you applied the hand fix those versions needed (the `sed` on `compose.private.yaml`), leave it: the installer recognises it, keeps your edited copy beside the file and uses the release's file, which now contains the fix.
