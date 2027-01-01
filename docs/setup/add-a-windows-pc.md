---
title: Add a Windows PC
product: core
release: 0.59.14
status: proven
audience: owner
---
# Add a Windows PC

On Windows the browser worker runs inside **Ubuntu on WSL2**, in **your own Windows account**. Its Chrome windows appear on your Windows desktop (Windows 11 shows Linux windows directly), and that is where you sign in to a site once.

## The quick way: the installer (Partly proven)

1. On your dashboard, open **Machines › Add a computer** and press **Make a join code** (it works once, for 15 minutes).
2. On the PC, in the Windows account the worker should belong to, download [PROCURATOR-for-Windows.cmd](https://github.com/Primaris-Research-Group/procurator-core/releases/latest/download/PROCURATOR-for-Windows.cmd) and double-click it. If the PC has no Ubuntu on WSL yet, Windows asks for permission to install it and may want a restart: restart, then double-click the file again. It then sets up Chrome and Node.js inside Ubuntu. The window follows the language of Windows (press **E** for Spanish, **N** for English).
3. Paste the join line when the window asks for it.
4. The PC and your dashboard show the same **pairing code**. If they match, tap **Same code: add it** on your phone.

That one approval registers the PC's browser and pairs it with your vault, so you can skip steps 1 and 2 below. The installer is a preview and is not signed yet: Windows asks you to confirm it once ([how](downloads.md)). It has run on **two new owners' PCs** (December 25, in Spanish, and December 28), from the double-click to the join, the vault pairing and the first pages. If it stops, the window says why, and running it again continues from where it stopped. The terminal way below is the one proven in daily use.

## The terminal way (Proven)

### Before you start
- Windows 11 with **WSL2 and Ubuntu**, in the Windows account the worker will belong to. In PowerShell, as that account: `wsl --install -d Ubuntu` (turning WSL on for the first time on a PC needs an administrator once).
- Your server's address, as `root@YOUR_SERVER`.
- The installer file `install-procurator-browser-wsl.sh`. It is attached to [every release](https://github.com/Primaris-Research-Group/procurator-core/releases/latest) and is in `integrations/browser-worker/dist/` of the repository.

### 1. Run the installer (inside Ubuntu, as your normal Ubuntu user)
Open the **Ubuntu** app, copy the file into your Ubuntu home folder, and run:

```bash
bash install-procurator-browser-wsl.sh
```

Add `--lang es` or `--lang en` to choose its language.

It asks for **your server** the first time. Then it installs Google Chrome, Node.js 22 and the driver library inside Ubuntu, makes this PC's own key, installs `~/Procurator/browser`, and adds a Windows scheduled task of your own, **PROCURATOR browser (your Windows user)**, that starts the worker when you sign in to Windows. It also asks Windows not to sleep while plugged in. Last, it asks for a **join line** from **Machines › Add a computer**: paste one and the PC is added after one approval on your phone; press Enter instead and it prints the command for step 2.

The installer also writes `localhostForwarding=false` under `[wsl2]` in your Windows account's `.wslconfig` (the file as it was is kept beside it as `.wslconfig.before-procurator`). Windows otherwise passes its own `localhost` on to ports opened in Ubuntu, and every Windows account on the PC shares that `localhost`. The setting counts after WSL restarts: run `wsl --shutdown` in PowerShell once; the task starts the worker again within 5 minutes. If you open servers that run in Ubuntu from Windows as `localhost:PORT`, run the installer with `PROCURATOR_LOCALHOST_FORWARDING=keep` in front; on a PC only you use, that is fine.

### 2. Register it (not needed with a join line)
Run the `sudo procurator machine add home '…'` line it prints on your server's console, as in [Add a Mac](add-a-mac.md), step 2.

## 3. Sign in to your sites, 4. pair the vault, 5. bring your passwords
As on the Mac, with `pc` in place of `mac`: `/homesignin SITE pc`, then `/homeready SITE pc`. The dashboard's **Vault** page has **Pair** and **Import on …** buttons for the PC as well; the pages they open appear in a Chrome window on your Windows desktop. (From a terminal inside Ubuntu: `python3 ~/Procurator/browser/browser_worker.py vault-pair`.)

## Check it
`python3 ~/Procurator/browser/browser_worker.py check` inside Ubuntu ends with **READY**; Machines shows the PC *online*.

## Good to know
- The worker runs **while you are signed in to Windows**. Locking the screen or switching to another account is fine; signing out stops it until you sign in again.
- A PC that several people use is set up once per person, each in their own Windows account: see [A shared Windows PC](shared-windows-pc.md).

## If something goes wrong
| You see | Meaning | What to do |
|---|---|---|
| "Run this inside Ubuntu on WSL" | The installer was started in PowerShell or Command Prompt | Open the Ubuntu app and run it there |
| "Task Scheduler refused" | Windows did not accept the scheduled task | Start the worker by hand for now (the installer prints the command); ask your admin to check the task |
| No Chrome window appears for `/homesignin` | WSL cannot show Linux windows (Windows 10, or WSL out of date) | Update WSL (`wsl --update` in PowerShell); Windows 11 is recommended |
| Machines shows *update needed* | The worker is older than the server | Run the installer again inside Ubuntu |
