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

!!! tip "The quick way (0.57.5): download the installer"
    [PROCURATOR-for-Mac.pkg](https://github.com/Primaris-Research-Group/procurator-core/releases/latest/download/PROCURATOR-for-Mac.pkg) brings its own Node.js and Python (no Homebrew, no Command Line Tools), then asks for a join line from **Machines › Add a computer** and adds this Mac with one approval on your phone. See [Download the installers](downloads.md). It is tested, not yet proven; the steps below are the terminal way, which is proven.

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

## 2. Register it (on your server's console)
The installer prints two lines. Use the first, on the **server's console** (DigitalOcean: the droplet › Console; you are root there):

```bash
sudo procurator machine add mac 'ssh-ed25519 AAAA…'
```

It installs the relay, checks that this key can do nothing but fetch browser jobs, adds the key, and waits up to two minutes for the Mac's first check-in. `sudo procurator machine list` shows every registered computer and when it last checked in; `sudo procurator machine remove mac` takes one away.

The second line (`bash bin/setup-builder.sh --enroll-browser mac '…'`) does the same from another computer that has root SSH to the server and a checkout of this repository.

**In 0.56.1 and 0.56.2** neither works from a `procurator-core` checkout. There, on the server's console, with the name and key from the printed line:

```bash
NAME=mac                      # the name in the printed line: mac on a Mac, home on a Windows PC
KEY='ssh-ed25519 AAAA…'       # the key in quotes from the printed line
install -m 755 /opt/procurator/integrations/builder/build-relay.py /opt/procurator/bin/build-relay.py
install -d -m 700 /var/lib/procurator-web/lanes /root/.ssh
echo "restrict,command=\"/usr/bin/python3 /opt/procurator/bin/build-relay.py --browser $NAME\" $KEY procurator-browser-$NAME" >> /root/.ssh/authorized_keys && chmod 600 /root/.ssh/authorized_keys
```

The key can only fetch browser jobs for that one machine: it cannot open a shell. On the Mac, `python3 ~/Procurator/browser/browser_worker.py check` then says the relay is ok, and within a minute `/weblane` shows the Mac online.

When one checkout serves more than one server, the second line takes the server's address: `PROCURATOR_HOST=root@YOUR_SERVER bash bin/setup-builder.sh --enroll-browser mac '…'`.

## 3. Sign in to your sites once
In the chat: `/homesignin SITE mac`. A Chrome window opens on the Mac; sign in there and tick "remember me" if offered. Sign in in **that** window: PROCURATOR uses its own Chrome profile, so a sign-in in your everyday Chrome does not count. Then `/homeready SITE mac`. The sign-in stays in that Chrome profile, on that Mac.

## 4. Pair the vault (optional)
To let the assistant sign in with logins you save from your phone, open the dashboard's **Vault** page on your phone, then on the Mac:

```bash
python3 ~/Procurator/browser/browser_worker.py vault-pair
```

If the Vault page still says *not paired* while the command waits, reload the page (in 0.56.1 it does not refresh by itself). Every vault sign-in afterwards asks for your Face ID on the phone, and the Mac types the password itself.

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
