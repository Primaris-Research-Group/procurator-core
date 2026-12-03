---
title: Add a Mac
product: core
release: 0.56.1
status: proven
audience: owner
---
# Add a Mac

Your Mac becomes a browser for your assistant: its tasks open in a Chrome window on the Mac, with your sign-ins, behind your work. Passwords from the vault are typed there by the Mac, never by the model.

![Add a computer in four steps: run the installer, register it, sign in to your sites, pair the vault](../images/guides/add-a-computer.png)

## Before you start
- macOS with **Google Chrome**, **Node.js 18 or later** and **Python 3** (the installer checks all three and says what is missing).
- Your server's address, as `root@YOUR_SERVER`.
- The installer file `install-procurator-browser-mac.sh`. It is in `integrations/browser-worker/dist/` of the release; your admin can also send it to you.

## 1. Run the installer (on the Mac, as yourself)
Open Terminal in the folder with the file and run:

```bash
bash install-procurator-browser-mac.sh
```

It asks for **your server** the first time and remembers it for updates. Then it:
1. installs the browser driver library (no extra browsers);
2. makes this Mac's own key, which can only fetch browser jobs from your server;
3. installs `~/Procurator/browser` (worker, driver and a Chrome profile separate from your everyday Chrome);
4. adds a LaunchAgent so the worker starts at login and restarts if it stops; while on power it keeps the Mac awake (the display can still sleep);
5. prints the one command that registers this Mac.

## 2. Register it (whoever manages your server)
The installer prints a line like this:

```bash
bash bin/setup-builder.sh --enroll-browser mac 'ssh-ed25519 AAAA… procurator-browser-mac'
```

Run it once, in a checkout of `procurator-core` on the computer that manages your server. If that checkout serves more than one server, name the server: `PROCURATOR_HOST=root@YOUR_SERVER bash bin/setup-builder.sh --enroll-browser mac '…'`. Within a minute the Mac checks in.

## 3. Sign in to your sites once
In the chat: `/homesignin SITE mac`. A Chrome window opens on the Mac; sign in and tick "remember me" if offered. Then `/homeready SITE mac`. The sign-in stays in that Chrome profile, on that Mac.

## 4. Pair the vault (optional)
To let the assistant sign in with logins you save from your phone, open the dashboard's **Vault** page on your phone, then on the Mac:

```bash
python3 ~/Procurator/browser/browser_worker.py vault-pair
```

Every vault sign-in afterwards asks for your Face ID on the phone, and the Mac types the password itself.

## Check it
```bash
python3 ~/Procurator/browser/browser_worker.py check
```
It ends with **READY**. The dashboard's **Machines** tab shows the Mac *online* and *up to date*.

## Updating
Run the installer again after each release. It keeps your sign-ins and your server, and the Machines tab stops saying *update needed*.

## If something goes wrong
| You see | Meaning | What to do |
|---|---|---|
| The installer stops at Chrome, Node.js or Python | One is missing or too old | Install it, then run the installer again |
| `check` cannot reach the server | Not registered yet, or the network is down | Run step 2; check the Mac is online |
| Machines shows *offline* | The Mac is asleep, the lid is closed, or the worker stopped | Wake the Mac; it reconnects by itself. The worker's log is `~/Procurator/browser/logs/worker.log` |
| "the page is busy" | A website's scripts stopped answering | The page watch reloads it; see [Several computers](several-computers.md) |
