---
title: Add a family member
product: core
release: 0.56.1
status: not proven
audience: admin
---
# Add a family member

The household admin's runbook: from a new server to a member whose assistant browses on their own computer and on the shared PC. Allow about **three hours**, with the member present for parts 3, 4 and 6. Write down anything that differs from this page; the next member then is a repeat.

**Status: not proven.** The installer (`install.sh`) last ran on a fresh server at an earlier release and has not yet been run on 0.56.1; part 2 may need a correction. Everything else is the same software that runs the admin's own server.

## 1. Before you start (with the member)
- **Tell them, in your own words, before anything is made:** you run their server and can read its files; approvals still come only from their phone, and every vault sign-in needs their Face ID. They should agree.
- What they will use first: the chat, the browser and the vault. Email, calendar and calls come later, with their own accounts.
- They need: a phone with Telegram, a Mac or PC of their own (optional), and their own standard Windows account on the shared PC (for part 6).
- You need: a checkout of `procurator-core` at the release tag on your own computer, and access to your server provider. Make the release archive in the checkout: `git archive --format=tar.gz -o procurator-core-<release>.tar.gz v<release>` (its files sit at the top level, as the commands below expect).

## 2. Make their server (admin, 30 to 45 minutes)
1. **Create the server:** Ubuntu 24.04, 8 GB recommended (4 GB works), your SSH key, a name such as `procurator-sam`. Note its address.
2. **Make their model key:** at your model provider, a separate workspace (or project) named for them, with a monthly spend limit, and a key in it. Keep the key for the setup page; never send it in a chat.
3. **Install PROCURATOR from the release archive:**
   ```bash
   scp procurator-core-<release>.tar.gz root@MEMBER_SERVER:
   ssh root@MEMBER_SERVER
   mkdir -p /root/procurator-core && tar xzf procurator-core-<release>.tar.gz -C /root/procurator-core
   cd /root/procurator-core && sudo bash bin/install.sh --local
   ```
   It installs Docker and the pinned gateway, starts the brokers, turns on HTTPS (a free `<address>.sslip.io` name unless you pass `--domain`), and ends with a **one-time setup link**. If it stops, keep its whole output: that is the correction this page needs.

## 3. The setup link (together, 10 minutes)
Open the link in a browser, with the member beside you:
1. **AI model key:** you paste the key from step 2.2. The page checks it.
2. **Telegram bot:** the member creates **their own** bot with @BotFather on **their** phone and pastes the token. The bot belongs to them.
3. **Connect the phone:** the member taps *Open my bot* on their phone and presses **Start**. Whoever presses Start becomes the only person this assistant listens to, so it must be the member.

The bot then greets them and asks a few short questions (what to call them, their city, what they do, what they want help with first).

<p align="center"><img src="../images/guides/member-first-chat.png" alt="A member's first conversation, illustrated in a generic chat app with demo data" width="320"></p>

## 4. Their passkey (member, 5 minutes)
The member sends `/panel`, opens the link on their phone, and adds a passkey under **Settings › Sign-in and passkeys**. The passkey approves their vault sign-ins with Face ID.

## 5. Their own computer (member, guided, 20 minutes)
On the member's Mac (or PC), follow [Add a Mac](add-a-mac.md) (or [Add a Windows PC](add-a-windows-pc.md)). The installer asks for **their** server: `root@MEMBER_SERVER`. When it prints the `--enroll-browser` line, you run it in your checkout, naming their server:

```bash
PROCURATOR_HOST=root@MEMBER_SERVER bash bin/setup-builder.sh --enroll-browser mac 'ssh-ed25519 AAAA… procurator-browser-mac'
```

Then the member pairs the vault on their computer, and signs in once to the first sites they want (`/homesignin SITE mac`, then `/homeready SITE mac`).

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
- **Upgrades:** upgrade your own server first; then theirs, by running the installer from the new release archive; then each of their computers' installers.
- **Spend:** their workspace's monthly limit caps it; their dashboard's Usage page shows it per day.
- **What you do not do:** approve anything for them, read their chats, or use their saved logins. If they ask for help, they can share their screen or forward a message.

## Not in this release
A one-step "add a member" from the admin's own server, upgrades in order, and spend and health for every member in one place. Those are a planned household layer; this runbook is the manual version.
