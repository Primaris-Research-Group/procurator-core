---
title: Add a Mac
product: core
release: 0.59.2
status: proven
audience: owner
---
# Add a Mac

Your Mac becomes a browser for your assistant: its tasks open in a Chrome window on the Mac, with your sign-ins, behind your work. Passwords from the vault are typed there by the Mac, never by the model.

![Add a computer in four steps: run the installer, register it, sign in to your sites, pair the vault](../images/guides/add-a-computer.png)

## The quick way: the installer (Partly proven)

1. On your dashboard, open **Machines › Add a computer** and press **Make a join code** (it works once, for 15 minutes).
2. On the Mac, download [PROCURATOR-for-Mac.pkg](https://github.com/Primaris-Research-Group/procurator-core/releases/latest/download/PROCURATOR-for-Mac.pkg) and open it. It brings its own Node.js and Python (no Homebrew, no Command Line Tools); **Google Chrome** is the one thing to install first. It asks for an administrator password once, and a **Set Up PROCURATOR** window then opens by itself, in the Mac's language (press **E** for Spanish, **N** for English).
3. Paste the whole join line when the window asks for it: address, space, code. If something is missing, the window says what and asks again. **NOT FINISHED** at the end means that this Mac is not added yet: open the installer again and paste a new join line.
4. The Mac and your dashboard show the same **pairing code**. If they match, tap **Same code: add it** on your phone.

That one approval registers the Mac's browser and pairs it with your vault, so you can skip steps 1, 2 and 4 below and go to [step 3](#3-sign-in-to-your-sites-once). The package is a preview and is not signed yet: macOS asks you to confirm it once ([how](downloads.md)). It has run on one new owner's Mac (December 22, in Spanish); the terminal way below is the one proven in daily use.

## The terminal way (Proven)

### Before you start
- macOS with **Google Chrome**, **Node.js 18 or later** and **Python 3** (the installer checks all three and says what is missing).
- Your server's address, as `root@YOUR_SERVER`.
- The installer file `install-procurator-browser-mac.sh`. It is attached to [every release](https://github.com/Primaris-Research-Group/procurator-core/releases/latest) and is in `integrations/browser-worker/dist/` of the repository.

### 1. Run the installer (on the Mac, as yourself)
Open Terminal in the folder with the file and run:

```bash
bash install-procurator-browser-mac.sh
```

It follows the Mac's language, English or Spanish; add `--lang es` or `--lang en` to choose.

It asks for **your server** the first time and remembers it for updates. Then it:
1. installs the browser driver library (no extra browsers);
2. makes this Mac's own key, which can only fetch browser jobs from your server;
3. installs `~/Procurator/browser` (worker, driver and a Chrome profile separate from your everyday Chrome);
4. adds a LaunchAgent so the worker starts at login and restarts if it stops; while on power it keeps the Mac awake (the display can still sleep);
5. asks for a **join line** from **Machines › Add a computer**. Paste one and the Mac is added after one approval on your phone, as above; press Enter instead and it prints the one command that registers this Mac.

### 2. Register it (on your server's console; not needed with a join line)
Use the line the installer printed, on the **server's console** (DigitalOcean: the droplet › Console; you are root there):

```bash
sudo procurator machine add mac 'ssh-ed25519 AAAA…'
```

It installs the relay, checks that this key can do nothing but fetch browser jobs, adds the key, and waits up to two minutes for the Mac's first check-in. `sudo procurator machine list` shows every registered computer and when it last checked in; `sudo procurator machine remove mac` takes one away.

The key can only fetch browser jobs for that one machine: it cannot open a shell. On the Mac, `python3 ~/Procurator/browser/browser_worker.py check` then says the relay is ok, and within a minute `/weblane` shows the Mac online.

## 3. Sign in to your sites once
In the chat: `/homesignin SITE mac`. A Chrome window opens on the Mac; sign in there and tick "remember me" if offered. Sign in in **that** window: PROCURATOR uses its own Chrome profile, so a sign-in in your everyday Chrome does not count. Then `/homeready SITE mac`. The sign-in stays in that Chrome profile, on that Mac.

## 4. Pair the vault (not needed with a join line)
To let the assistant sign in with logins from your vault, open the dashboard's **Vault** page and press **Pair** beside the Mac. A page opens on the Mac with a code; check that it matches the one on the Vault page, and approve with your passkey. (From a terminal: `python3 ~/Procurator/browser/browser_worker.py vault-pair`.)

Every vault sign-in afterwards asks for your Face ID on the phone, and the Mac types the password itself.

## 5. Bring your passwords (optional)
Export your passwords from Chrome, Apple Passwords or your password manager as a file on the Mac, then press **Import on Mac** on the dashboard's **Vault** page. A page opens on the Mac to choose the file and tick the logins; you approve once with your passkey. The file is read on the Mac only, and bank and payment sites are skipped. Delete the export file afterwards: it holds every password in plain text. See [Sign-ins and the vault](../../integrations/web-plugin/manual/signin.md).

## Check it
```bash
python3 ~/Procurator/browser/browser_worker.py check
```
It ends with **READY**. The dashboard's **Machines** tab shows the Mac *online* and *up to date*.

## Updating
Run the installer again after each release (download the new package, or the new shell installer). It keeps your sign-ins, your server and your vault pairing, does not ask to join again, and the Machines tab stops saying *update needed*.

## If something goes wrong
| You see | Meaning | What to do |
|---|---|---|
| The installer stops at Chrome, Node.js or Python | One is missing or too old | Install it, then run the installer again |
| `check` cannot reach the server | Not registered yet, or the network is down | Run step 2; check the Mac is online |
| Machines shows *offline* | The Mac is asleep, the lid is closed, or the worker stopped | Wake the Mac; it reconnects by itself. The worker's log is `~/Procurator/browser/logs/worker.log` |
| "the page is busy" | A website's scripts stopped answering | The page watch reloads it; see [Several computers](several-computers.md) |
