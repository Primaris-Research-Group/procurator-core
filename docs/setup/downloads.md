---
title: Download the installers
product: core
release: 0.58.8
status: partly proven
audience: owner
---
# Download the installers

Each computer that should work for your assistant (a Mac, a Windows PC) gets one installer. It brings everything the browser worker needs, then asks for a **join line** from your dashboard and adds the computer after **one approval on your phone**. No commands are typed by hand.

| Computer | File | Needs |
|---|---|---|
| **Mac** | [PROCURATOR-for-Mac.pkg](https://github.com/Primaris-Research-Group/procurator-core/releases/latest/download/PROCURATOR-for-Mac.pkg) | macOS 12 or later, Apple silicon or Intel, and Google Chrome |
| **Windows PC** | [PROCURATOR-for-Windows.cmd](https://github.com/Primaris-Research-Group/procurator-core/releases/latest/download/PROCURATOR-for-Windows.cmd) | Windows 11, or Windows 10 21H2 or later, on a 64-bit Intel or AMD PC |

Every file of a release, with its SHA-256 checksums: [the latest release on GitHub](https://github.com/Primaris-Research-Group/procurator-core/releases/latest). The installers are built from this repository by the `release` workflow.

**They follow the language of your computer,** English or Spanish. In the first six seconds, press **E** for Spanish or **N** for English. The questions while the computer is added, and the password import page, are in that language too.

!!! warning "Not signed yet"
    These preview installers are not signed with an Apple or Microsoft certificate, so your computer asks you to confirm once:

    - **Mac:** macOS says it cannot check the package. Open **System Settings › Privacy & Security**, scroll down and click **Open Anyway**, then open the package again.
    - **Windows:** a blue **Windows protected your PC** box (or an "Open File – Security Warning"). Click **More info**, then **Run anyway**.

    Signed installers will replace them. Check the file against `SHA256SUMS.txt` on the release page if you want to be sure it is the published one.

## Add a computer
1. On your dashboard, open **Machines › Add a computer** and press **Make a join code** (it works once, for 15 minutes).
2. On the computer, run its installer:
    - **Mac:** open the `.pkg`, go through the installer (it asks for an administrator password once). A **Set Up PROCURATOR** window then opens by itself.
    - **Windows:** double-click the `.cmd`. If the PC has no Ubuntu on WSL yet, Windows asks for permission to install it, and may want a restart: restart, then double-click the file again.
3. Paste the join line when the window asks for it.
4. The computer and your dashboard show the same **pairing code**. If they match, tap **Same code: add it** on your phone. That one approval adds the computer's browser and pairs it with your vault.

Running the installer again later updates the computer and keeps its connection and its sign-ins; it does not ask to join again.

## After that
- **Sign in to your sites once**, on that computer: `/homesignin SITE mac` (or `pc`), then `/homeready SITE mac`.
- **Bring your passwords:** export them from Chrome, Apple Passwords or your password manager as a file on that computer, then press **Import on …** on the dashboard's **Vault** page. A page opens on the computer to choose the file and tick the logins; you approve once on your phone.

The step-by-step pages, with the shell installers for people who prefer a terminal: [Add a Mac](add-a-mac.md) and [Add a Windows PC](add-a-windows-pc.md).

## Status
**Partly proven.** The joining, the import page and the installers' own steps have automated tests; and the Mac package is built on a clean macOS machine by the `release` workflow for every release, which also checks the Node.js and Python it bundles. They have run on three new owners' computers, with help: the Mac package on December 22, the Windows installer on December 25 and 28. A password export was imported into the vault on December 28. If one stops, the window says why, and running it again continues from where it stopped.
