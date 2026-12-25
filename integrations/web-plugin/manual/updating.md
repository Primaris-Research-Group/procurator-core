---
id: updating
title: Updating: the server, your computers, an add-on
audience: both
status: partly proven
keywords: [update, updating, upgrade, new version, new release, latest version, latest release, which version, what version, out of date, update needed, update the server, update procurator, after an update, restart the assistant, snapshot, older build]
commands: [/manual, /new, /jobs, /callstatus]
tools: [procurator_manual]
since: 0.57.0
---
## What it does
An update puts a newer release on your server. The **administrator** runs it on the server's console; the assistant never updates or restarts the server by itself. Your keys, settings, memory, vault, connected accounts, language and the pairing with Telegram and your computers all stay.

Three things carry a version, and they are updated in this order:
1. **The server** (PROCURATOR itself).
2. **An add-on**, if you have one (PROCURATOR-X), and then one restart of the assistant.
3. **Each computer's browser program**, and each PROCURATOR-X builder.

For the assistant: when the owner asks whether they are up to date, how to update, or says a feature seems to be missing from their build, say which release runs (the first line of `/manual releases`) and give the steps of this topic in order, one at a time if they ask to be guided. You cannot update the server and must not say you did. Never ask for a key, password or token in chat.

## Which version is running
- `/manual releases` in Telegram: its first line is the release the assistant itself is running.
- `sudo procurator version` on the server reads the files. After an update it can already show the new release while the assistant still runs the old one, until the restart in step 4.
- The newest release is on the project's releases page (`/manual links`).

## How to use it
On the server's console, as root (your provider's web console, not your own computer's Terminal).

1. **Take a snapshot** of the server at your provider first. It is the way back: there is no one-command undo.
2. **Nothing running:** no call, no background task (`/jobs`), no build.
3. **Update the server.** One line:

```
curl -fsSL https://raw.githubusercontent.com/Primaris-Research-Group/procurator-core/main/bin/install.sh -o install.sh && sudo bash install.sh --repo https://github.com/Primaris-Research-Group/procurator-core.git && sudo procurator version
```

It passes when the last line shows the new release. It speaks the language the server already has.

4. **Restart the assistant.** The update restarts the services but leaves a running assistant as it is, and the assistant reads its programs only when it starts:

```
docker restart -t 60 procurator-openclaw-gateway-1
```

Give it a minute. `docker ps --filter name=openclaw-gateway` should say `(healthy)`.

5. **Check in Telegram:** `/new`, then `/manual releases`. The first line shows the new release.
6. **Your computers.** Dashboard › **Machines**: a computer that says *update needed* gets its installer again (download the new one and run it). It keeps its sign-ins and its vault pairing and does not ask to join again.

**With PROCURATOR-X:** after step 3, update the add-on from its own folder on the server (`/manual xsetup` has the lines, and so does its install guide), then do step 4 once for both. Then update the builder on the workbench box. Server first, add-on second: the add-on checks that the server's release is one it works with.

## Status
Partly proven: the server update by the installer ran on a new owner's server on Dec 23 (to 0.59.2) and Dec 25 (to 0.59.3), in Spanish, with PROCURATOR-X installed; the add-on and its builder were updated after it on Dec 25. Not proven: the update on a household server, and from a release archive. Not in this release: a restart done by the update itself, an **Update** button, a single command to go back.

## Troubleshooting
| You see | What it means | What to do |
|---|---|---|
| `STOP:` (or `ALTO:`) "This update changes files that were edited by hand on this server" | A file the update replaces was changed by hand. Nothing was changed | It names each file and prints the lines that keep a copy and take the release's file. Do them, then run the update line again |
| `/manual releases` still shows the old release | The assistant was not restarted after the update | Step 4, then `/new` |
| A feature of the new release is missing, or the assistant answers as before | The same: the old programs are still running | Step 4, then `/new` |
| "[endcall-patch] a call may be in progress (check /callstatus); try again when it has ended. Nothing changed." | The update skipped the end-of-call fix because the call record shows a call that has not ended. Everything else was updated | `/callstatus` shows that call. When it has ended, on the server: `sudo bash bin/patch-openclaw-endcall.sh` from the install folder (it restarts the assistant). Until then a call may cut off the voice's last sentence |
| Machines says *update needed* | That computer's browser program is older than the server | Run that computer's installer again |
| "System restart required" when the console opens | Ubuntu's own notice after a system update; not PROCURATOR's | Not part of the update. Restart the server at a quiet time, with no call or task running |

## Limits
- The update is the administrator's, on the server. The dashboard and the assistant cannot start it.
- A restart ends a call in progress and interrupts a running task: update when nothing is running.
- Going back means restoring the snapshot, which also puts back the data as it was then.
