---
title: A shared Windows PC
product: core
release: 0.56.1
status: not proven
audience: admin
---
# A shared Windows PC

A Windows PC can serve several people's assistants, **one Windows account per person**. Each account has its own Ubuntu (WSL2), its own browser worker, its own Chrome profiles and vault key, and its worker talks only to that person's server.

![One Windows PC: account A and account B, each with Ubuntu, a worker, Chrome profiles and a vault key; each worker serves only its own person's server](../images/guides/shared-windows-pc.png)

## 1. A Windows account for the person
Settings › Accounts › Other users › Add account. Make it a **standard user**, not an administrator. Sign in to it once to finish the account.

## 2. A memory limit for that account
Each Windows account runs its own WSL2, and each reads its own `.wslconfig`. In the person's account, create `C:\Users\<their account>\.wslconfig`:

```ini
[wsl2]
memory=4GB
processors=4
```

On a 16 GB PC, 4 GB per person leaves room for Windows and two browsers at once. Apply it with `wsl --shutdown` in PowerShell (as that account), then open Ubuntu again.

Do not set `networkingMode=mirrored` in either account: it shares every port with Windows and so with the other account. The installer (worker 1.7.28 and later) adds `localhostForwarding=false` to this file itself; see step 4.

## 3. Ubuntu in that account
In PowerShell, as that account: `wsl --install -d Ubuntu`, then open the Ubuntu app and create the Ubuntu user. (WSL itself is already on if the PC's first account uses it; turning it on the first time needs an administrator.)

## 4. The worker, pointed at their server
Follow [Add a Windows PC](add-a-windows-pc.md) **inside that account's Ubuntu**. When the installer asks for the server, give **theirs** (`root@MEMBER_SERVER`). From worker 1.7.28 it gives each Windows account its own scheduled task, **PROCURATOR browser (their Windows user)**, and never replaces or removes another account's; and it turns off Windows' `localhost` pass-through into that account's Ubuntu. Run `wsl --shutdown` in PowerShell (as that account) once after the install, so the setting counts; `check` then says `localhost  closed`. Every account on the PC needs worker 1.7.28 or later, the admin's included. The admin registers it on **their** server's console with the line the installer printed (`sudo procurator machine add home '…'`, as in [Add a Mac](add-a-mac.md), step 2), or from the admin's own computer with `PROCURATOR_HOST=root@MEMBER_SERVER bash bin/setup-builder.sh --enroll-browser home '…'`.

## 5. Their sign-ins
With the person signed in to their Windows account: `/homesignin SITE pc` from their phone opens Chrome on their desktop; they sign in and send `/homeready SITE pc`. Then the vault pairing inside their Ubuntu.

## 6. Checks at the PC
| Check | How | Pass |
|---|---|---|
| Both accounts at once | Sign in to both (switch user, do not sign out); `check` in each Ubuntu | Both READY |
| Closed to the other account | `check` in each Ubuntu. Then, with one person's PROCURATOR browser open, in the other account's PowerShell: `curl.exe http://localhost:9301/json/version` | `localhost  closed` in both; the `curl` gets no answer |
| Work while switched away | With account A on the screen, a task from B's phone on B's `pc` (a page that loads as it scrolls, and `/webshot`); then the reverse | Both finish; the screenshot is of the live page |
| No crossover | Each person's dashboard › Machines | Each lists only their own PC worker |
| Memory | Task Manager with both browsers open | Within the PC's memory; no swapping |
| After a restart | Restart; sign in to one account only | Only that account's worker starts; the other starts when its person signs in |
| The admin's own install | The admin's dashboard › Machines | Unchanged: same worker, same sign-ins, nothing re-paired |

## Good to know
- A worker runs only while its person is **signed in** to Windows. Locked, or switched to another user, is fine; signed out stops it.
- Everyone browses from the same home connection. Two assistants on the same site at the same moment can draw a bot check; whoever is at the PC can clear it in their own window.
- The PC's administrator can read every account's files. That is rule 2 of [the household network](household-network.md).

## Status
**Not proven:** the per-account checks above run for the first time with the first member. Several workers for different people under **one** Windows account are not supported.
