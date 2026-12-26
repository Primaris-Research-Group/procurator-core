---
title: Computers and the household
product: core
release: 0.57.5
status: proven
audience: engineer
---
# Computers and the household

## A browser worker
`integrations/browser-worker/browser_worker.py` runs on the owner's Mac (a LaunchAgent) or inside Ubuntu on WSL2 on a Windows PC (a scheduled task at Windows sign-in). It:
- keeps its own Chrome, with its own profiles under `~/Procurator/browser`, separate from the owner's everyday Chrome;
- pulls jobs from the server over the relay with its own key (`ssh` with a forced command on the server; on a Mac, one shared connection);
- starts one driver process per job (`runner.cjs`, Playwright attached to its Chrome over the DevTools protocol) and reports the result;
- reports its version, its driver's fingerprint, its profiles and its sign-ins in a hello the server reads (dashboard **Machines**);
- holds the vault's machine side (`vault_machine.py`, using the `cryptography` package): it unseals a login only inside an approved sign-in and types it itself.

## The installers
| Installer | What it is | Built by |
|---|---|---|
| `install-procurator-browser-mac.sh`, `install-procurator-browser-wsl.sh` | Shell installers that carry the worker and the driver inside them. They use the Node.js, Python and Chrome the computer has (the WSL one installs them inside Ubuntu) | `bundle.py`, into `integrations/browser-worker/dist/`; a test checks they carry the current files |
| `PROCURATOR-for-Mac.pkg` | A package with its own Node.js and Python (no Homebrew, no Command Line Tools) that runs the Mac shell installer and opens a **Set Up PROCURATOR** window for the join line | `macpkg/build-mac-pkg.sh`, on a macOS runner by the `release` workflow |
| `PROCURATOR-for-Windows.cmd` | One file: a `cmd` header, a PowerShell body and the WSL installer inside it. It installs WSL and Ubuntu 24.04 when the PC has none, prepares Ubuntu as root (`--prepare-root`), makes a passwordless, non-administrator Ubuntu user when there is none, then runs the WSL installer as that user | `bundle.py`, from `winpkg/procurator-windows.ps1.in` |

All of them can be run again to update: a computer that already reaches its server keeps its connection, its vault pairing and its sign-ins, and is not asked to join again. The package and the `.cmd` are unsigned previews (**Partly proven**: each has run on one new owner's computer).

## Registration
A computer's key is installed on the server pinned to browser mode (a forced command that can only fetch that computer's browser jobs; no shell). There are three ways to get it there:

- **A join code (0.57.4), the default.** The owner, signed in with a passkey, presses **Machines › Add a computer › Make a join code** (`machine_join.py`): a one-time line, valid 15 minutes, that names the server. The installer's `browser_worker.py join` sends the computer's public key and its vault key with it. Both screens then show one pairing code derived from those keys; the owner compares them and approves with a passkey assertion bound to that join. The root setup applier (`setup_core.py`) adds the key and pairs the vault in one step. Nothing is added before the approval, and a code that does not match means another computer answered.
- **On the server's console:** `sudo procurator machine add NAME 'PUBLIC_KEY'`, with the line a shell installer prints.
- **From another computer with root SSH:** `bin/setup-builder.sh --enroll-browser NAME 'PUBLIC_KEY'`.
- **A PROCURATOR-X builder (0.58.6):** `sudo procurator machine add NAME 'PUBLIC_KEY' --builder` on the server's console writes the same restricted line as `bin/setup-builder.sh --enroll` (relay in builder mode, no shell, no forwarding), prepares `state/procurator-build`, and waits for the builder's first check-in. It needs the install in `/opt/procurator`, where the relay looks for the build folder.

## Pages on the computer (worker 1.8.1)
Two vault jobs let the dashboard start work that must happen on the computer itself: `import_open` (choose a password export, tick the logins, seal them there) and `pair_open` (show the pairing code). The worker serves each as a short-lived local page in its own Chrome and reports back; the dashboard's Vault page waits and shows the passkey approval. Under WSL the page listens on Ubuntu's own address, because the shared-PC setting turns `localhost` pass-through off.

## Routing
The web broker picks a computer in this order: hard rules (health portals only on the owner's computers), what the owner said for this request, the owner's standing choice for the site (`/weblane`), what worked before on the site, where the site's saved login is signed in, the owner's order (`/homeorder`), and the cloud browser last. An offline computer drops out of the order.

## The page watch
Every 10 seconds the worker looks at its own Chrome's page processes and stops one that uses 150% of a processor or more for 60 seconds, holds 2 GB or more, or answers nothing for 60 seconds while working flat out; it reloads the page in the same tab and tells the owner once. It never touches other processes. While a page answers nothing, reads and steps say "the page is busy" at once and press nothing. Settings: `"watch"` in `~/Procurator/browser/config.json`.

## Several computers
One server can have several workers (Mac, PC). Each is registered separately and named (`mac`, `home`); each holds its own sign-ins and its own vault pairing. The server routes each job to one of them.

## The household: one server per person
The household design (Not proven: its first member's server has run since Dec 3, 2026, set up by hand) adds no new code path:
- **Each person has their own server**, their own chat bot, their own passkey and their own model key. Approvals come only from that person. The admin's role is operational (create, upgrade, cap spend) and adds no approval path.
- **A shared Windows PC serves several people by Windows account.** Each account runs its own WSL2 instance, its own worker registered with its own person's server, and its own Chrome profiles and vault key, kept apart by Windows account separation. Memory is bounded per account in that account's `.wslconfig`. A worker runs while its account is signed in.
- **The admin can read a member's data at the operating-system level** (root on the server, administrator on the PC). The design protects members from each other and from accidents, not from the admin; members are told before their server is made.

The runbook is in the setup guide (*Add a family member*, *A shared Windows PC*).

## Not in this release
- Several people's workers under one Windows account, or one worker serving several servers.
- A per-site lock across servers (two assistants on one website from one home connection can draw a bot check).
- A household layer on the admin's server (registry, add a member, upgrades in order, spend and health in one place).
