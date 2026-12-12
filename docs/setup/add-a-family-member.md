---
title: Add a family member
product: core
release: 0.57.5
status: partly proven
audience: admin
---
# Add a family member

The household admin's runbook: from a new server to a member whose assistant browses on their own computer and on the shared PC. Allow about **three hours**, with the member present for parts 3, 4 and 6. Write down anything that differs from this page; the next member then is a repeat.

**Status: partly proven.** Run once, on Dec 3 (0.56.1), for one member with a Mac: about an hour from the new server to a box in daily use (chat, dashboard, the Mac as a browser, the vault, Gmail and Outlook reading). Parts 2, 4 and 5 needed fixes by hand on that day; release 0.57.0 removed them, and 0.57.4 and 0.57.5 replaced the terminal steps of parts 4 and 5 with the dashboard and the installers. The runbook has not yet been followed as written for a second member, and the shared PC (part 6) is not proven.

## 1. Before you start (with the member)
- **Tell them, in your own words, before anything is made:** you run their server and can read its files; approvals still come only from their phone, and every vault sign-in needs their Face ID. They should agree.
- What they will use first: the chat, the browser and the vault. Email, calendar and calls come later, with their own accounts.
- They need: a phone with Telegram, a Mac or PC of their own (optional), and their own standard Windows account on the shared PC (for part 6).
- You need: access to your server provider. Everything else is downloaded from the public repository.

## 2. Make their server (admin, 30 to 45 minutes)
1. **Create the server:** Ubuntu 24.04, 8 GB recommended (4 GB works), your SSH key, a name such as `procurator-sam`. Note its address.
2. **Make their model key:** at your model provider, a separate workspace (or project) named for them, with a monthly spend limit, and a key in it. Keep the key for the setup page; never send it in a chat.
3. **Install PROCURATOR** in the server's console:
   ```bash
   curl -fsSL https://raw.githubusercontent.com/Primaris-Research-Group/procurator-core/main/bin/install.sh -o install.sh
   sudo bash install.sh --repo https://github.com/Primaris-Research-Group/procurator-core.git
   ```
   It installs Docker and the pinned gateway, starts the brokers, turns on HTTPS (a free `<address>.sslip.io` name unless you pass `--domain`), and ends with a **one-time setup link**. If it stops, keep its whole output; `sudo procurator doctor` afterwards checks each part and prints the fix for whatever fails.

## 3. The setup link (together, 10 minutes)
Open the link in a browser, with the member beside you:
1. **AI model key:** you paste the key from step 2.2. The page checks it.
2. **Telegram bot:** the member creates **their own** bot with @BotFather on **their** phone and pastes the token. The bot belongs to them.
3. **Connect the phone:** the member taps *Open my bot* on their phone and presses **Start**. Whoever presses Start becomes the only person this assistant listens to, so it must be the member.

The bot then greets them and asks a few short questions (what to call them, their city, what they do, what they want help with first).

<p align="center"><img src="../images/guides/member-first-chat.png" alt="A member's first conversation, illustrated in a generic chat app with demo data" width="320"></p>

## 4. Their passkey (member, 5 minutes)
The last step of their setup page, **Your passkey**, makes the one-time link. **The member creates the passkey on the phone they will sign in with**, in Chrome or Safari: on a computer, they scan the code the page shows with that phone. A passkey made on the computer, or on your device while you help, is not offered on their phone, and their phone will then ask for a passkey it does not have ([what to do](accounts-and-passkeys.md#when-the-phone-does-not-offer-the-passkey)). If the setup page is closed, `sudo procurator passkey-link` on **their** server's console makes a new link. The passkey approves their vault sign-ins with Face ID. They keep the recovery codes offline, not in a screenshot or a chat. Later passkeys are added from **Settings › Sign-in and passkeys**.

## 5. Their own computer (member, guided, 20 minutes)
The member opens **their** dashboard, signs in with their passkey, and presses **Machines › Add a computer › Make a join code**. On their Mac (or PC) they run its installer ([Download the installers](downloads.md)) and paste the join line; both screens show one pairing code, and one approval on their phone adds the computer and pairs its vault. The join line names their server, so the computer cannot end up on yours. The terminal way ([Add a Mac](add-a-mac.md), [Add a Windows PC](add-a-windows-pc.md)) works too: the installer asks for **their** server, `root@MEMBER_SERVER`, and the registration line is run on **their** server's console.

Then the member signs in once to the first sites they want (`/homesignin SITE mac`, then `/homeready SITE mac`), in the Chrome window that opens, not in their everyday Chrome. If they have no Windows PC, send `/sync machine mac` before setting up the nightly ChatGPT mirror: it uses the PC unless told otherwise.

## 6. The shared PC (admin and member at the PC, 45 minutes)
Follow [A shared Windows PC](shared-windows-pc.md): their Windows account, Ubuntu in it, a memory limit for the account, the Windows worker pointed at their server, registration, their sign-ins.

## 7. Checks before you call it done
| Check | How | Pass |
|---|---|---|
| Their assistant answers | They say hi | A reply in seconds |
| Their computer | `browser_worker.py check` on it; Machines on their dashboard | READY; *online*, *up to date* |
| The shared PC, their account | The same, inside their Ubuntu | READY; their dashboard lists the PC |
| One page read on each computer | "Open example.com on my Mac", then "…on the PC" | The page's title comes back |
| One vault sign-in | A login they saved, on one computer | Face ID on their phone; signed in |
| No crossover | Your own dashboard's Machines, and theirs | Each shows only its own computers; your own PC worker is unchanged |

## 8. Afterwards
- **Upgrades:** upgrade your own server first; then theirs, by running the installer again on their server; then each of their computers' installers.
- **Spend:** their workspace's monthly limit caps it; their dashboard's Usage page shows it per day.
- **What you do not do:** approve anything for them, read their chats, or use their saved logins. If they ask for help, they can share their screen or forward a message.

## Not in this release
A one-step "add a member" from the admin's own server, upgrades in order, and spend and health for every member in one place. Those are a planned household layer; this runbook is the manual version.
