---
title: Setup guide
product: core
release: 0.59.14
status: reference
audience: owner
---
# Setup guide

This guide takes you from nothing to a working assistant, then adds your own computers and, if you want, a household where each person has their own assistant.

**The short version:** rent a small server, paste two lines into its console, open the setup link, and download one installer for each Mac or PC. After those two lines, setup happens on web pages, on your phone and in installers you double-click; the dashboard's **Setup** page lists every part with its next step and tests each one live.

**English or Spanish.** The installer asks which you want before anything else. **¿En español?** Empiece por [la guía en español](spanish.md#espanol).

![The household network: each person has their own server and computer; a shared Windows PC has one Windows account per person](../images/guides/household-network.png)

Not sure what goes where? [Which screen is this?](../install.md#which-screen-is-this) is one table: the server's console, your phone, or the computer you are adding.

| Step | Page | Who | Status |
|---|---|---|---|
| 1 | [Requirements](requirements.md): a server, a model key, a phone | Owner | Reference |
| 2 | [Install on a server](../install.md): two lines, then the setup link | Owner | Partly proven |
| 3 | [Connect accounts, keys and your passkey](accounts-and-passkeys.md): email, Google, service keys, all on the dashboard | Owner | Partly proven |
| 4 | [Check your install](check-your-install.md): the Setup page, `/setup`, `procurator doctor` | Owner | Tested |
| 5 | [Download the installers](downloads.md): the Mac package and the Windows installer, join with a code | Owner | Partly proven |
| 5a | [Add a Mac](add-a-mac.md) | Owner | Proven (terminal way); Partly proven (installer) |
| 5b | [Add a Windows PC](add-a-windows-pc.md) | Owner | Proven (terminal way); Partly proven (installer) |
| 6 | [Several computers](several-computers.md): which one opens a site | Owner | Proven |
| 7 | [The household network](household-network.md): one server per person | Admin | Not proven |
| 8 | [Add a family member](add-a-family-member.md): the admin's runbook | Admin | Not proven |
| 9 | [A shared Windows PC](shared-windows-pc.md): one Windows account per person | Admin | Not proven |
| 10 | [For the family member](member-guide.md) | Member | Not proven |
| 11 | [Voicemail for your cell phone](voicemail.md): the assistant answers the calls you miss | Owner | Proven |
| 12 | [Upgrade, back up, uninstall](upgrade-and-backup.md) | Admin | Tested |
| 13 | [PROCURATOR in Spanish (Español)](spanish.md): choose or change the language, and a short guide in Spanish | Owner | Partly proven |

**Status words.** *Proven*: ran on real sites, accounts and machines. *Partly proven*: parts ran live, parts are tested only. *Tested*: passes automated tests, not yet run live. *Not proven*: written before the first real run; expect corrections. Pages 7 to 10 describe the household network. Its first member's server has run since Dec 3, 2026; the pages are still being corrected from that run and stay *Not proven* until the whole runbook has been followed once as written.

**Illustrations** in these guides show a generic chat app with demo data. PROCURATOR talks to you through a chat bot (Telegram today); the screens are not pictures of any one app.
